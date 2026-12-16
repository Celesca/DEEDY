# English test: US ads, YouTube comments (locked before any comment was collected)

Purpose: run the method frozen after Amendment 5c once on campaigns it was never tuned on.

## Data
- 10 brand ads from Super Bowl LIX (Feb 2025). Rule: every `brand_ad` with at least 200 cleaned comments in the table published by github.com/bulut19/super-bowl-ad-scorecard. Comment count was the only criterion.
- Real comments: public top-level YouTube comments through the official Data API. Usernames and channel ids are never stored. Non-English, empty, link-only and repeated bot text removed; then a random sample of up to 1,000 per ad (seed 20261216).
- Scenario text: what the ad shows and offers, from press coverage. No reception, rankings or sentiment.
- People: 1,600 new adults from Nemotron-Personas-USA (160 per ad, no overlap with the Thai study), original English text, no localisation.

## Pipelines
| Arm | People | Comment |
|---|---|---|
| A | DEEDY's 8 personas, adapted to the US | DEEDY prompt in English, one call for 8 agents |
| B | Nemotron | same prompt as A |
| C | Nemotron | 8 drafts, mood order random |
| D | Nemotron | 8 drafts, mood order from the person's appraisal |

C and D keep the Thai settings: mean of 5 appraisals, score = relevance + value + trust - access difficulty (`hassle` collected, not used), rank inside the ad, noise 0, mood shares and style samples only from the other 9 ads, draft chosen by the Gemma label pair. Models: Qwen3-8B-AWQ, Gemma-3-12B.

## Primary outcomes (both models must agree)
1. Absolute gap in negative share, D against A, mean over ads.
2. JSD to the real mix, D against A.
3. Same person across models: correlation of comment sentiment inside ads, D against C.
95% intervals: bootstrap over ads for 1 and 2, over people for 3. Outcome 3 is also reported with Qwen labels.

## Secondary
JSD against two trivial guesses (mean of the other ads, equal thirds); classifier AUC real against simulated; A against B; whether the mean appraisal of an ad tracks its real negative share (10 points, exploratory).

## Expected to fail
- D gives nearly the same mix to every ad by design, so it cannot rank ads.
- D may not beat the trivial guesses.

## Known weaknesses
- The author of this plan saw automatic sentiment per ad (7-40% negative, from that project) and press reception while collecting ad facts. Neither is used in prompts or settings.
- The models read a description, not the video. They may have met these ads in training.
- C and D write comments only; A and B may also like, share or stay silent. Only posted text is compared.
- Labels are by AI. At least 150 real comments need a blind check by a person.
- YouTube viewers of an ad upload are not the US population that Nemotron represents.

Any change after comments are opened is listed below as a deviation.
## Deviations
