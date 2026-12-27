## 📌 Pipeline Overview

```mermaid
flowchart TD
    A["Topic & Reference URLs<br>../topics/topics.json"] --> B["1. Apify Social Comment Scraping<br>apify_crawler.py"]
    B -->|Facebook, Instagram, TikTok Actors| C["Raw Crawled Comments<br>../data/apify/&lt;topics&gt;.jsonl"]
    C --> D["2. Dataset Verification & Quota Audit<br>verify_crawled_comments.py"]
    D -->|Audit Quotas & Shortfalls against Target| E["Verification Report<br>Terminal Console Output"]
    C --> F["3. Sentiment labeling<br>../labeling/"]
```

---

## 🛠️ Key Pipeline Stages

### 1. Apify Social Comment Crawler (`apify_crawler.py`)
Scrapes user comments across social media platforms for targeted marketing campaign topics defined in a topics file (`--topics`).
- **Platform Auto-Detection**: Inspects URL patterns to automatically route target links to the appropriate scraper:
  - **Facebook**: `apify/facebook-comments-scraper`
  - **Instagram**: `apify/instagram-comment-scraper`
  - **TikTok**: `clockworks/tiktok-comments-scraper`
- **Data Normalization & Pydantic Validation**: Sanitizes raw actor payloads (handles nested user metadata, dict/primitive conversion, missing fields) into strict `ExtractedComment` and `SocialPostCommentsResult` schemas.
- **Topic Comment Cap & Resumable Execution**: Caps comment extraction per topic (default 1,000 comments/topic), deduplicates URLs, and skips already processed topics/posts in the output file. Flushes outputs line-by-line as each topic completes.

### 2. Dataset Verification & Quota Audit (`verify_crawled_comments.py`)
Audits scraped comment payloads against campaign expectations defined in the topics file (`--topics`) without extra file writing overhead.
- **Target Quota Verification**: Audits each campaign topic against the 1,000 comment target, displaying detailed status badges (`[OK] MET` vs `[!] NOT MET`).
- **Shortfall & Coverage Analytics**: Tracks extracted comment counts, shortfalls, and unique scraped reference URLs per topic.
- **Terminal Console Reporting**: Displays a clean verification report to identify incomplete topics before running LLM analysis.

---

## 📁 Repository Structure

```
1_data-prep/
├── topics/topics.json                       # Input: campaign topics & social reference URLs
├── data/apify/<topics file name>.jsonl      # Output of new crawls (gitignored)
└── apify/
    ├── apify_crawler.py                     # Apify comment scraper wrapper & pipeline
    ├── verify_crawled_comments.py           # Dataset quota verification & audit tool
    └── data/                                # Archived Thai data, read by the simulator and calibration
        ├── social_comments_crawled.jsonl    # Raw scraped social comments from Apify
        ├── comment_sentiment_labels.jsonl   # One label per comment
        ├── campaign_sentiment_summary_full.csv  # Sentiment shares per campaign (the reference)
        ├── campaign_sentiment_analysis.jsonl    # Full LLM ensemble marketing analysis
        └── campaign_sentiment_summary.csv       # First version's shares (80 comments per campaign)
```

---

## 🚀 Getting Started

### Prerequisites

Install Python 3.10+ and required dependencies:
```bash
pip install apify-client pydantic pandas tqdm python-dotenv
```

Set your API keys in the single `.env` at the repository root (see `.env.example`):
```env
APIFY_API_TOKEN="your-apify-api-token-here"
OPENROUTER_API_KEY="your-openrouter-api-key-here"
```

---

## 💻 Running the Pipeline

### Step 1: Scrape Social Comments via Apify
```bash
python apify_crawler.py --topics ../topics/topics.json
```
This costs Apify credit. `--topics` is required so that a bare run cannot pay to crawl the archived topics again. Results go to `1_data-prep/data/apify/topics.jsonl`.

### Step 2: Verify Scraped Dataset Quotas
```bash
python verify_crawled_comments.py --input ../data/apify/topics.jsonl --topics ../topics/topics.json
```

### Step 3: Label the comments

See the [labeling README](../labeling/README.md).

---

## 📊 Output Data Formats

### 1. Crawled Comments (`data/social_comments_crawled.jsonl`)

```json
{
  "topic": "Parameter Gelato",
  "platform": "TikTok",
  "post_url": "https://www.tiktok.com/@krissrepoomseth/video/7647915423660264722",
  "total_comments": 45,
  "comments": [
    {
      "comment_id": "7647920112345678901",
      "platform": "TikTok",
      "post_url": "https://www.tiktok.com/@krissrepoomseth/video/7647915423660264722",
      "author": "IceCreamLover",
      "text": "รสชาตินี้อร่อยมากครับ อยากให้ทำไซส์ใหญ่ขึ้น",
      "likes_count": 12,
      "parent_comment_id": null,
      "timestamp": "2026-08-01T10:15:30Z"
    }
  ]
}
```

### 2. Campaign Analysis (`data/campaign_sentiment_analysis.jsonl`)

```json
{
  "topic": "Parameter Gelato",
  "total_comments_analyzed": 45,
  "sentiment_direction_analysis": "ผู้บริโภคส่วนใหญ่ให้ผลตอบรับเชิงบวกต่อรสชาติไอศกรีม...",
  "sentiment_counts": {
    "positive": 30,
    "neutral": 10,
    "negative": 5,
    "positive_ratio": 0.6667,
    "neutral_ratio": 0.2222,
    "negative_ratio": 0.1111
  },
  "suggestions": {
    "campaign_next_steps": "ขยายแคมเปญโปรโมตกลุ่มสินค้าใหม่ และร่วมมือกับอินฟลูเอนเซอร์สายอาหาร...",
    "business_changes_needed": "เพิ่มกำลังการผลิต และปรับปรุงระบบการจัดส่งไอศกรีมให้คงความเย็นดียิ่งขึ้น"
  }
}
```

### 3. Campaign Executive Summary (`data/campaign_sentiment_summary.csv`)
Tabular report containing columns: `Topic`, `Total_Comments`, `Positive_Comments`, `Neutral_Comments`, `Negative_Comments`, `Positive_Ratio`, `Neutral_Ratio`, `Negative_Ratio`, `Sentiment_Direction_Analysis`, `Campaign_Next_Steps`, and `Business_Changes_Needed`.
