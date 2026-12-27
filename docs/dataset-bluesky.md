# Dataset: English Bluesky topics

The current dataset holds public English discussion of 20 widely discussed news events and brand campaigns from 2024 to 2026, collected from Bluesky on 2026-12-13 and 2026-12-14.

## Why Bluesky

The plan was English-language data from X (Twitter), following Oliveira, de Arruda and Moreno (2024, arXiv 2410.17151), who calibrated cascade models on Twitter data. The team moved to Bluesky for three reasons:

- X's terms forbid scraping, and its API is expensive.
- Reddit's terms also forbid scraping, and its research API requires an approval that could not be obtained before the deadline.
- Bluesky's data is public by design and readable through the official AT Protocol API. Its developer guidelines restrict only spam and automated interactions.

Bluesky also returns who reposted a post, which neither X nor Reddit exposes.

## Topics

Topics were chosen as globally discussed events with enough English posts, mixing news and brand campaigns, and old and recent events. The window of each topic starts at the event and lasts two to ten weeks. The sentiment target is what labels measure attitude toward. Brand topics measure attitude toward the campaign or decision, not the brand as a whole; see [labeling.md](labeling.md).

| Topic | Group | Window | Sentiment target | Posts | Replies % | Authors | Reposts |
|---|---|---|---|---|---|---|---|
| jensen-huang-affair | news | 2026-10-01 → 2026-12-12 | Jensen Huang | 5,857 | 51 | 4,325 | 11,506 |
| imane-khelif | news | 2024-08-01 → 2024-08-15 | Imane Khelif | 4,690 | 49 | 3,000 | 9,297 |
| zelensky-oval-office | news | 2025-02-28 → 2025-03-15 | Volodymyr Zelensky | 4,158 | 62 | 3,470 | 6,656 |
| ae-sydney-sweeney | brand | 2025-07-23 → 2025-08-25 | American Eagle's 'Sydney Sweeney Has Great Jeans' ad campaign | 4,010 | 57 | 3,219 | 5,316 |
| mcdonalds-ai-xmas-ad | brand | 2025-12-05 → 2025-12-13 | McDonald's AI-generated Christmas ad | 3,905 | 51 | 3,004 | 8,537 |
| louvre-heist | news | 2025-10-19 → 2025-11-10 | The Louvre (the museum and its security) | 3,713 | 41 | 2,956 | 4,333 |
| swift-kelce-engagement | news | 2025-08-26 → 2025-09-15 | Taylor Swift and Travis Kelce | 3,248 | 47 | 2,401 | 1,810 |
| trump-musk-feud | news | 2025-06-05 → 2025-06-25 | Elon Musk | 3,100 | 57 | 2,025 | 3,012 |
| olympics-opening-ceremony | news | 2024-07-26 → 2024-08-10 | Paris 2024 opening ceremony | 3,019 | 44 | 2,058 | 2,230 |
| signalgate | news | 2025-03-24 → 2025-04-10 | Pete Hegseth | 2,769 | 53 | 2,181 | 4,445 |
| astronomer-kiss-cam | news | 2025-07-16 → 2025-08-10 | Andy Byron (Astronomer CEO) | 2,745 | 42 | 2,163 | 1,752 |
| kimmel-suspension | news | 2025-09-17 → 2025-10-05 | Jimmy Kimmel | 2,683 | 45 | 2,110 | 3,956 |
| cracker-barrel-logo | brand | 2025-08-18 → 2025-09-15 | Cracker Barrel's logo and restaurant rebrand | 2,585 | 60 | 2,104 | 4,034 |
| jaguar-copy-nothing | brand | 2024-11-18 → 2024-12-20 | Jaguar's 'Copy Nothing' rebrand and ad | 2,578 | 58 | 1,845 | 417 |
| pope-leo-election | news | 2025-05-08 → 2025-05-31 | Pope Leo XIV | 2,393 | 50 | 1,957 | 2,353 |
| duolingo-owl-death | brand | 2025-02-10 → 2025-03-10 | Duolingo's 'Duo the owl died' marketing stunt | 2,350 | 48 | 1,876 | 1,110 |
| target-dei-rollback | brand | 2025-01-24 → 2025-02-28 | Target's decision to roll back its DEI programs | 2,330 | 46 | 1,881 | 2,887 |
| crowdstrike-outage | news | 2024-07-19 → 2024-08-05 | CrowdStrike | 2,277 | 41 | 1,485 | 1,445 |
| deepseek-r1 | news | 2025-01-20 → 2025-02-10 | DeepSeek | 2,074 | 39 | 1,431 | 604 |
| coca-cola-ai-ad-2024 | brand | 2024-11-10 → 2024-12-20 | Coca-Cola's AI-generated 2024 holiday ad | 1,745 | 49 | 1,392 | 1,524 |
| **Total** | | | | **62,229** | 50 | 78,705 distinct accounts | **77,224** |

Of the posts, 27,576 came from search, 24,539 from reply trees and 10,114 from quotes. 97% are tagged English. Thread and quote posts are not language-filtered, so a few are in other languages. 1,829 posts (2.9%) have no text: they hold only an image, a video or a link.

The search queries for each topic are in [`1_data-prep/topics/bluesky.json`](../1_data-prep/topics/bluesky.json).

## How it was collected

`bluesky_crawl.py` runs five resumable stages per topic through the official API, logged in with an app password:

1. **Search:** posts matching the topic's queries, tagged English, inside the window, newest first. The budget is 1,500 search posts per topic, split evenly across its queries.
2. **Reply trees:** the full tree under the 300 roots with the highest engagement (replies + quotes + reposts) among the search results.
3. **Quotes:** quote posts of the 100 most-quoted posts, up to 500 each.
4. **Reposts:** accounts that reposted the 100 most-reposted posts, up to 1,000 each.
5. **Profiles:** bio, follower, follow and post counts, account creation date and avatar presence for every author and reposter.

To repeat or extend the crawl, put `BSKY_HANDLE` and `BSKY_APP_PASSWORD` in `.env`, then run from `1_data-prep/bluesky/`:

```sh
pip install requests tqdm
python bluesky_crawl.py check-auth
python bluesky_crawl.py crawl                 # all topics; resumes where it stopped
python bluesky_crawl.py crawl --topic <slug>  # one topic
python bluesky_crawl.py summary               # per-topic counts
```

To add a topic, add an entry to `1_data-prep/topics/bluesky.json`. The crawler skips work it has already done.

## Files

Each topic has its own folder, `1_data-prep/data/bluesky/<slug>/`:

**`posts.jsonl`**, one row per post:

| Field | Meaning |
|---|---|
| `post_id` | Pseudonymous post id |
| `topic` | Topic slug |
| `source` | `search`, `thread` or `quote`: the stage that found the post |
| `author_id` | Pseudonymous author id, consistent across topics |
| `text` | Post text as written |
| `created_at`, `indexed_at` | Time the author's client stamped, and time Bluesky indexed the post |
| `langs` | Language tags set by the author's client |
| `parent_id`, `root_id` | The post this one replies to, and the top of its thread. Both are null for a top-level post |
| `quote_of` | The post this one quotes, or null |
| `media` | `images`, `video`, `link` or null |
| `hashtags`, `links`, `mentions` | From the post's facets. Mentions are pseudonymous ids |
| `reply_count`, `repost_count`, `like_count`, `quote_count` | Counts at crawl time |
| `labels` | Moderation labels, such as content warnings |

**`reposts.jsonl`**, one row per repost: `post_id`, `reposter_id`.

**`profiles.jsonl`**, one row per account seen in the topic: `author_id`, `bio`, `followers_count`, `follows_count`, `posts_count`, `account_created_at`, `has_avatar`, `labels`.

**`state.json`** records the crawler's progress. Edit it only to force a stage to run again.

### Building cascades

- **Reply trees:** link `post_id` → `parent_id` within a topic. Trees are complete only under the 300 crawled roots per topic; a search hit whose root was not crawled appears without its tree.
- **Quote cascades:** link `quote_of` → `post_id`.
- **Repost sizes:** for any post use `repost_count`. Reposter lists exist only for the top 100 posts per topic. Reposts carry no timestamp and no information about whose repost someone saw, so they give cascade sizes, not cascade trees.

## Privacy and handling

- **Pseudonymous ids.** Every account DID and post URI is replaced by a keyed hash (HMAC-SHA256, truncated to 20 hex characters). The same account gets the same id in every topic.
- **Private mapping.** The key and the mapping back to real URIs and DIDs are in `data/private/`. They are needed to recrawl and to honor deletion requests, which Bluesky's developer guidelines require. **Never share `data/private/`.**
- **Remaining identifying data.** Texts and bios are kept as written, and some bios contain real names or email addresses. The data is therefore not anonymous.
- **Storage and sharing.** The whole `data/` folder is gitignored because this repository is public. Share the data with the team privately, without `data/private/`. Do not publish the raw posts or bios; a released dataset should drop bios and texts or replace them with derived features.

## Limitations

- **Platform bias.** Bluesky's users lean left politically and are fewer than X's. On political topics (Zelensky, Signalgate, Kimmel, Trump–Musk), expect sentiment to be one-sided. This widens the spread between topics, but it does not represent the general public.
- **Time range.** Bluesky opened to the public in February 2024, so no topic can be older.
- **Shallow reply trees.** About half of the posts are replies, but most threads are shallow, as on the archived Thai data. Quote and repost cascades are larger.
- **Keyword noise.** Search matches keywords, so some posts are about something else: the animal, not the car brand Jaguar, or another "target". Thread and quote posts can drift off topic. The labeler's `irrelevant` label is meant to catch these.
- **Counts are a snapshot.** Engagement counts are as of the crawl date, while events range from 2024 to 2026, so older topics have had more time to accumulate engagement.
- **Survivorship.** Posts and accounts deleted before the crawl are missing. Some reposters' profiles could not be fetched because the accounts were deleted or suspended.
