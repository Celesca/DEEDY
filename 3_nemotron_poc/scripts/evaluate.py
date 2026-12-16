#!/usr/bin/env python3
"""Score the POC (owner: eval agent). CPU only, reads results/calls_*.jsonl and, if present, results/labels.jsonl.

    python scripts/evaluate.py [--results results] [--n-boot 10000] [--n-perm 10000]

Writes metrics.json, arm_summary.csv, campaign_summary.csv, contrasts.csv into --results.

basis column
  self_report        sentiment field written by the simulating LLM, against the repo's ground truth (PRIMARY)
  text               text of agents who post (comment/reply/share), labelled by the one labeller, against real
                     comments labelled by the same labeller
  text_no_tag        the same, real and synthetic comments that are only friend tags removed
All JSDs are the repo's js_distance (square root, base 2). Negative contrast = closer to the real mix.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import (ACTIONS, POSTED_ACTIONS, REAL_COMMENTS, REPO, ROOT, SENTIMENTS, TARGET_CSV, clean_text,  # noqa: E402
                         is_emoji_only, is_tag_only, js_distance, load_calls, load_real_comments, load_targets,
                         read_jsonl, sort_arms, text_sha256)
from eval_stats import common_seed_blocks, contrast, holm, jsd, permutation_p, pooled_jsd  # noqa: E402

ATT_TO_SENT = {"skeptical": "negative", "indifferent": "neutral", "favourable": "positive"}
FACTORIAL = ("deedy8", "deedy8_att", "nemo_us", "nemo_us_att")  # the 2x2 registered in DESIGN.md
UNIFORM = (1 / 3, 1 / 3, 1 / 3)


# ------------------------------------------------------------------ data
def agent_frame(records):
    """One row per valid agent plus one row per call. Panels of one person are kept apart as model '<m>@panel1'."""
    agents, calls = [], []
    for r in records:
        model = r["model"] + ("" if r.get("panel_size", 8) == 8 else f"@panel{r['panel_size']}")
        base = dict(model=model, arm=r["arm"], campaign=r["campaign"], campaign_index=r.get("campaign_index", 0), seed=int(r["seed"]))
        calls.append(dict(base, ok=r.get("status") == "ok", attempts=r.get("attempts") or 1,
                          latency=r.get("latency_seconds") or np.nan, completion_tokens=r.get("completion_tokens") or np.nan,
                          errors="; ".join(str(e)[:60] for e in r.get("attempt_errors") or [])))
        if r.get("status") != "ok":
            continue
        for a in r["agents"]:
            if a.get("sentiment") not in SENTIMENTS or a.get("action") not in ACTIONS:
                continue
            text = clean_text(a.get("text"))
            agents.append(dict(base, slot=a.get("slot"), persona=a.get("persona_given"), attitude=a.get("attitude"),
                               action=a["action"], sentiment=a["sentiment"], text=text,
                               posted=bool(text) and a["action"] in POSTED_ACTIONS,
                               hidden_text=bool(text) and a["action"] not in POSTED_ACTIONS))
    return pd.DataFrame(agents), pd.DataFrame(calls)


def count_array(frame, arms, campaigns, seeds, column):
    ix = {k: {v: i for i, v in enumerate(vals)} for k, vals in (("arm", arms), ("campaign", campaigns), ("seed", seeds))}
    out = np.zeros((len(arms), len(campaigns), len(seeds), 3), int)
    sub = frame[frame[column].isin(SENTIMENTS)]
    np.add.at(out, (sub.arm.map(ix["arm"]).to_numpy(int), sub.campaign.map(ix["campaign"]).to_numpy(int),
                    sub.seed.map(ix["seed"]).to_numpy(int), sub[column].map(SENTIMENTS.index).to_numpy(int)), 1)
    return out


def load_labels(path: Path, labeller=None):
    if not path.exists():
        return None, {}
    rows = list(read_jsonl(path))
    if not rows:
        return None, {}
    labeller = labeller or Counter(r["labeller"] for r in rows).most_common(1)[0][0]
    return labeller, {(r["campaign"], r["text_sha256"]): r["sentiment"] for r in rows if r["labeller"] == labeller}


# ------------------------------------------------------------------ reference points
def floor_jsd(target, n, draws=20000, seed=0):
    """Expected JSD of a panel of n independent agents whose true mix IS the target."""
    rng = np.random.default_rng(seed)
    p = np.asarray(target, float) / np.sum(target)
    v = jsd(p, rng.multinomial(n, p, size=draws))
    return float(v.mean()), float(np.quantile(v, .95))


def reference_points(T, n_pooled, panel=8):
    others = np.array([np.delete(T, c, axis=0).mean(0) for c in range(len(T))])
    floors = [floor_jsd(t, n_pooled) for t in T]
    per = {
        "uniform_guess": [js_distance(t, UNIFORM) for t in T],
        "leave_one_out_mean": [js_distance(t, o) for t, o in zip(T, others)],
        "perfect_panel_floor": [f[0] for f in floors],
        "perfect_panel_floor_p95": [f[1] for f in floors],
        f"perfect_single_call_floor_n{panel}": [floor_jsd(t, panel)[0] for t in T],
    }
    return {k: {"mean": float(np.mean(v)), "per_campaign": [float(x) for x in v]} for k, v in per.items()} | {
        "n_agents_assumed_for_floor": int(n_pooled)}


def published_reference(targets, campaigns):
    """Qwen3-8B, Exp 5 baseline, as published in MiroFish_App/result (10 seeds x 8 agents, via OpenRouter)."""
    out = {}
    metrics = REPO / "result" / "llm_exp45_metrics.jsonl"
    if metrics.exists():
        v = defaultdict(list)
        for m in read_jsonl(metrics):
            if m["experiment"] == "exp5_application" and "qwen3-8b" in m["model"] and m["variant"] == "baseline":
                v[m["campaign"]].append(m["sentiment_js_distance"])
        per = [float(np.mean(v[c])) for c in campaigns]
        out["per_call_jsd"] = {"mean": float(np.mean(per)), "per_campaign": per, "calls": sum(map(len, v.values()))}
    calls = REPO / "result" / "llm_exp45_calls.jsonl"
    if calls.exists():
        k = defaultdict(Counter)
        for r in read_jsonl(calls):
            if r.get("experiment") == "exp5_application" and "qwen3-8b" in r["model"] and r.get("variant") == "baseline" and r["status"] == "ok":
                k[r["campaign"]].update(a["sentiment"] for a in r["agents"] if a.get("schema_valid"))
        per = [js_distance(targets[c], [k[c][s] for s in SENTIMENTS]) for c in campaigns]
        tot = sum(k.values(), Counter())
        out["pooled_jsd_80_agents"] = {"mean": float(np.mean(per)), "per_campaign": per}
        out["sentiment_mix"] = {s: tot[s] / sum(tot.values()) for s in SENTIMENTS}
    return out


# ------------------------------------------------------------------ contrasts
def contrast_specs(arms):
    """(name, family, {arm: coef}, subtract_uniform, swap pairs for the permutation test)"""
    specs = []
    has = set(arms).__contains__
    if has("nemo_us") and has("deedy8"):
        specs.append(("H1: nemo_us - deedy8", "confirmatory", {"nemo_us": 1, "deedy8": -1}, False, [("nemo_us", "deedy8")]))
    if all(map(has, FACTORIAL)):
        d, da, n, na = FACTORIAL
        att_swap = [(d, da), (n, na)]
        specs += [
            ("H2: attitude main effect", "confirmatory", {da: .5, na: .5, d: -.5, n: -.5}, False, att_swap),
            ("2x2: persona main effect", "exploratory", {n: .5, na: .5, d: -.5, da: -.5}, False, [(d, n), (da, na)]),
            ("2x2: interaction", "exploratory", {na: 1, n: -1, da: -1, d: 1}, False, None),
        ]
    for a, b in (("deedy8_att", "deedy8"), ("nemo_us_att", "nemo_us"), ("nemo_th_att", "nemo_th"),
                 ("nemo_demo", "nemo_us"), ("nemo_th", "nemo_us")):
        if has(a) and has(b) and b != "deedy8":
            specs.append((f"{a} - {b}", "exploratory", {a: 1, b: -1}, False, [(a, b)]))
    for a in arms:
        if a not in ("deedy8", "nemo_us") and has("deedy8"):
            specs.append((f"{a} - deedy8", "exploratory", {a: 1, "deedy8": -1}, False, [(a, "deedy8")]))
    for a in arms:
        specs.append((f"{a} - uniform", "exploratory", {a: 1}, True, None))
    return specs


def run_contrasts(counts, present, arms, campaigns, T, n_boot, n_perm):
    """counts[arm, campaign, seed, 3]. Returns a list of dicts (one per contrast)."""
    uniform = np.array([js_distance(t, UNIFORM) for t in T])
    rows = []
    for name, family, weights, minus_uniform, swaps in contrast_specs(arms):
        used = list(weights)
        idx = [arms.index(a) for a in used]
        coef = np.array([weights[a] for a in used], float)
        sub, pre = counts[idx], present[idx]
        r = contrast(sub, T, coef, -uniform if minus_uniform else None, n_boot, present=pre)
        row = dict(contrast=name, family=family, arms="|".join(used))
        if r is None:
            rows.append(dict(row, note="not enough data"))
            continue
        p = None
        if swaps:
            perm = list(range(len(used)))
            for a, b in swaps:
                i, j = used.index(a), used.index(b); perm[i], perm[j] = j, i
            p = permutation_p(sub, T, coef, perm, n_perm, present=pre)
        pc = r["per_campaign"]
        sign = np.sign(r["estimate"])
        loco = r["leave_one_out"]
        rows.append(dict(
            row, estimate=r["estimate"], estimate_bias_corrected=r["estimate_bc"], ci_low=r["ci_low"], ci_high=r["ci_high"],
            se=r["se"], naive_percentile_low=r["pct_low"], naive_percentile_high=r["pct_high"], p_permutation=p,
            campaigns_negative=int((pc < 0).sum()), campaigns_positive=int((pc > 0).sum()), n_campaigns=len(pc),
            campaigns_same_direction=int((np.sign(pc) == sign).sum()),
            ci_excludes_zero=bool(r["ci_low"] > 0 or r["ci_high"] < 0),
            loco_min=min(x["estimate"] for x in loco), loco_max=max(x["estimate"] for x in loco),
            loco_ci_all_exclude_zero=bool(all(x["ci_high"] < 0 for x in loco) or all(x["ci_low"] > 0 for x in loco)),
            min_seeds=int(min(r["n_seeds"])),
            **{f"d_{i}": float(v) for i, v in enumerate(pc)},
            _loco=[{"dropped": campaigns[i], **{k: x[k] for k in ("estimate", "ci_low", "ci_high")}} for i, x in enumerate(loco)],
        ))
    ph = holm({r["contrast"]: r.get("p_permutation") for r in rows if r["family"] == "confirmatory"})
    need = int(np.ceil(0.8 * len(campaigns)))  # 4 of 5
    for r in rows:
        r["p_holm"] = ph.get(r["contrast"])
        if "estimate" not in r:
            continue
        ok = r["ci_excludes_zero"] and r["campaigns_same_direction"] >= need
        r["rule_ci_and_4of5"] = "better" if ok and r["estimate"] < 0 else "worse" if ok else "not shown"
    return rows


def cross_fitted_best(counts, present, arms, T):
    """Honest check on 'the best arm beats uniform': choose the arm on half of the seeds, score it on the other half."""
    uniform = np.mean([js_distance(t, UNIFORM) for t in T])
    s = counts.shape[2]
    out = []
    for pick, test in ((slice(0, s, 2), slice(1, s, 2)), (slice(1, s, 2), slice(0, s, 2))):
        a = np.nanmean(jsd(T[None], counts[:, :, pick].sum(2)), axis=1)
        if np.isnan(a).all():
            return None
        best = int(np.nanargmin(a))
        out.append((arms[best], float(np.mean(jsd(T, counts[best][:, test].sum(1))) - uniform)))
    return {"picked": [o[0] for o in out], "held_out_jsd_minus_uniform": float(np.mean([o[1] for o in out])),
            "note": "half the agents, so the small-sample bias (upward) is larger than in the main estimate"}


def decide(rows, arm_jsd, uniform_mean):
    """DESIGN.md decision rule for one model. rows: self_report contrasts; arm_jsd: {arm: pooled JSD}."""
    by = {r["contrast"]: r for r in rows if "estimate" in r}
    out = {}
    h1 = by.get("H1: nemo_us - deedy8")
    if h1:
        out["H1"] = {"rule": h1["rule_ci_and_4of5"], "p_holm": h1["p_holm"],
                     "passes": h1["rule_ci_and_4of5"] == "better" and h1["p_holm"] < .05}
    h2 = by.get("H2: attitude main effect")
    if h2:
        best = min(arm_jsd, key=arm_jsd.get)
        vs = by[f"{best} - uniform"]
        eff = h2["rule_ci_and_4of5"] == "better" and h2["p_holm"] < .05
        below = arm_jsd[best] < uniform_mean
        out["H2"] = {"main_effect_rule": h2["rule_ci_and_4of5"], "p_holm": h2["p_holm"], "best_arm": best,
                     "best_arm_pooled_jsd": arm_jsd[best], "uniform_guess_jsd": uniform_mean,
                     "best_arm_below_uniform": below, "best_arm_below_uniform_ci": vs["ci_high"] < 0,
                     "passes": bool(eff and below), "passes_strict_ci_below_uniform": bool(eff and vs["ci_high"] < 0)}
    return out


# ------------------------------------------------------------------ descriptives
def attitude_crosstab(df):
    out = {}
    for (model, arm), g in df[df.attitude.notna()].groupby(["model", "arm"]):
        tab = pd.crosstab(g.attitude, g.sentiment).reindex(index=list(ATT_TO_SENT), columns=list(SENTIMENTS), fill_value=0)
        share = tab.div(tab.sum(1).replace(0, np.nan), axis=0)
        n = tab.to_numpy().sum()
        e = np.outer(tab.sum(1), tab.sum(0)) / n
        chi = np.nansum(np.where(e > 0, (tab - e) ** 2 / np.where(e > 0, e, 1), 0))
        out.setdefault(model, {})[arm] = {
            "counts": tab.to_dict("index"), "row_shares": share.round(4).to_dict("index"),
            "echo_rate": float((g.attitude.map(ATT_TO_SENT) == g.sentiment).mean()),
            "echo_rate_if_independent": float(np.trace(e) / n), "cramers_v": float(np.sqrt(chi / n / 2))}
    return out


def attitude_echo_jsd(df, targets, campaigns):
    """Pooled JSD that a model which simply repeats the sampled attitude would get."""
    g = df[df.attitude.notna()].drop_duplicates(["campaign", "seed", "slot"])
    if g.empty:
        return None
    return float(np.mean([js_distance(targets[c], [max((g[g.campaign == c].attitude == a).sum(), 0) for a in ATT_TO_SENT])
                          for c in campaigns if (g.campaign == c).any()]))


def kappa(a, b):
    tab = pd.crosstab(pd.Categorical(a, SENTIMENTS), pd.Categorical(b, SENTIMENTS), dropna=False).to_numpy(float)
    n = tab.sum(); po = np.trace(tab) / n; pe = (tab.sum(0) * tab.sum(1)).sum() / n ** 2
    return float((po - pe) / (1 - pe)) if pe < 1 else float("nan")


def to_plain(o):
    if isinstance(o, dict):
        return {str(k): to_plain(v) for k, v in o.items() if not str(k).startswith("reps")}
    if isinstance(o, (list, tuple, np.ndarray)):
        return [to_plain(v) for v in o]
    if isinstance(o, (np.bool_, bool)):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return None if not np.isfinite(o) else float(o)
    return o


# ------------------------------------------------------------------ main
def evaluate(results: Path, n_boot=10000, n_perm=10000, labeller=None, targets=None, real=None, verbose=True):
    import json
    records, n_files = load_calls(results)
    if not records:
        raise SystemExit(f"no calls_*.jsonl records in {results}")
    if n_boot < 5000 and verbose:
        print("warning: fewer than 5000 bootstrap resamples", file=sys.stderr)
    df, calls = agent_frame(records)
    targets = targets or load_targets(TARGET_CSV)
    campaigns = list(calls.drop_duplicates("campaign").sort_values("campaign_index").campaign)
    if set(campaigns) != set(targets):
        print(f"warning: calls cover {len(campaigns)} of {len(targets)} campaigns", file=sys.stderr)
    T = np.array([targets[c] for c in campaigns], float)
    T = T / T.sum(1, keepdims=True)

    # text labels
    lab_name, labels = load_labels(results / "labels.jsonl", labeller)
    bases = {"self_report": ("sentiment", T)}
    text_info = None
    if labels:
        real = real if real is not None else load_real_comments(REAL_COMMENTS)
        rr = pd.DataFrame([dict(campaign=c, text=x["text"], label=labels.get((c, text_sha256(x["text"]))),
                                tag=is_tag_only(x["text"]), emoji=is_emoji_only(x["text"])) for c in campaigns for x in real[c]])
        df["text_label"] = [labels.get((c, text_sha256(t))) if p else None for c, t, p in zip(df.campaign, df.text, df.posted)]
        df["text_label_no_tag"] = [None if t and is_tag_only(t) else l for l, t in zip(df.text_label, df.text)]
        mix = lambda g: [float((g.label == s).sum()) for s in SENTIMENTS]
        T_text = np.array([mix(rr[rr.campaign == c]) for c in campaigns])
        T_notag = np.array([mix(rr[(rr.campaign == c) & ~rr.tag]) for c in campaigns])
        post = df[df.posted]
        text_info = {
            "labeller": lab_name,
            "real_coverage": float(rr.label.notna().mean()),
            "synthetic_coverage": float(post.text_label.notna().mean()) if len(post) else None,
            "real_by_campaign": {c: {"n": int((rr.campaign == c).sum()), "tag_only_share": float(rr[rr.campaign == c].tag.mean()),
                                     "emoji_only_share": float(rr[rr.campaign == c].emoji.mean()),
                                     "published_target": T[i], "labelled_mix": T_text[i] / max(T_text[i].sum(), 1),
                                     "labelled_mix_no_tag": T_notag[i] / max(T_notag[i].sum(), 1)} for i, c in enumerate(campaigns)},
            "tag_only_label_mix": {s: float((rr[rr.tag].label == s).mean()) for s in SENTIMENTS},
        }
        both = post[post.text_label.notna()]
        text_info["self_report_vs_text"] = {
            m: {a: {"n": len(g), "agreement": float((g.sentiment == g.text_label).mean()), "kappa": kappa(g.sentiment, g.text_label)}
                for a, g in gm.groupby("arm")} for m, gm in both.groupby("model")}
        if (T_text.sum(1) > 0).all() and (T_notag.sum(1) > 0).all():
            text_info["labelled_real_vs_published_target_jsd"] = {c: js_distance(T[i], T_text[i]) for i, c in enumerate(campaigns)}
            text_info["labelled_real_vs_uniform_jsd_mean"] = float(np.mean([js_distance(t, UNIFORM) for t in T_text]))
            bases["text"] = ("text_label", T_text / T_text.sum(1, keepdims=True))
            bases["text_no_tag"] = ("text_label_no_tag", T_notag / T_notag.sum(1, keepdims=True))

    arm_rows, camp_rows, con_rows, decisions, extra = [], [], [], {}, {}
    n_pool = int(df.groupby(["model", "arm", "campaign"]).size().median())
    for model in sorted(df.model.unique()):
        dm, cm = df[df.model == model], calls[calls.model == model]
        arms = [a for a in sort_arms(dm.arm.unique()) if dm[dm.arm == a].campaign.nunique() == len(campaigns)]
        dropped = sorted(set(cm.arm) - set(arms))
        if dropped:
            print(f"warning: {model}: arms without data in every campaign are skipped: {dropped}", file=sys.stderr)
        dm = dm[dm.arm.isin(arms)]
        seeds = sorted(cm.seed.unique())
        # a seed counts as present when all of its agents came back (one call for panels of 8, eight for panels of 1)
        size = dm.groupby(["arm", "campaign", "seed"]).size()
        full = size.max()
        present = np.array([[[size.get((a, c, s), 0) == full for s in seeds] for c in campaigns] for a in arms])
        for basis, (column, TT) in bases.items():
            counts = count_array(dm, arms, campaigns, seeds, column) * present[..., None]
            rows = run_contrasts(counts, present, arms, campaigns, TT, n_boot, n_perm)
            con_rows += [dict(model=model, basis=basis, **r) for r in rows]
            by = {r["contrast"]: r for r in rows}
            uniform = np.array([js_distance(t, UNIFORM) for t in TT])
            J = jsd(TT[None], counts.sum(2))
            arm_jsd = {a: float(J[i].mean()) for i, a in enumerate(arms)}
            if basis == "self_report":
                decisions[model] = decide(rows, arm_jsd, float(uniform.mean()))
                extra[model] = {"cross_fitted_best_arm": cross_fitted_best(counts, present, arms, TT)}
            for i, a in enumerate(arms):
                k = counts[i].sum(1)                          # [campaign, 3]
                mix = (k / np.maximum(k.sum(1, keepdims=True), 1)).mean(0)   # campaigns weighted equally
                u = by[f"{a} - uniform"]
                shift = float(uniform.mean())
                row = dict(model=model, basis=basis, arm=a, n_items=int(k.sum()), pooled_jsd=arm_jsd[a])
                if "estimate" in u:
                    row.update(pooled_jsd_bias_corrected=u["estimate_bias_corrected"] + shift,
                               ci_low=max(0., u["ci_low"] + shift), ci_high=u["ci_high"] + shift)
                with np.errstate(invalid="ignore"):
                    per_call = jsd(TT[:, None], counts[i].astype(float))
                row.update(per_call_jsd=float(np.nanmean(np.nanmean(np.where(present[i], per_call, np.nan), axis=1))),
                           uniform_guess_jsd=shift, **{f"{s}_share": mix[j] for j, s in enumerate(SENTIMENTS)},
                           **{f"real_{s}_share": TT.mean(0)[j] for j, s in enumerate(SENTIMENTS)},
                           min_items_per_campaign=int(k.sum(1).min()))
                if basis == "self_report":
                    g, gc = dm[dm.arm == a], cm[cm.arm == a]
                    row.update({f"action_{x}": float((g.action == x).mean()) for x in ACTIONS})
                    row.update(posted_text_share=float(g.posted.mean()), hidden_text_share=float(g.hidden_text.mean()),
                               posted_action_but_empty_text=float((g.action.isin(POSTED_ACTIONS) & (g.text == "")).mean()),
                               distinct_personas=int(g.persona.nunique()), calls=len(gc), failed_calls=int((~gc.ok).sum()),
                               mean_attempts=float(gc.attempts.mean()), retried_call_share=float((gc.attempts > 1).mean()),
                               median_completion_tokens=float(gc.completion_tokens.median()))
                arm_rows.append(row)
                for c, name in enumerate(campaigns):
                    camp_rows.append(dict(model=model, basis=basis, arm=a, campaign=name, n_items=int(k[c].sum()), pooled_jsd=float(J[i, c]),
                                          jsd_uniform=float(uniform[c]),
                                          **{f"{s}_share": k[c, j] / max(k[c].sum(), 1) for j, s in enumerate(SENTIMENTS)},
                                          **{f"real_{s}_share": TT[c, j] for j, s in enumerate(SENTIMENTS)}))

    models = [m for m in decisions if "@" not in m]
    robust = {h: ("pending: needs two models" if sum(h in decisions[m] for m in models) < 2 else
                  bool(all(decisions[m][h]["passes"] for m in models if h in decisions[m]))) for h in ("H1", "H2")}
    metrics = {
        "campaigns": campaigns, "targets_neg_neu_pos": T, "n_boot": n_boot, "n_perm": n_perm, "calls_files": n_files,
        "interval_method": "bias-corrected t; se = max(seed bootstrap, seed jackknife); see eval_stats.py and tests/sim_coverage.py",
        "scope_note": "Intervals cover seed-to-seed variation for these 5 campaigns only, not new campaigns.",
        "reference_points": reference_points(T, n_pool) | {"published_qwen3_8b_exp5_baseline": published_reference(targets, campaigns),
                                                           "echo_the_sampled_attitude": attitude_echo_jsd(df, targets, campaigns)},
        "decisions": decisions, "robust_both_models": robust, "checks": extra,
        "attitude_to_sentiment": attitude_crosstab(df),
        "text_labels": text_info,
        "attempt_errors": {m: {a: Counter(e.split(":")[0] for x in g.errors if x for e in x.split("; ")).most_common(6)
                               for a, g in gm.groupby("arm")} for m, gm in calls.groupby("model")},
        "loco": {f"{r['model']}|{r['basis']}|{r['contrast']}": r["_loco"] for r in con_rows if "_loco" in r and r["family"] == "confirmatory"},
    }
    con = pd.DataFrame([{k: v for k, v in r.items() if k != "_loco"} for r in con_rows]).rename(
        columns={f"d_{i}": f"delta[{c}]" for i, c in enumerate(campaigns)})
    arm, camp = pd.DataFrame(arm_rows), pd.DataFrame(camp_rows)
    arm.to_csv(results / "arm_summary.csv", index=False, encoding="utf-8-sig")
    camp.to_csv(results / "campaign_summary.csv", index=False, encoding="utf-8-sig")
    con.to_csv(results / "contrasts.csv", index=False, encoding="utf-8-sig")
    metrics = to_plain(metrics)
    (results / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return metrics, arm, camp, con


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", type=Path, default=ROOT / "results")
    ap.add_argument("--n-boot", type=int, default=10000)
    ap.add_argument("--n-perm", type=int, default=10000)
    ap.add_argument("--labeller", help="default: the one with most rows in labels.jsonl")
    a = ap.parse_args()
    m, arm, _, con = evaluate(a.results, a.n_boot, a.n_perm, a.labeller)
    rp = m["reference_points"]
    print("Reference pooled JSD: uniform {:.3f} | other campaigns {:.3f} | perfect panel {:.3f}".format(
        *(rp[k]["mean"] for k in ("uniform_guess", "leave_one_out_mean", "perfect_panel_floor"))))
    s = arm[arm.basis == "self_report"]
    print(s[["model", "arm", "pooled_jsd", "ci_low", "ci_high", "per_call_jsd", "negative_share", "failed_calls"]].round(3).to_string(index=False))
    c = con[(con.basis == "self_report") & (con.family == "confirmatory")]
    print(c[["model", "contrast", "estimate", "ci_low", "ci_high", "p_holm", "campaigns_negative", "rule_ci_and_4of5"]].round(4).to_string(index=False))
    for model, d in m["decisions"].items():
        print(model, d)
    print("robust in both models:", m["robust_both_models"])


if __name__ == "__main__":
    main()
