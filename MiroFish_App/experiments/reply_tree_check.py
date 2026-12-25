"""Compare observed reply trees with the simulated cascades of Experiment 4.

Observed input is the JSONL written by archive/1_data-prep/crawl4ai-comments-query
(facebook_comments.py or tiktok_comments.py): one row per comment with
comment_id, parent_comment_id, and post_url. Each top-level comment is a root,
matching the simulator, where each seeded agent roots a cascade. Metrics use
the same definitions as run_paper_pilot.cascade_metrics:

- largest_cascade_share: size of the largest root thread / comments in the post
- cascade_depth: deepest reply chain (top-level comment = 0)
- cascade_breadth: most direct replies received by one comment
- reply_share: comments that are replies

Simulated values are averaged over feeds, networks, and seeds per campaign and
population size. Breadth grows with population, so compare it at matched size.

Usage (from MiroFish_App/):
  python -m experiments.reply_tree_check --observed "MK Buffet=path/to/mk.jsonl" \
      --observed "Top Charoen=path/to/tc.jsonl"
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

RESULTS = Path(__file__).parents[1] / "result"
METRICS = ("largest_cascade_share", "cascade_depth", "cascade_breadth", "reply_share")


def tree_metrics(rows: list[dict]) -> dict[str, float]:
    ids = {str(r["comment_id"]) for r in rows if r.get("comment_id")}
    # A parent outside the crawled set (e.g. a reply whose parent was not
    # loaded) is treated as a root rather than invented.
    parent = {
        str(r["comment_id"]): str(r["parent_comment_id"]) if str(r.get("parent_comment_id")) in ids else None
        for r in rows if r.get("comment_id")
    }
    depth: dict[str, int] = {}
    root: dict[str, str] = {}

    def resolve(node: str) -> tuple[int, str]:
        trail, current, seen = [], node, set()
        while parent.get(current) and current not in seen and current not in depth:
            seen.add(current)
            trail.append(current)
            current = parent[current]
        base_depth, base_root = depth.get(current, 0), root.get(current, current)
        for offset, item in enumerate(reversed(trail), start=1):
            depth[item], root[item] = base_depth + offset, base_root
        depth.setdefault(current, base_depth)
        root.setdefault(current, base_root)
        return depth[node], root[node]

    for node in parent:
        resolve(node)
    n = len(parent)
    sizes = Counter(root[node] for node in parent)
    children = Counter(p for p in parent.values() if p)
    return {
        "comments": n,
        "largest_cascade_share": max(sizes.values(), default=0) / max(1, n),
        "cascade_depth": max(depth.values(), default=0),
        "cascade_breadth": max(children.values(), default=0),
        "reply_share": sum(1 for p in parent.values() if p) / max(1, n),
    }


def observed_by_campaign(specs: list[str]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for spec in specs:
        campaign, _, path = spec.partition("=")
        # Reruns append, sometimes under a different URL form for the same post;
        # keep the first row per comment id so no post or comment counts twice.
        posts: dict[str, list[dict]] = defaultdict(list)
        seen: set[str] = set()
        for line in Path(path).open(encoding="utf-8"):
            if line.strip():
                row = json.loads(line)
                if row.get("comment_id") in seen:
                    continue
                seen.add(row.get("comment_id"))
                posts[str(row.get("post_url") or "")].append(row)
        for post_url, rows in posts.items():
            out[campaign.strip()].append({"post_url": post_url, **tree_metrics(rows)})
    return out


def simulated_by_campaign(path: Path) -> dict[tuple[str, int], dict[str, float]]:
    groups: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for line in path.open(encoding="utf-8"):
        row = json.loads(line)
        groups[(row["campaign"], row["population"])].append(row)
    return {
        key: {m: statistics.fmean(r[m] for r in rows) for m in METRICS[:3]}
        for key, rows in groups.items()
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--observed", action="append", required=True, metavar="CAMPAIGN=PATH")
    parser.add_argument("--simulated", type=Path, default=RESULTS / "exp4_runs.jsonl")
    parser.add_argument("--out", type=Path, default=RESULTS / "reply_tree_check.csv")
    args = parser.parse_args()

    observed = observed_by_campaign(args.observed)
    simulated = simulated_by_campaign(args.simulated)
    rows = []
    for campaign, posts in sorted(observed.items()):
        total = sum(p["comments"] for p in posts)
        obs = {m: statistics.fmean(p[m] for p in posts) for m in METRICS}
        populations = sorted(pop for (c, pop) in simulated if c == campaign)
        nearest = min(populations, key=lambda pop: abs(pop - total / len(posts)), default=None)
        sim = simulated.get((campaign, nearest), {})
        rows.append({
            "campaign": campaign, "posts": len(posts), "comments": total,
            **{f"observed_{m}": round(obs[m], 4) for m in METRICS},
            "sim_population": nearest,
            **{f"sim_{m}": round(sim[m], 4) if m in sim else None for m in METRICS[:3]},
        })
        print(f"{campaign}: posts={len(posts)} comments={total} "
              + " ".join(f"{m}={obs[m]:.3f}" for m in METRICS)
              + (f" | sim(N={nearest}) " + " ".join(f"{m}={sim[m]:.3f}" for m in METRICS[:3]) if sim else " | no sim match"))

    with args.out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
