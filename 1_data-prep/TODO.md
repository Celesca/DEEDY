# TODO

## Why

Reviewer 2 noted that we have no real interaction network to validate how comments spread in the simulator. The existing crawl stores comments but not **which comment replies to which** (`parent_comment_id` is empty everywhere). We will recrawl the same posts with reply structure, then compare it with the simulated cascades from Experiment 4.

| Task      | Owner     | Posts                            |
| --------- | --------- | -------------------------------- |
| Facebook  | Team      | 21                               |
| TikTok    | Paweekorn | 11                               |
| Instagram | Skipped   | Only 4 IG comments; not worth it |

Deadline: ~24 Oct 2026. Run every command below from `1_data-prep/crawl4ai-comments-query`.

---

## Facebook (team)

### 1. Install (once)

```bash
cd 1_data-prep/crawl4ai-comments-query
pip install -r requirements.txt
```

### 2. Create a logged-in browser profile

```bash
crwl profiles
```

Choose **Create new profile**, name it `facebook-deedy`, and log in to Facebook in the Chromium window that opens. Then go back to the terminal and press `q` to save.

- Never put a password in code or on the command line. Log in only through the browser window.
- The profile folder (usually `~/.crawl4ai/profiles/facebook-deedy`) holds your account session. **Do not commit, zip, or share it.**

### 3. Check the login

```bash
python facebook_comments.py check-auth --profile ~/.crawl4ai/profiles/facebook-deedy --show-browser
```

Exit code `0` means the profile works. Exit code `2` means Facebook redirected to login or a checkpoint; redo step 2.

### 4. Crawl

Preview the commands without crawling:

```bash
python run_reply_crawl.py facebook --profile ~/.crawl4ai/profiles/facebook-deedy --dry-run
```

Crawl all 21 posts:

```bash
python run_reply_crawl.py facebook --profile ~/.crawl4ai/profiles/facebook-deedy
```

Or crawl one campaign at a time, to split the work into rounds or rerun a campaign that failed:

```bash
python run_reply_crawl.py facebook --profile ~/.crawl4ai/profiles/facebook-deedy --campaign mk-buffet
```

| `--campaign`           | Posts |
| ------------------------ | ----- |
| `kfc-bucket-ware`      | 6     |
| `mk-buffet`            | 7     |
| `top-charoen`          | 2     |
| `thai-chuai-thai-plus` | 6     |

All post URLs are in `posts/facebook_posts_by_campaign.tsv`.

Notes:

- If a post fails, rerun the same command. Results are appended to the existing file.
- Avoid clicking in the browser window while it is crawling.
- If Facebook shows a checkpoint, stop and log in again (step 2). Do not try to get around Facebook's checks.

### 5. Check the output before sending

Results go to `output/replies/facebook_<campaign>.jsonl`, one file per campaign. Every line should have `comment_id`, `parent_comment_id`, and `reply_depth`.

```bash
python -c "import json,glob; [print(f, sum(1 for _ in open(f,encoding='utf-8')), 'rows,', sum(1 for l in open(f,encoding='utf-8') if json.loads(l).get('parent_comment_id')), 'replies') for f in glob.glob('output/replies/facebook_*.jsonl')]"
```

If a file has **no replies at all (0 replies)**, report it. Either Facebook did not show the replies or the scraper's selectors broke.

### 6. Send the results

Send all `output/replies/facebook_*.jsonl` files to Paweekorn through a private team channel.

- **Do not commit** these files to the public repo. They contain comment text. Author names are not recorded.
- Do not use `--include-author`.

---

## TikTok (Paweekorn)

```bash
python -m playwright install chromium        # once
python tiktok_comments.py --login            # log in in the browser window, then press Enter in the terminal
python run_reply_crawl.py tiktok
```

- If a captcha appears, solve it in the browser window and press Enter in the terminal. The script never bypasses captchas.
- Results go to `output/replies/tiktok_<campaign>.jsonl`.
- `.tiktok-profile/` holds the account session. It is already in `.gitignore`.

---

## After all results are in (Paweekorn)

- [ ] Compare against the simulation. Run from `MiroFish_App/`, with one `--observed` per file:
  ```bash
  python -m experiments.reply_tree_check \
    --observed "MK Buffet=../1_data-prep/crawl4ai-comments-query/output/replies/facebook_mk-buffet.jsonl" \
    --observed "Parameter Gelato=../1_data-prep/crawl4ai-comments-query/output/replies/tiktok_parameter-gelato.jsonl"
  ```
- [ ] Focus on `reply_share` (fraction of comments that are replies) and `largest_cascade_share`. Depth is not directly comparable, because Facebook and TikTok cap how deep replies can nest.
- [ ] Add the result to the paper in 1–2 sentences (it is already at the 6-page limit). Put details in the supplementary and the R2 rebuttal.
- [ ] Add an ethics note: public posts only, no author identities stored, and an acknowledgment that scraping conflicts with the platforms' terms of service.

## Other open items

- [ ] Check with the venue whether it accepts supplementary material and whether references count toward the 6-page limit.
- [ ] Put the actual prompt text into the supplementary (R1 item 3d).
- [ ] (If there is room) Add seed reliability (ICC 0.65–0.92 in Exp. 4–5) from `MiroFish_App/result/seed_reliability.csv`.
- [ ] Native-Thai human evaluation (R1 item 3e, if feasible).
