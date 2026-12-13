# Main grid summary

## Hypervolume and overfitting (mean ± sd over runs, folds averaged per run)

| condition | algorithm | runs | HV train | HV test | overfit |
|---|---|---|---|---|---|
| hand-set | (single point) | — | — | 0.434 | — |
| base | moead | 30 | 0.755 ± 0.005 | 0.652 ± 0.014 | 0.691 ± 0.116 |
| base | nsga2 | 30 | 0.774 ± 0.005 | 0.672 ± 0.017 | 0.818 ± 0.040 |
| base | random | 30 | 0.743 ± 0.002 | 0.747 ± 0.022 | 0.691 ± 0.074 |
| base | smsemoa | 30 | 0.772 ± 0.004 | 0.662 ± 0.010 | 0.801 ± 0.065 |
| ival | moead | 30 | 0.739 ± 0.036 | 0.690 ± 0.022 | 0.429 ± 0.108 |
| ival | nsga2 | 30 | 0.753 ± 0.040 | 0.700 ± 0.021 | 0.472 ± 0.095 |
| ival | random | 30 | 0.738 ± 0.034 | 0.691 ± 0.022 | 0.279 ± 0.118 |
| ival | smsemoa | 30 | 0.750 ± 0.039 | 0.700 ± 0.020 | 0.476 ± 0.132 |
| kol | moead | 30 | 0.754 ± 0.004 | 0.654 ± 0.016 | 0.694 ± 0.093 |
| kol | nsga2 | 30 | 0.778 ± 0.005 | 0.671 ± 0.018 | 0.812 ± 0.064 |
| kol | random | 30 | 0.745 ± 0.003 | 0.738 ± 0.018 | 0.684 ± 0.059 |
| kol | smsemoa | 30 | 0.774 ± 0.004 | 0.664 ± 0.010 | 0.801 ± 0.053 |
| worst | moead | 30 | 0.655 ± 0.007 | 0.663 ± 0.014 | 0.624 ± 0.111 |
| worst | nsga2 | 30 | 0.679 ± 0.007 | 0.677 ± 0.014 | 0.810 ± 0.057 |
| worst | random | 30 | 0.641 ± 0.005 | 0.736 ± 0.020 | 0.688 ± 0.076 |
| worst | smsemoa | 30 | 0.675 ± 0.007 | 0.672 ± 0.011 | 0.793 ± 0.059 |

## Wilcoxon rank-sum on per-run test HV (p-values)

**base**

| | moead | nsga2 | random | smsemoa |
|---|---|---|---|---|
| moead | — | 3.06e-05 | 2.87e-11 | 0.0057 |
| nsga2 | 3.06e-05 | — | 5.77e-11 | 0.0147 |
| random | 2.87e-11 | 5.77e-11 | — | 2.87e-11 |
| smsemoa | 0.0057 | 0.0147 | 2.87e-11 | — |

**kol**

| | moead | nsga2 | random | smsemoa |
|---|---|---|---|---|
| moead | — | 0.00109 | 2.87e-11 | 0.0057 |
| nsga2 | 0.00109 | — | 7.03e-11 | 0.152 |
| random | 2.87e-11 | 7.03e-11 | — | 2.87e-11 |
| smsemoa | 0.0057 | 0.152 | 2.87e-11 | — |

**worst**

| | moead | nsga2 | random | smsemoa |
|---|---|---|---|---|
| moead | — | 0.000195 | 2.87e-11 | 0.0141 |
| nsga2 | 0.000195 | — | 3.88e-11 | 0.0919 |
| random | 2.87e-11 | 3.88e-11 | — | 2.87e-11 |
| smsemoa | 0.0141 | 0.0919 | 2.87e-11 | — |

**ival**

| | moead | nsga2 | random | smsemoa |
|---|---|---|---|---|
| moead | — | 0.0811 | 0.988 | 0.0668 |
| nsga2 | 0.0811 | — | 0.0736 | 0.965 |
| random | 0.988 | 0.0736 | — | 0.0837 |
| smsemoa | 0.0668 | 0.965 | 0.0837 | — |

- kol vs base, moead: test HV 0.654 vs 0.652, p = 0.824
- kol vs base, nsga2: test HV 0.671 vs 0.672, p = 0.906
- kol vs base, random: test HV 0.738 vs 0.747, p = 0.0668
- kol vs base, smsemoa: test HV 0.664 vs 0.662, p = 0.451
- worst vs base, moead: test HV 0.663 vs 0.652, p = 0.00453
- worst vs base, nsga2: test HV 0.677 vs 0.672, p = 0.104
- worst vs base, random: test HV 0.736 vs 0.747, p = 0.0333
- worst vs base, smsemoa: test HV 0.672 vs 0.662, p = 0.00148
- ival vs base, moead: test HV 0.690 vs 0.652, p = 7.44e-09
- ival vs base, nsga2: test HV 0.700 vs 0.672, p = 9.9e-07
- ival vs base, random: test HV 0.691 vs 0.747, p = 7.73e-10
- ival vs base, smsemoa: test HV 0.700 vs 0.662, p = 3.66e-09

## Held-out campaign: picked solution vs hand-set (mean over runs)

| condition | algorithm | fold | hand f1 | picked f1 | best-on-front f1 | hand f2 | picked f2 |
|---|---|---|---|---|---|---|---|
| base | nsga2 | KFC Bucket Ware | 0.113 | 0.131 | 0.105 | 0.478 | 0.070 |
| base | nsga2 | MK Buffet | 0.142 | 0.219 | 0.190 | 0.377 | 0.106 |
| base | nsga2 | Parameter Gelato | 0.288 | 0.260 | 0.221 | 0.501 | 0.102 |
| base | nsga2 | วิ่งแลกแว่น / Top Charoen | 0.321 | 0.353 | 0.313 | 0.265 | 0.237 |
| base | nsga2 | ไทยช่วยไทยพลัส | 0.420 | 0.451 | 0.423 | 0.457 | 0.102 |
| ival | nsga2 | KFC Bucket Ware | 0.113 | 0.170 | 0.085 | 0.478 | 0.069 |
| ival | nsga2 | MK Buffet | 0.142 | 0.254 | 0.170 | 0.377 | 0.105 |
| ival | nsga2 | Parameter Gelato | 0.288 | 0.270 | 0.205 | 0.501 | 0.106 |
| ival | nsga2 | วิ่งแลกแว่น / Top Charoen | 0.321 | 0.386 | 0.299 | 0.265 | 0.233 |
| ival | nsga2 | ไทยช่วยไทยพลัส | 0.420 | 0.412 | 0.367 | 0.457 | 0.104 |
| kol | nsga2 | KFC Bucket Ware | 0.113 | 0.130 | 0.099 | 0.478 | 0.069 |
| kol | nsga2 | MK Buffet | 0.142 | 0.235 | 0.204 | 0.377 | 0.100 |
| kol | nsga2 | Parameter Gelato | 0.288 | 0.263 | 0.227 | 0.501 | 0.101 |
| kol | nsga2 | วิ่งแลกแว่น / Top Charoen | 0.321 | 0.363 | 0.332 | 0.265 | 0.236 |
| kol | nsga2 | ไทยช่วยไทยพลัส | 0.420 | 0.456 | 0.407 | 0.457 | 0.098 |
| worst | nsga2 | KFC Bucket Ware | 0.113 | 0.061 | 0.044 | 0.478 | 0.080 |
| worst | nsga2 | MK Buffet | 0.142 | 0.188 | 0.171 | 0.377 | 0.053 |
| worst | nsga2 | Parameter Gelato | 0.288 | 0.257 | 0.208 | 0.501 | 0.125 |
| worst | nsga2 | วิ่งแลกแว่น / Top Charoen | 0.321 | 0.416 | 0.392 | 0.265 | 0.222 |
| worst | nsga2 | ไทยช่วยไทยพลัส | 0.420 | 0.485 | 0.452 | 0.457 | 0.104 |

## KOL configuration of picked solutions (600 run-folds)

- grounding: name_only 314, post 146, grounded 140
- language: thai_context 381, generic_translated 219
- stance: 3 206, 2 193, 1 104, 0 97
- model: typhoon2.5-4b 300, qwen3.5-9b 300
- gain: 0.441 ± 0.285
