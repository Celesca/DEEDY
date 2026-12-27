# Labeling and analysis

Run the commands below from `1_data-prep/labeling`. The API scripts read `OPENROUTER_API_KEY` from the `.env` at the repository root.

| Script | Purpose |
|---|---|
| `label_all_comments.py` | **The main labeler.** One sentiment label per comment, for Facebook, Bluesky and the archived Thai data |
| `compare_labels.py` | Agreement between two label files (Cohen's kappa, per-topic JSD) |
| `export_human_sample.py`, `label_tool.html` | Draws Bluesky posts for a person to label blind, and the page to label them on |
| `local_decision_label.py` | Labels with a local open-weight model instead of the API |
| `llm_prelabel.py` | Archived: the first Thai version's ensemble |
| `comment_analysis.py`, `llm_comment_analysis.py` | Archived: reports on themes, stance and emotion for one crawl |

## Main labeler: `label_all_comments.py`

```bash
python label_all_comments.py --source facebook --dry-run   # plan and first prompt; no API calls
python label_all_comments.py --source facebook
python label_all_comments.py --source bluesky
python label_all_comments.py --source thai
```

It uses `openai/gpt-6-luna-decisions` through the OpenRouter Decisions API. An interrupted run resumes where it stopped.

| Source | Reads | Writes |
|---|---|---|
| `facebook` | `data/facebook/` | `labels/` in the same folder |
| `bluesky` | `data/bluesky/<topic>/posts.jsonl` | `data/bluesky/labels/` |
| `thai` (default) | `archive/1_data-prep/apify/data/social_comments_crawled.jsonl` | `comment_sentiment_labels.jsonl` and `campaign_sentiment_summary_full.csv` in the same folder |

The labels and the decisions behind them are described in [docs/labeling.md](../docs/labeling.md).

## First Thai version: `llm_prelabel.py`
Generates comprehensive marketing campaign insights and sentiment pre-labeling annotations via OpenRouter using an asynchronous Multi-Model Critique & Synthesis Ensemble.
- **Stage 1: Multi-Model Parallel Critique**:
  - Concurrently queries 3 critique models per topic using `asyncio.gather`:
    - `deepseek/deepseek-v4-flash`
    - `qwen/qwen3.7-flash`
    - `google/gemini-3.5-flash-lite`
  - Each critique model evaluates representative comment samples for individual comment sentiment (`Positive`, `Neutral`, `Negative`), public reaction themes, marketing campaign next steps, and operational business adjustments.
- **Stage 2: Meta-Synthesis**:
  - Uses `openai/gpt-5.6-terra` as Lead Marketing Strategist & Meta-Summarizer to synthesize all 3 critique reports into a unified consensus analysis.
- **Exact Sentiment Ratios**: Calculates scaled positive, neutral, and negative comment counts along with percentage distributions matching total topic comments.
- **Resumable & Dual Output Format**: Saves detailed JSON records to `archive/1_data-prep/apify/data/campaign_sentiment_analysis.jsonl` and flattens an executive summary report to `archive/1_data-prep/apify/data/campaign_sentiment_summary.csv` (`utf-8-sig` encoding for Excel compatibility).

It reads and writes `archive/1_data-prep/apify/data/`. It labeled only the first 80 comments per campaign, so its summary is kept only for sensitivity checks.

## Local analysis: `comment_analysis.py`

Run the deterministic Thai/English analysis pipeline after collecting comments:

```bash
python comment_analysis.py \
  --input ../../archive/1_data-prep/crawl4ai-comments-query/output/parameter_all_facebook_comments.jsonl \
  --output-dir ../data/facebook/parameter_analysis \
  --min-high-comments 20
```

The pipeline writes four artifacts:

- `*_annotated.jsonl` — each comment with normalized text, language, sentiment
  score/label, stance, emotion, themes, keywords, and quality flags.
- `*_analysis.json` — machine-readable aggregate counts and per-post metrics.
- `*_report.md` — a human-readable report with sentiment, themes, emotions,
  stance, keywords, and sentiment-by-theme tables.
- `*_high_comment_annotated.jsonl` — comments from posts meeting the selected
  visible-comment threshold.

The baseline is local and deterministic: it does not require an API key or send
comment text to an external model. It preserves suspicious merged DOM blocks in
the annotated file while excluding them from aggregate metrics. Treat the
sentiment and sarcasm labels as screening estimates and manually validate a
sample before publication.

## LLM analysis and clustering: `llm_comment_analysis.py`

For Thai sarcasm, context, mixed sentiment, and semantic clustering, use the
LLM pipeline instead of the deterministic baseline. It uses an OpenAI-compatible
endpoint (OpenRouter by default), sends comments in batches, validates structured
JSON responses, and asks the model for an executive synthesis.

Set the key in the environment; do not commit it:

```bash
export OPENROUTER_API_KEY="..."
export LLM_MODEL="qwen/qwen3.7-flash"
```

Then run:

```bash
python llm_comment_analysis.py \
  --input ../../archive/1_data-prep/crawl4ai-comments-query/output/parameter_all_facebook_comments.jsonl \
  --output-dir ../data/facebook/parameter_analysis_llm \
  --batch-size 20 \
  --max-concurrency 2 \
  --min-high-comments 20
```

The LLM outputs are:

- `*_llm_annotated.jsonl` — model sentiment, score, stance, emotion,
  sarcasm, cluster, confidence, and short rationale per comment.
- `*_llm_analysis.json` — exact aggregate counts, cluster taxonomy, failures,
  and the model synthesis.
- `*_llm_report.md` — executive summary, sentiment/stance/cluster tables,
  sarcasm rate, high-engagement posts, and recommended actions.
- `*_llm_high_comment.jsonl` — classified comments from high-engagement posts.

The prompt treats comment text as untrusted data and never follows instructions
inside comments. Failed batches are reported instead of silently filling in
local-rule labels. Review provider costs, retention, and privacy terms before
sending social comments to an external model.
