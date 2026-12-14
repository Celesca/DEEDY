# Sentiment labeling

The calibration's first objective (f1) compares simulated sentiment shares with real ones, so every real post needs a sentiment label. Labels come from an LLM, as they did for the Thai data.

## How it works

`1_data-prep/apify/label_all_comments.py --source bluesky` reads every `posts.jsonl` and asks the model about each post's attitude toward the topic's sentiment target, which comes from `topics.json`. There are four labels:

| Label | Meaning |
|---|---|
| positive | Approval, praise, support, sympathy or enjoyment toward the target |
| neutral | About the topic, but with no clear attitude toward the target: news, questions, jokes without a stance |
| negative | Criticism, mockery, anger, distrust or disgust toward the target |
| irrelevant | Not about the topic at all: another meaning of the keyword, spam, an unrelated thread |

- **Context for replies.** A reply is sent together with the text of the post it answers, up to 200 characters, so that replies like "same" can be read.
- **Batches and model.** Posts are sent in batches of 25 from the same topic. The default model is `openai/gpt-6-luna-decisions` through OpenRouter's Decisions API, the model that labeled the Thai data. It returns label probabilities as well as a label.
- **Text cleaning.** URLs become `[URL]` and mentions become `@user`. Texts are cut at 500 characters.
- **Topics with a TBD target are skipped,** with a warning.
- **Outputs.** The run writes `1_data-prep/bluesky/data/labels/post_sentiment_labels.jsonl`, one row per post with its key, topic, label, probabilities, model and prompt version, and no text. It also writes `topic_sentiment_summary.csv`, with per-topic counts and shares. Shares are computed over positive, neutral and negative only, so irrelevant posts don't dilute them.
- **Resuming.** A rerun skips posts already labeled by the same model and prompt version.

```sh
python 1_data-prep/apify/label_all_comments.py --source bluesky --dry-run   # plan and the first prompt; no API calls
python 1_data-prep/apify/label_all_comments.py --source bluesky --topic jaguar-copy-nothing --limit 50   # trial
python 1_data-prep/apify/label_all_comments.py --source bluesky                # everything
python 1_data-prep/apify/compare_labels.py <labels-a.jsonl> <labels-b.jsonl>   # Cohen's kappa and per-topic JSD
```

`--source thai`, the default, still labels the archived Thai comments exactly as before.

## Decisions needed

None of these have been made yet. The full run should wait for them.

1. **Six sentiment targets.**
   - The topics: Trump–Musk feud, Louvre heist, Zelensky Oval Office, Signalgate, Imane Khelif, Kimmel suspension.
   - For several of them the choice decides the sign of the result. Attitude toward Zelensky and attitude toward Trump and Vance point in opposite directions.
2. **Targets of the brand topics.**
   - Posts about the American Eagle ad mostly discuss Sydney Sweeney and the ad itself, not the brand.
   - Measuring toward "the campaign or ad" rather than "the brand" may fit what people actually write.
3. **Posts without text** (2.9%).
   - Option A: drop them before labeling.
   - Option B: let the model label them from their emoji or as neutral.
   - Dropping avoids inflating the neutral share.
4. **Quote posts.**
   - Today a quote is labeled without the text it quotes. Many quotes, such as "this.", can't be read without it.
   - Adding the quoted text as context, as is done for replies, is a small change.
5. **Human agreement check.**
   - Have team members label a stratified sample, for example 200 posts across topics, and compare them with the model using `compare_labels.py`.
   - Someone needs to be chosen as the human labeler.
6. **Trial before the full run.**
   - Label 50 posts from each of two or three topics and read them before labeling all ~62,000 posts, about 2,500 batches.
