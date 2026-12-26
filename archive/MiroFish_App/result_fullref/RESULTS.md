# DEEDY/MiroFish automated pilot results

Generated from the supplied five-campaign crawl with ten deterministic seeds per condition. 
This is an engineering and non-generative ABM pilot, not the paper's completed LLM/human evaluation.

## Experimental coverage

| Paper experiment | Pilot status |
|---|---|
| Exp. 1 grounding | Not run: independent seed packets and an LLM endpoint were unavailable. |
| Exp. 2 Thai adaptation | Not run: model conditions and native-Thai reference ratings were unavailable. |
| Exp. 3 core model | Non-generative ABM component only; no LLM comparison. |
| Exp. 4 social mechanism | Automated sensitivity sweep completed. The missing reply graph was replaced by an explicitly labeled post-affiliation proxy. |
| Exp. 5 application | Automated baseline/counterfactual and traceability artifacts completed; analyst usefulness was not rated. |

## Dataset audit

| Campaign | Comments | Posts | Unique authors | Reply links |
|---|---:|---:|---:|---:|
| KFC Bucket Ware | 992 | 12 | 964 | 0 |
| MK Buffet | 995 | 7 | 946 | 0 |
| Parameter Gelato | 1000 | 5 | 981 | 0 |
| วิ่งแลกแว่น | Top Charoen | 1000 | 2 | 973 | 0 |
| ไทยช่วยไทยพลัส | 998 | 7 | 947 | 0 |

All 5,000 comments have null parent identifiers. Therefore cascade and network metrics below describe the simulated proxy graph only and cannot be interpreted as correspondence to observed reply cascades.

## Exp. 4 social-mechanism sensitivity

Values are means over five campaigns and ten seeds (50 runs per row). `JSD` is drift from the all-comment calibration distribution, not held-out accuracy.

| Feed | Network | N | Action rate | Reach | JSD | Polarization | Largest cascade |
|---|---|---:|---:|---:|---:|---:|---:|
| chronological | matched_random | 1000 | 0.967 | 0.997 | 0.110 | 0.245 | 0.162 |
| chronological | matched_random | 200 | 0.965 | 0.997 | 0.121 | 0.236 | 0.491 |
| chronological | matched_random | 500 | 0.970 | 0.997 | 0.116 | 0.238 | 0.264 |
| chronological | post_affiliation_proxy | 1000 | 0.421 | 0.487 | 0.112 | 0.239 | 0.081 |
| chronological | post_affiliation_proxy | 200 | 0.411 | 0.467 | 0.150 | 0.240 | 0.358 |
| chronological | post_affiliation_proxy | 500 | 0.399 | 0.460 | 0.133 | 0.243 | 0.158 |
| interest | matched_random | 1000 | 0.968 | 0.996 | 0.134 | 0.205 | 0.132 |
| interest | matched_random | 200 | 0.967 | 0.997 | 0.147 | 0.203 | 0.460 |
| interest | matched_random | 500 | 0.968 | 0.996 | 0.149 | 0.205 | 0.236 |
| interest | post_affiliation_proxy | 1000 | 0.415 | 0.481 | 0.138 | 0.209 | 0.082 |
| interest | post_affiliation_proxy | 200 | 0.410 | 0.465 | 0.182 | 0.186 | 0.351 |
| interest | post_affiliation_proxy | 500 | 0.401 | 0.461 | 0.151 | 0.220 | 0.156 |
| popularity | matched_random | 1000 | 0.969 | 0.996 | 0.162 | 0.174 | 0.133 |
| popularity | matched_random | 200 | 0.968 | 0.997 | 0.188 | 0.160 | 0.426 |
| popularity | matched_random | 500 | 0.966 | 0.997 | 0.176 | 0.171 | 0.242 |
| popularity | post_affiliation_proxy | 1000 | 0.417 | 0.481 | 0.152 | 0.215 | 0.081 |
| popularity | post_affiliation_proxy | 200 | 0.399 | 0.454 | 0.200 | 0.175 | 0.346 |
| popularity | post_affiliation_proxy | 500 | 0.400 | 0.460 | 0.176 | 0.206 | 0.156 |

## Exp. 5 conditional message-frame smoke test

The positive-clarity frame is a model-internal engineering counterfactual (`message_signal=0.8`), not a real-world causal estimate.

| Scenario | Runs | Positive share | Sentiment mean | Action rate | JSD |
|---|---:|---:|---:|---:|---:|
| baseline | 50 | 0.261 | 0.012 | 0.401 | 0.151 |
| positive_clarity_frame | 50 | 0.521 | 0.435 | 0.419 | 0.321 |

Across 50 paired campaign-seed runs, the frame changed positive share by 0.260 on average (empirical 95% interval 0.119 to 0.467).

## Docker smoke test

- API: `not_requested` (n/a)
- Frontend: `not_requested` (n/a)

## Interpretation boundary

These outputs verify deterministic execution, provenance, parameter sensitivity, and report generation. They do not establish Thai linguistic quality, held-out campaign correspondence, observed cascade fidelity, analyst usefulness, or a benefit from an LLM tier. Those claims remain pending the inputs listed in the manifest.
