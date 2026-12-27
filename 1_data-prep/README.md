# Data preparation

Collects social media comments for each topic and labels their sentiment. The output is the real-world data that the calibration in [`3_evo-calibration/`](../3_evo-calibration/) is compared against.

## Layout

| Path | Contents |
|---|---|
| `topics/` | Input: the topics to crawl. `topics.json` holds post links from any platform, `bluesky.json` holds Bluesky search queries |
| `crawl4ai-comments-query/` | Facebook and TikTok crawler, using a logged-in browser |
| `bluesky/` | Bluesky crawler, using the official API |
| `apify/` | Crawler that uses paid Apify Actors, and the archived Thai data |
| `labeling/` | Every labeling and analysis script |
| `data/` | Output of every crawler and of the labeler. Gitignored |
| `paths.py` | The locations above. Scripts import them from here |

Everything new goes to `data/`:

```text
data/
├── facebook/                      facebook_<topic>.jsonl, labels/
├── tiktok/                        tiktok_<topic>.jsonl
├── bluesky/<topic>/               posts.jsonl and more; labels in bluesky/labels/
└── apify/                         <topics file name>.jsonl
```

`data/` holds comments and profiles written by real people, and this repository is public. Never commit it. Share it with the team privately.

The Thai data of the earlier paper stays in `apify/data/` and `crawl4ai-comments-query/output/`, because the simulator and the calibration read it there. New crawls never write to those folders.

## Collect and label Facebook comments

Commands are for PowerShell, from the repository root.

1. Install the crawler and log in to Facebook once. See steps 1–3 of the [crawler README](crawl4ai-comments-query/README.md). Then activate its environment:

   ```powershell
   1_data-prep\crawl4ai-comments-query\.venv\Scripts\Activate.ps1
   $env:PYTHONUTF8 = "1"
   ```

2. Add the topic to `topics/topics.json`:

   ```json
   {
     "topic": "Avengers: Doomsday",
     "ref": ["https://www.facebook.com/<page>/posts/<id>"],
     "sentiment_target": "What the sentiment is about",
     "background": "Neutral facts a reader needs to understand the comments"
   }
   ```

   Write anything specific to one topic in `sentiment_target` and `background`. The labeling prompt is the same for every topic.

3. Crawl. A rerun adds only comments that are not saved yet.

   ```powershell
   python 1_data-prep\crawl4ai-comments-query\run_reply_crawl.py facebook --profile "$HOME\.crawl4ai\profiles\facebook-deedy" --topics 1_data-prep\topics\topics.json
   ```

4. Put `OPENROUTER_API_KEY` in the `.env` at the repository root, then label. `--dry-run` shows the plan and the first prompt without calling the API.

   ```powershell
   python 1_data-prep\labeling\label_all_comments.py --source facebook --dry-run
   python 1_data-prep\labeling\label_all_comments.py --source facebook
   ```

   The results are in `data/facebook/labels/`. Open `comments_labeled.csv` to read the comments next to their labels.

A rerun of the labeler skips comments that already have a label. It does not notice a changed `sentiment_target` or `background`. To label again after such a change, rename the old labels file in `labels/` first.

For Bluesky, see [dataset-bluesky.md](../docs/dataset-bluesky.md) and [labeling.md](../docs/labeling.md). For Apify, see the [Apify README](apify/README.md).

## Tests

```powershell
cd 1_data-prep\crawl4ai-comments-query; python -m unittest discover -s tests
cd ..\labeling; python -m unittest discover -s tests
cd ..\bluesky; python -m unittest test_bluesky_crawl
```
