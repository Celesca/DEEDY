"""Simulated coverage of candidate 95% intervals for a paired pooled-JSD difference (5 campaigns x 20 seeds x 8).
    python tests/sim_coverage.py [--sims 600] [--boot 1000]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
from synth import T, draw_counts  # noqa: E402
from eval_stats import bootstrap_jsd, common_seed_blocks, interval, jsd, permutation_p, pooled_jsd  # noqa: E402

POS = np.tile([.03, .45, .52], (5, 1))                       # typical positive-skewed LLM panel
MILD = np.tile([.10, .45, .45], (5, 1))
UNI = np.full((5, 3), 1 / 3)
NEAR = .85 * T + .15 * UNI
SCEN = {                                                    # name: (arm A, arm B, kwargs)
    "null, same far arm": (POS, POS, {}),
    "null, clustered (conc 6)": (POS, POS, dict(conc=6.)),
    "null, clustered + shared seed": (POS, POS, dict(conc=6., share=True)),
    "null, under-dispersed quota": (MILD, MILD, dict(quota=True)),
    "null, both near target": (NEAR, NEAR, {}),
    "null, both exactly at target": (T, T, {}),
    "far vs mild": (POS, MILD, {}),
    "far vs uniform (echoed attitude)": (POS, UNI, dict(conc=20., share=True)),
    "far vs near target": (POS, NEAR, {}),
    "far vs exactly target": (POS, T, {}),
}


def jackknife(blocks, targets, coef):
    th = (coef @ pooled_jsd(blocks, targets)); var = bias = 0.
    for c, b in enumerate(blocks):
        S = b.shape[1]
        loo = coef @ jsd(targets[c], (b.sum(1)[:, None] - b)) / len(blocks)
        var += (S - 1) / S * ((loo - loo.mean()) ** 2).sum(); bias += (S - 1) * (loo.mean() - th[c] / len(blocks))
    return bias, np.sqrt(var)


def methods(blocks, coef, n_boot, seed):
    th = float((coef @ pooled_jsd(blocks, T)).mean())
    reps = np.einsum("a,bac->b", coef, bootstrap_jsd(blocks, T, n_boot, seed)) / 5
    lo, hi = np.quantile(reps, [.025, .975]); bias = reps.mean() - th
    z0 = stats.norm.ppf(np.clip((reps < th).mean(), 1e-3, 1 - 1e-3))
    bc = np.quantile(reps, stats.norm.cdf(2 * z0 + np.array([-1.96, 1.96])))
    jb, js = jackknife(blocks, T, coef); t = stats.t.ppf(.975, 95)
    S = [b.shape[1] for b in blocks]
    rb = interval(th, reps, S); r = interval(th, reps, S, js ** 2)
    return {"percentile": (lo, hi), "basic": (2 * th - hi, 2 * th - lo), "BC": tuple(bc),
            "pct-2bias": (lo - 2 * bias, hi - 2 * bias), "jack-t": (th - jb - t * js, th - jb + t * js),
            "boot-t": (rb["ci_low"], rb["ci_high"]), "used": (r["ci_low"], r["ci_high"])}, th


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--sims", type=int, default=600); ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--perm", type=int, default=0, help="also report permutation size with this many draws")
    a = ap.parse_args(); coef = np.array([-1., 1.])
    first = True
    for name, (pa, pb, kw) in SCEN.items():
        rng = np.random.default_rng(1); kw = dict(kw); share = kw.pop("share", False)
        # true value: the calls' marginal distribution equals p because Dirichlet/quota draws have mean p
        truth = (jsd(T, pb) - jsd(T, pa)).mean()
        hit, width, ests, rej = {}, {}, [], 0
        for i in range(a.sims):
            sh = rng.random((5, 20, 3)) if share else None
            counts = np.stack([draw_counts(rng, pa, shared=sh, **kw), draw_counts(rng, pb, shared=sh, **kw)])
            m, th = methods(common_seed_blocks(counts), coef, a.boot, i); ests.append(th)
            for k, (lo, hi) in m.items():
                hit[k] = hit.get(k, 0) + (lo <= truth <= hi); width[k] = width.get(k, 0) + hi - lo
            if a.perm:
                rej += permutation_p(counts, T, coef, [1, 0], a.perm, i) < .05
        if first:
            print(f"{'scenario':36s} truth   bias  " + " ".join(f"{k:>12s}" for k in hit) + ("  perm-rej" if a.perm else "")); first = False
        print(f"{name:36s} {truth:+.3f} {np.mean(ests) - truth:+.4f} " + " ".join(f"{v / a.sims:12.3f}" for v in hit.values())
              + (f"  {rej / a.sims:.3f}" if a.perm else "") + f"   width {width['used'] / a.sims:.3f}", flush=True)


if __name__ == "__main__":
    main()
