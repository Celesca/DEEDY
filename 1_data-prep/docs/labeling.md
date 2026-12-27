# Sentiment labeling

The calibration's first objective (f1) compares simulated sentiment shares with real ones, so every real post needs a sentiment label. Labels come from an LLM, as they did for the Thai data.

## How it works

`1_data-prep/labeling/label_all_comments.py --source bluesky` reads every `posts.jsonl` and asks the model about each post's attitude toward the topic's sentiment target, which comes from `1_data-prep/topics/bluesky.json`. There are four labels:

| Label | Meaning |
|---|---|
| positive | Approval, praise, support, sympathy or enjoyment toward the target |
| neutral | About the topic, but with no clear attitude toward the target: news, questions, jokes without a stance |
| negative | Criticism, mockery, anger, distrust or disgust toward the target |
| irrelevant | Not about the topic at all: another meaning of the keyword, spam, an unrelated thread |

- **Context for replies and quotes.** A reply is sent with the text of the post it answers, and a quote with the text of the post it quotes, each up to 200 characters, so that posts like "same" or "this." can be read. Quote context is used only when the quoted post was crawled: 9,835 of the 11,395 quotes with text (86%).
- **Posts without text are not labeled.** 1,829 posts (2.9%) hold only an image, a video or a link. They are left out of labeling and of the sentiment shares but stay in the cascades. 60,400 posts are labeled, in 2,427 batches.
- **Batches and model.** Posts are sent in batches of 25 from the same topic. The default model is `openai/gpt-6-luna-decisions` through OpenRouter's Decisions API, the model that labeled the Thai data. It returns label probabilities as well as a label.
- **Text cleaning.** URLs become `[URL]` and mentions become `@user`. Texts are cut at 500 characters.
- **A topic whose target is TBD is skipped,** with a warning. No topic is TBD now.
- **Outputs.** The run writes `1_data-prep/data/bluesky/labels/post_sentiment_labels.jsonl`, one row per post with its key, topic, label, probabilities, model and prompt version, and no text. It also writes `topic_sentiment_summary.csv`, with per-topic counts and shares. Shares are computed over positive, neutral and negative only, so irrelevant posts don't dilute them.
- **Resuming.** A rerun skips posts already labeled by the same model and prompt version.

```sh
python 1_data-prep/labeling/label_all_comments.py --source bluesky --dry-run   # plan and the first prompt; no API calls
python 1_data-prep/labeling/label_all_comments.py --source bluesky --topic jaguar-copy-nothing --limit 50   # trial
python 1_data-prep/labeling/label_all_comments.py --source bluesky                # everything
python 1_data-prep/labeling/compare_labels.py <labels-a.jsonl> <labels-b.jsonl>   # Cohen's kappa and per-topic JSD
```

`--source thai`, the default, still labels the archived Thai comments exactly as before.

## Decisions (made 2026-12-14)

1. **Sentiment targets of the news topics.** Each is in `1_data-prep/topics/bluesky.json`. The six that were open:

   | Topic | Target |
   |---|---|
   | trump-musk-feud | Elon Musk |
   | louvre-heist | The Louvre (the museum and its security) |
   | zelensky-oval-office | Volodymyr Zelensky |
   | signalgate | Pete Hegseth |
   | imane-khelif | Imane Khelif |
   | kimmel-suspension | Jimmy Kimmel |

   Jensen Huang's topic measures attitude toward him personally.
2. **Brand topics measure the campaign, not the brand.** The project has studied campaigns from the start, and posts discuss the ad or the decision more than the brand. Target and Cracker Barrel had no ad, so their targets are the decision (rolling back DEI) and the rebrand. The wording of all 20 targets is in the table in [dataset-bluesky.md](dataset-bluesky.md).
3. **Posts without text are dropped** from labeling and from the shares, and kept in the cascades.
4. **Quotes get the quoted text as context** when the quoted post is already in the crawl. The 14% whose quoted post is missing are labeled without it; no extra crawl.
5. **Human agreement check.** One person (the project lead) labels 200 posts blind: 10 per topic, shuffled across topics, with seed 2027. `1_data-prep/labeling/export_human_sample.py` writes them to `1_data-prep/data/bluesky/labels/human_sample.csv` (gitignored, since it holds post text) with the text, the context, the target and an empty `human_label` column. It refuses to overwrite a file that exists. Cohen's κ against the model comes after labeling. With one human labeler there is no human-human κ.
6. **Trial before the full run.** 50 posts each from jensen-huang-affair (the main topic), ae-sydney-sweeney (a campaign target) and louvre-heist (an institution, the hardest target to read), then a read-through of the labels and their shares, then the full run.

## Status

- **The trial has not run.** The OpenRouter key in `.env` was rejected (401, "User not found"); a new key is being requested.
- **Cost is not known yet.** The model page lists $0.10 per million input tokens and $0 output, plus two more charges, including a per-request one, whose amounts the page did not show. The full run is roughly 8–10 million input tokens over 2,427 requests. The trial's charge on the OpenRouter account will give the real figure.

```sh
python 1_data-prep/labeling/label_all_comments.py --source bluesky --topic jensen-huang-affair --topic ae-sydney-sweeney --topic louvre-heist --limit 50
```
