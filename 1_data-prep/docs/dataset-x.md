# The X dataset

Reply trees under the seed posts in [`topics/topics.json`](../topics/topics.json) (listed in [topics-x.md](topics-x.md)),
crawled with `apify/crawl_x_replies.py --actor xquik --max-per-ref 2000` and cleaned with `x/clean_replies.py`.
Counts as of 2026-12-31. The data sits in `1_data-prep/data/x/clean/replies.jsonl` (gitignored, team only).

- **Posts**: every row, seed posts included. Keep them all for the reply trees.
- **Pool**: rows with `label_pool` true, fit for sentiment labeling. The team picks its labeling sample from the pool; nothing is sampled here.
- **Nested**: replies at depth 2 or more.

| # | Topic | Seed posts | Posts | Pool | Nested | Max depth | not_en | repeat | user_cap |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Avengers: Doomsday | 4 | 2,068 | 1,524 | 686 | 10 | 441 | 18 | 81 |
| 2 | KPop Demon Hunters | 4 | 1,600 | 1,235 | 496 | 12 | 294 | 18 | 49 |
| 3 | Severance season 2 | 5 | 1,759 | 1,286 | 492 | 14 | 436 | 2 | 30 |
| 4 | Kendrick Lamar Super Bowl LIX halftime show | 3 | 2,187 | 1,766 | 1,457 | 16 | 269 | 5 | 144 |
| 5 | Nintendo Switch 2 reveal and pricing | 4 | 2,071 | 1,668 | 1,014 | 17 | 241 | 10 | 148 |
| 6 | GPT-6.3 Astra launch | 2 | 2,048 | 1,445 | 1,149 | 15 | 435 | 40 | 126 |
| 7 | SpaceX Starship booster catch | 2 | 2,703 | 2,221 | 1,663 | 12 | 389 | 6 | 85 |
| 8 | Luka Doncic trade to the Lakers | 2 | 3,808 | 3,188 | 3,127 | 11 | 401 | 18 | 199 |
| 9 | Shohei Ohtani 50/50 season | 3 | 1,978 | 1,452 | 681 | 10 | 442 | 2 | 79 |
| 10 | PSG win the 2025 and 2026 Champions League | 4 | 2,448 | 1,400 | 774 | 7 | 969 | 21 | 53 |
| 11 | Labubu movie | 3 | 2,636 | 1,751 | 678 | 12 | 821 | 7 | 54 |
| 12 | Jensen Huang affair | 4 | 2,225 | 1,570 | 586 | 8 | 575 | 35 | 41 |
| 13 | Astronomer CEO kiss cam | 2 | 1,943 | 1,686 | 1,231 | 8 | 199 | 10 | 46 |
| 14 | CrowdStrike outage | 2 | 1,649 | 1,361 | 797 | 22 | 164 | 0 | 122 |
| 15 | UnitedHealthcare CEO shooting | 2 | 1,961 | 1,666 | 1,065 | 7 | 235 | 12 | 46 |
| 16 | Imane Khelif at Paris 2024 | 2 | 2,065 | 1,311 | 1,047 | 71 | 322 | 54 | 376 |
| 17 | Election of Pope Leo XIV | 2 | 2,050 | 1,481 | 1,307 | 18 | 375 | 28 | 164 |
| 18 | American Eagle 'Sydney Sweeney Has Great Jeans' | 3 | 2,618 | 2,205 | 1,243 | 14 | 280 | 15 | 115 |
| 19 | Jaguar 'Copy Nothing' rebrand | 2 | 2,485 | 2,146 | 854 | 9 | 254 | 1 | 82 |
| 20 | Coca-Cola AI holiday ad 2024 | 2 | 1,428 | 1,242 | 557 | 14 | 94 | 0 | 90 |
| | **Total** | **57** | **43,730** | **33,604** | **20,904** | | **7,636** | **302** | **2,130** |

Smallest pool: 1,235; median 1,547; largest 3,188. Every topic has at least 1,000.

## Why rows are out of the pool

| drop_reason | Rows | Meaning |
|---|---|---|
| `root` | 57 | the seed post itself |
| `not_en` | 7,636 | X does not tag it English (`qme`, media only, is most of the rest) |
| `no_text` | 1 | nothing left once @mentions, links and emoji are taken out |
| `repeat` | 302 | the same account already posted the same text in the topic |
| `user_cap` | 2,130 | the account already has 3 replies in the topic's pool; its earliest 3 stay |

Short replies ("congratulations", "free him") stay in the pool: they carry clear sentiment.

## Limits to know

- **Posts with more than 2,000 replies are cut at the crawl cap**, e.g. the Luka Doncic posts (18k and 10k replies) and SpaceX (11k). Their trees are partial.
- **X shows fewer replies than its counter.** The counter includes deleted, hidden and suspended replies; some posts gave about half (UnitedHealthcare 355 of 1,519).
- **38 replies have a parent X did not return** (`parent_in_data` false): they keep their depth but their branch does not join the tree.
- **219 replies were hidden by the seed post's author** (`hidden` true). They are in the pool like any other.
- **Imane Khelif has a 71-deep thread** of two accounts arguing; the user cap keeps it from dominating the pool, but it skews the topic's depth.

## Sentiment labels

Every reply in the pool is labeled by `typesafe/jev-1.16` (a decisions model on OpenRouter) with
`labeling/label_all_comments.py --source x`, prompt `deedy-x-sentiment-v1`: positive, negative, neutral
or not_related toward each topic's `sentiment_target`, with the parent's text as context. Outputs are in
`1_data-prep/data/x/labels/` (gitignored): `reply_sentiment_labels.jsonl` (with probabilities),
`topic_sentiment_summary.csv` and `replies_labeled.csv`.

UnitedHealthcare's target was first the insurer; 56% of its replies came out not_related because
the talk is about the shooter, so the target became "Luigi Mangione and the shooting" and the topic
was labeled again.

**Agreement with a human**, on 100 replies (5 per topic, `labeling/export_human_sample.py --source x
--per-topic 5`, seed 2027) labeled by one person without seeing Jev's labels, after the person
accepted 20 corrections of their own slips:

| | Value |
|---|---|
| Cohen's κ, 4 labels | **0.625** (bootstrap 95% CI 0.50-0.74) |
| Accuracy | 0.75 |
| κ on pos/neu/neg, rows both call related (n=86) | 0.692 (accuracy 0.81) |

| Human \ Jev | positive | neutral | negative | not_related | Recall |
|---|---|---|---|---|---|
| positive (32) | 25 | 3 | 3 | 1 | 0.78 |
| neutral (16) | 2 | 7 | 6 | 1 | 0.44 |
| negative (42) | 2 | 0 | 38 | 2 | 0.90 |
| not_related (10) | 1 | 1 | 3 | 5 | 0.50 |

- **Jev under-calls neutral** and calls it negative instead, as Darwin did on Bluesky: the negative
  share per topic is likely too high and the neutral share too low. Read shares as a ranking of topics
  more than as exact targets.
- The 20 corrections were proposed while looking at Jev's labels, which can push κ up. A second person
  labeling the same 100 blind would give an unbiased figure; 100 rows also leave a wide interval.

## Privacy

User ids and reply ids are salted hashes, `@handles` in the text are `@user`, e-mail addresses and phone numbers are `[email]` and `[phone]`, and profile text (name, bio, location, pictures) is dropped.
The salt is `1_data-prep/data/x/pseudonym_salt.txt`. Never share it with the raw crawl, which can undo the pseudonyms. The text itself can still be searched on X, so share the data inside the team only.
