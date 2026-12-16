"""Statistics for pooled JSD contrasts (owner: eval agent).

Data layout: counts[arm, campaign, seed, 3] = number of agents per sentiment; a call is the cluster.
Estimand: theta = mean over campaigns of sum_arm coef[arm] * JSD(target_c, pooled p_arm,c) (+ constant).
Campaigns are fixed strata; seeds are resampled within campaign, and every arm gets the SAME seeds.

Interval (chosen by tests/sim_coverage.py, which compares it with seven alternatives): the sqrt-JSD plug-in is
biased upward by sampling noise, and a bootstrap replicate adds that bias a second time, so percentile
intervals are shifted. We use the bootstrap for the bias and the standard error, and take the larger of the
bootstrap and the delete-one-seed jackknife standard errors (the bootstrap one is too small when a sentiment
class has almost no agents or an arm is close to the target):
    theta_hat - bias_boot  +/-  t(.975, df = sum(S_c - 1)) * max(se_boot * sqrt(S/(S-1)), se_jack).
Known failure: an arm that sits exactly on the target (a singular point of the square root) is under-covered;
there the bias makes the arm look WORSE than it is, so improvements are understated, not invented.
"""
from __future__ import annotations

import numpy as np
from scipy import stats


def jsd(p, q):
    """Vectorised twin of the repo's js_distance (sqrt, base 2) over the last axis; inputs may be counts."""
    p = np.asarray(p, float); q = np.asarray(q, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = p / p.sum(-1, keepdims=True); q = q / q.sum(-1, keepdims=True)
        m = (p + q) / 2
        kp = np.where(p > 0, p * np.log2(p / m), 0.0).sum(-1)
        kq = np.where(q > 0, q * np.log2(q / m), 0.0).sum(-1)
        bad = ~(np.isfinite(p).all(-1) & np.isfinite(q).all(-1))
    out = np.sqrt(np.clip((kp + kq) / 2, 0, None))
    return np.where(bad, np.nan, out)


def seed_weights(n_seeds, n_boot, campaign_index, rng_seed=20261216):
    """Bootstrap multiplicities [n_boot, n_seeds]. Depends only on (campaign, n_seeds, rng_seed): shared by all arms."""
    rng = np.random.default_rng([rng_seed, campaign_index, n_seeds])
    return rng.multinomial(n_seeds, np.full(n_seeds, 1 / n_seeds), size=n_boot)


def common_seed_blocks(counts, present=None):
    """counts[arm, campaign, seed, 3] -> list per campaign of arrays [arm, S_c, 3] using seeds present in every arm.
    present[arm, campaign, seed] marks completed calls; pass it when a completed call may have zero usable items."""
    present = counts.sum(-1) > 0 if present is None else present
    blocks = []
    for c in range(counts.shape[1]):
        ok = present[:, c].all(0)
        blocks.append(counts[:, c][:, ok])
    return blocks


def pooled_jsd(blocks, targets):
    """[arm, campaign] plug-in pooled JSD."""
    return np.stack([jsd(targets[c], b.sum(1)) for c, b in enumerate(blocks)], axis=1)


def bootstrap_jsd(blocks, targets, n_boot=10000, rng_seed=20261216, campaign_ids=None):
    """[n_boot, arm, campaign] with identical seed resamples for every arm."""
    out = []
    for c, b in enumerate(blocks):
        cid = c if campaign_ids is None else campaign_ids[c]
        w = seed_weights(b.shape[1], n_boot, cid, rng_seed)
        out.append(jsd(targets[c], np.einsum("bs,ask->bak", w, b)))
    return np.stack(out, axis=2)


def jackknife_var(blocks, targets, coef):
    """Delete-one-seed variance of the per-campaign contrast, [campaign]."""
    out = []
    for c, b in enumerate(blocks):
        S = b.shape[1]
        loo = np.asarray(coef, float) @ jsd(targets[c], b.sum(1)[:, None] - b)
        out.append((S - 1) / S * ((loo - loo.mean()) ** 2).sum())
    return np.array(out)


def interval(theta, reps, n_seeds, jack_var=0.0, level=0.95):
    """Bias-corrected t interval from bootstrap replicates (see module docstring).
    jack_var: jackknife variance of the same statistic (already averaged over campaigns)."""
    df = max(1, int(sum(s - 1 for s in n_seeds)))
    s = float(np.mean(n_seeds))
    se = float(np.nanstd(reps, ddof=1)) * np.sqrt(s / max(s - 1, 1))
    se = float(np.nanmax([se, np.sqrt(jack_var)]))
    bias = float(np.nanmean(reps) - theta)
    t = stats.t.ppf(0.5 + level / 2, df)
    est = theta - bias
    return {"estimate": float(theta), "bias": bias, "estimate_bc": float(est), "se": se,
            "ci_low": float(est - t * se), "ci_high": float(est + t * se),
            "pct_low": float(np.nanquantile(reps, (1 - level) / 2)),
            "pct_high": float(np.nanquantile(reps, (1 + level) / 2))}


def contrast(counts, targets, coef, const=None, n_boot=10000, rng_seed=20261216, campaign_ids=None,
             present=None, min_items=10):
    """coef[arm]; const[campaign] is added per campaign (e.g. minus the uniform-guess JSD)."""
    coef = np.asarray(coef, float)
    targets = np.asarray(targets, float)
    const = np.zeros(len(targets)) if const is None else np.asarray(const, float)
    blocks = common_seed_blocks(counts, present)
    n_seeds = [b.shape[1] for b in blocks]
    if min(n_seeds) < 2 or min(b.sum((1, 2)).min() for b in blocks) < min_items:
        return None
    per_campaign = coef @ pooled_jsd(blocks, targets) + const
    reps_c = np.einsum("a,bac->bc", coef, bootstrap_jsd(blocks, targets, n_boot, rng_seed, campaign_ids)) + const
    jv = jackknife_var(blocks, targets, coef)
    K = len(blocks)
    res = interval(per_campaign.mean(), reps_c.mean(1), n_seeds, jv.sum() / K ** 2)
    res["per_campaign"] = per_campaign
    res["per_campaign_ci"] = [interval(per_campaign[c], reps_c[:, c], [n_seeds[c]], jv[c]) for c in range(len(blocks))]
    res["n_seeds"] = n_seeds
    res["reps_campaign"] = reps_c
    loco = []
    for c in range(len(blocks)):
        keep = [i for i in range(len(blocks)) if i != c]
        loco.append(interval(per_campaign[keep].mean(), reps_c[:, keep].mean(1), [n_seeds[i] for i in keep],
                             jv[keep].sum() / len(keep) ** 2)
                    if keep else None)
    res["leave_one_out"] = loco
    return res


def permutation_p(counts, targets, coef, swap, n_perm=10000, rng_seed=20261216, present=None):
    """Two-sided seed-level paired permutation. `swap` is the arm permutation applied to a whole (campaign, seed)
    unit under H0, e.g. [1, 0] for H1 and attitude<->no-attitude in both personas at once for H2."""
    coef = np.asarray(coef, float); swap = np.asarray(swap)
    blocks = common_seed_blocks(counts, present)
    obs = (coef @ pooled_jsd(blocks, targets)).mean()
    rng = np.random.default_rng([rng_seed, 7])
    total = np.zeros(n_perm)
    for c, b in enumerate(blocks):
        flip = rng.integers(0, 2, size=(n_perm, b.shape[1]))
        base = b.sum(1)                                    # [arm, 3]
        delta = b[swap] - b                                # change when a seed is flipped
        perm = base[None] + np.einsum("ps,ask->pak", flip, delta)
        total += jsd(targets[c], perm) @ coef
    stat = total / len(blocks)
    return float((1 + np.sum(np.abs(stat) >= abs(obs) - 1e-12)) / (n_perm + 1))


def holm(pvalues: dict[str, float]) -> dict[str, float]:
    items = sorted(((k, p) for k, p in pvalues.items() if p is not None), key=lambda kv: kv[1])
    out, running = {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (len(items) - i) * p))
        out[k] = running
    return out
