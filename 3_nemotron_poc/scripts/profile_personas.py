"""Write results/persona_profile.{json,md}: variety of the 8 DEEDY personas vs our 800 vs the source.

Usage: python scripts/profile_personas.py   (after build_personas.py)
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd
from scipy.stats import chisquare, ks_2samp

from build_personas import MIN_AGE, ROOT, load_downloaded, write_atomic

sys.path.append(str(ROOT.parent / "MiroFish_App"))
from experiments.run_llm_exp45 import PERSONAS  # noqa: E402

# Hand-coded from the persona text: only what is stated. None = not stated.
DEEDY = [
    {"age": "วัยทำงาน", "occupation": None, "education": None, "place": "กรุงเทพฯ"},
    {"age": None, "occupation": "นักศึกษา", "education": "กำลังเรียนอุดมศึกษา", "place": "ต่างจังหวัด"},
    {"age": "วัยกลางคน", "occupation": None, "education": None, "place": None},
    {"age": None, "occupation": "พนักงานออฟฟิศ", "education": None, "place": None},
    {"age": None, "occupation": "เจ้าของกิจการรายย่อย", "education": None, "place": None},
    {"age": "วัยเกษียณ", "occupation": None, "education": None, "place": None},
    {"age": None, "occupation": "ครีเอเตอร์", "education": None, "place": None},
    {"age": None, "occupation": None, "education": None, "place": None},
]
CATEGORICAL = ["age_group", "sex", "education_level", "marital_status", "occupation", "state"]
TONE = {
    "meticulous / disciplined / organized": "meticulous|disciplin|organi[sz]ed|methodical",
    "curious": "curio",
    "blends / balances": "blend|balanc",
    "anxious / worried": "anxi|worr",
    "skeptical": "skeptic|sceptic|distrust",
    "hostile / cynical / pessimistic / irritable": r"cynic|pessimis|hostil|\bangry|\bbitter|irritab|grumpy|resentful",
}


def add_age_group(frame):
    frame["age_group"] = pd.cut(frame.age, [0, 18, 25, 35, 45, 55, 65, 75, 200], right=False,
                                labels=["0-17", "18-24", "25-34", "35-44", "45-54", "55-64", "65-74", "75+"]).astype(str)
    return frame


def entropy(series) -> float:
    p = series.value_counts(normalize=True).to_numpy()
    return float(-(p * np.log2(p)).sum())


def describe(frame) -> dict:
    out = {"n": len(frame), "age": {
        "mean": float(frame.age.mean()), "sd": float(frame.age.std()), "min": int(frame.age.min()),
        "max": int(frame.age.max()), "quartiles": [float(x) for x in frame.age.quantile([.25, .5, .75])]}}
    for column in CATEGORICAL:
        shares = frame[column].value_counts(normalize=True)
        out[column] = {"unique": int(frame[column].nunique()), "entropy_bits": entropy(frame[column]),
                       "shares": {k: float(v) for k, v in shares.items()}}
    text = frame["persona"]
    out["unique_persona_texts"] = int(text.nunique())
    out["persona_chars_median"] = float(text.str.len().median())
    out["tone_word_share"] = {k: float(text.str.contains(v, case=False, regex=True).mean()) for k, v in TONE.items()}
    return out


def tvd(a, b) -> float:
    return float(a.value_counts(normalize=True).sub(b.value_counts(normalize=True), fill_value=0).abs().sum() / 2)


def main() -> None:
    assert len(PERSONAS) == len(DEEDY)
    source = add_age_group(load_downloaded(["uuid", "persona", "sex", "age", "marital_status",
                                            "education_level", "occupation", "state"]))
    adults = source[source.age >= MIN_AGE].reset_index(drop=True)
    lines = (ROOT / "data" / "personas.jsonl").read_text(encoding="utf-8").split("\n")
    sample = add_age_group(pd.DataFrame([json.loads(x) for x in lines if x]).rename(columns={"persona_raw": "persona"}))
    n = len(sample)

    # Closeness: compare with what 1,000 other random draws of the same size would give.
    rng = np.random.default_rng(0)
    draws = [rng.choice(len(adults), n, replace=False) for _ in range(1000)]
    ks = ks_2samp(sample.age, adults.age)
    closeness = {"age": {"ks": float(ks.statistic), "p": float(ks.pvalue)}}
    for column in CATEGORICAL:
        codes, labels = pd.factorize(adults[column])
        base = np.bincount(codes, minlength=len(labels)) / len(adults)
        null = np.array([np.abs(np.bincount(codes[d], minlength=len(labels)) / n - base).sum() / 2 for d in draws])
        observed = tvd(sample[column], adults[column])
        closeness[column] = {"tvd": observed, "random_draw_median": float(np.median(null)),
                             "random_draw_p95": float(np.quantile(null, .95)),
                             "share_of_random_draws_at_least_as_far": float((null >= observed - 1e-12).mean())}
        if len(labels) <= 10:
            expected = adults[column].value_counts()
            observed_counts = sample[column].value_counts().reindex(expected.index, fill_value=0)
            closeness[column]["chi2_p"] = float(chisquare(observed_counts, expected / len(adults) * n).pvalue)

    deedy = pd.DataFrame(DEEDY).astype(object)
    per_call = sample.assign(call=sample.idx // 8).groupby("call")
    result = {
        "deedy8": {
            "n": len(PERSONAS), "coding": "by hand, only attributes stated in the text",
            "max_entropy_bits": 3.0, "personas": [{"text": t, **d} for t, d in zip(PERSONAS, DEEDY)],
            "stated": {"exact age": 0, "sex": 0, "marital_status": 0,
                       **{("life stage" if c == "age" else c): int(deedy[c].notna().sum()) for c in deedy}},
            "unique_occupations_stated": int(deedy.occupation.nunique()),
            "persona_chars_median": float(np.median([len(t) for t in PERSONAS]))},
        "sample800": describe(sample),
        "source_adults": describe(adults),
        "source_all_rows": describe(source),
        "minor_share_all_rows": float((source.age < MIN_AGE).mean()),
        "closeness_sample_vs_source_adults": closeness,
        "variety_within_one_call_of_8": {"mean_unique_occupations": float(per_call.occupation.nunique().mean()),
                                         "mean_unique_age_groups": float(per_call.age_group.nunique().mean())},
        "shard_check_all_11": json.loads((ROOT / "data" / "shard_check.json").read_text()),
    }
    write_atomic(ROOT / "results" / "persona_profile.json", json.dumps(result, ensure_ascii=False, indent=1))

    S, A, F, D = result["sample800"], result["source_adults"], result["source_all_rows"], result["deedy8"]
    pct = lambda x: f"{100 * x:.1f}%"
    md = ["# Persona variety: 8 DEEDY personas vs 800 Nemotron personas vs source", "",
          f"Source = shards 0 and 5 of 11 ({F['n']:,} rows). Sampling frame = the {A['n']:,} rows aged {MIN_AGE}+. "
          f"{pct(result['minor_share_all_rows'])} of rows are under 18, although the dataset card says adults only.", "",
          "| | DEEDY 8 | sample 800 | source 18+ | source all rows |", "|---|---|---|---|---|",
          f"| distinct persona texts | 8 | {S['unique_persona_texts']} | {A['unique_persona_texts']:,} | {F['unique_persona_texts']:,} |",
          f"| age mean (SD), range | life stage stated for {D['stated']['life stage']}/8 | "
          + " | ".join(f"{x['age']['mean']:.1f} ({x['age']['sd']:.1f}), {x['age']['min']}-{x['age']['max']}" for x in (S, A, F)) + " |",
          f"| unique occupations | {D['unique_occupations_stated']} stated | " + " | ".join(str(x["occupation"]["unique"]) for x in (S, A, F)) + " |",
          "| unique states | 0 (US); place stated for " + f"{D['stated']['place']}/8 | " + " | ".join(str(x["state"]["unique"]) for x in (S, A, F)) + " |"]
    for c in CATEGORICAL:
        md.append(f"| entropy, {c} (bits) | - | " + " | ".join(f"{x[c]['entropy_bits']:.2f}" for x in (S, A, F)) + " |")
    md += ["", f"DEEDY personas never state sex, marital status or an exact age; education is stated for {D['stated']['education']}/8. "
           "Their variety is in consumer attitude (price, trust, safety, virality), which Nemotron does not encode. "
           "Entropy is not computed for them: most attributes are missing, and 8 items cannot exceed 3 bits.",
           "", "States include DC and Puerto Rico where they occur.", "", "## Distributions", "",
           "| | sample 800 | source 18+ | source all rows |", "|---|---|---|---|"]
    for c in CATEGORICAL[:4]:
        keys = sorted(F[c]["shares"]) if c == "age_group" else list(F[c]["shares"])
        md += [f"| {c}: {k} | " + " | ".join(pct(x[c]["shares"].get(k, 0)) for x in (S, A, F)) + " |" for k in keys]
    for k in ("not_in_workforce", "no_occupation"):
        md.append(f"| occupation: {k} | " + " | ".join(pct(x["occupation"]["shares"].get(k, 0)) for x in (S, A, F)) + " |")
    md += ["", "## How closely the 800 match the source (18+)", "",
           f"Age: KS = {ks.statistic:.3f}, p = {ks.pvalue:.2f}. For categories, total variation distance (TVD) next to "
           "1,000 other random draws of 800:", "",
           "| | TVD | median random draw | 95th percentile | random draws at least as far |", "|---|---|---|---|---|"]
    md += [f"| {c} | {v['tvd']:.3f} | {v['random_draw_median']:.3f} | {v['random_draw_p95']:.3f} | "
           f"{pct(v['share_of_random_draws_at_least_as_far'])} |" for c, v in closeness.items() if c != "age"]
    k = result["shard_check_all_11"]
    md += ["", f"Shards: {k['tests']} chi-square tests (11 shards x 5 attributes, all {k['rows_total']:,} rows): smallest p = {k['min_p']:.3f}, "
           f"{k['bonferroni_rejections_at_0.05']} rejections after Bonferroni, largest TVD = {k['max_tvd']:.3f}.",
           "", "## Wording of the `persona` sentence (share containing the word stem)", "",
           "| | sample 800 | source 18+ |", "|---|---|---|"]
    md += [f"| {t} | {pct(S['tone_word_share'][t])} | {A['tone_word_share'][t]:.2%} |" for t in TONE]
    md += ["", "Word-stem counts, not a sentiment classifier. Hostile or cynical traits are almost absent, so the texts by themselves "
           "supply little negativity."]
    write_atomic(ROOT / "results" / "persona_profile.md", "\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
