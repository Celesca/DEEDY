"""Build data/personas.jsonl: 800 Nemotron-Personas-USA people, uniform random among adults.

Usage: python scripts/build_personas.py [--skip-shard-check]
Deterministic: pinned dataset revision + fixed seed. An existing render.th is kept if the
same uuid sits at the same idx, so re-running does not throw away localization work.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from huggingface_hub import HfFileSystem, hf_hub_download
from scipy.stats import chi2_contingency

from thai_maps import demo_line

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REPO = "nvidia/Nemotron-Personas-USA"
REVISION = "5b4cd35ab46490c1da1bd2b5a2324d6f871be180"
N_SHARDS = 11
# Shards are downloaded without a token (public dataset) and verified against the hub's sha256.
SHARDS = {
    "data/train-00000-of-00011.parquet": "af5d3e1c0ca2ca9cd12b5bcfc6ca5a850cdc6b7d6c24eb89ce948b23bed9c7e7",
    "data/train-00005-of-00011.parquet": "d9676be60167f8ef94fcbaad35613e8057fb92c15bdf3d99847372c793c9064c",
}
SEED = 20261216
N_CAMPAIGNS, N_SEEDS, PANEL = 5, 20, 8
N = N_CAMPAIGNS * N_SEEDS * PANEL
MIN_AGE = 18  # v1.1 contains ages 0-17 (~22%) although the dataset card says adults only
DEMO_COLUMNS = ["sex", "age", "marital_status", "education_level", "occupation", "state"]
PERSONA_FIELDS = ["persona", "professional_persona", "sports_persona", "arts_persona",
                  "travel_persona", "culinary_persona"]
CAP = r"[^\W\d_a-z][\w'’]*(?:[-‑][^\W\d_][\w'’]*)*"


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def fetch_shards() -> list[Path]:
    paths = []
    for name, sha in SHARDS.items():
        path = Path(hf_hub_download(REPO, name, repo_type="dataset", revision=REVISION,
                                    local_dir=RAW, token=False))
        with path.open("rb") as handle:
            actual = hashlib.file_digest(handle, "sha256").hexdigest()
        if actual != sha:
            raise RuntimeError(f"sha256 mismatch for {path}: {actual}")
        paths.append(path)
    return paths


def load_downloaded(columns=None) -> pd.DataFrame:
    return pd.concat([pd.read_parquet(RAW / name, columns=columns) for name in SHARDS],
                     ignore_index=True)


def all_shard_demographics() -> pd.DataFrame:
    """Demographic columns of all 11 shards, by HTTP range reads (no full download)."""
    cache = RAW / "demographics_all_shards.parquet"
    if not cache.exists():
        fs = HfFileSystem(token=False)
        frames = []
        for i in range(N_SHARDS):
            with fs.open(f"datasets/{REPO}@{REVISION}/data/train-{i:05d}-of-{N_SHARDS:05d}.parquet") as f:
                frames.append(pq.ParquetFile(f).read(columns=DEMO_COLUMNS).to_pandas().assign(shard=i))
            print(f"shard {i}: read demographics", flush=True)
        pd.concat(frames, ignore_index=True).to_parquet(cache)
    return pd.read_parquet(cache)


def shard_check() -> dict:
    """Is each shard distributed like the other ten? Chi-square plus total variation distance."""
    frame = all_shard_demographics()
    frame["age_5y"] = frame.age // 5 * 5
    rows = []
    for shard in range(N_SHARDS):
        inside = frame.shard == shard
        for column in ["age_5y", "sex", "education_level", "marital_status", "state"]:
            table = pd.crosstab(frame[column], inside)
            table = table[table.sum(axis=1) >= 60]  # expected count >= 5 in the smaller column
            shares = table / table.sum()
            rows.append({"shard": shard, "column": column,
                         "p": float(chi2_contingency(table)[1]),
                         "tvd": float((shares[True] - shares[False]).abs().sum() / 2)})
    result = pd.DataFrame(rows)
    used = [int(re.search(r"train-(\d+)", name).group(1)) for name in SHARDS]
    return {
        "rows_total": len(frame), "minor_share_total": float((frame.age < MIN_AGE).mean()),
        "tests": len(result), "min_p": float(result.p.min()),
        "tests_below_0.05": int((result.p < 0.05).sum()),
        "bonferroni_rejections_at_0.05": int((result.p < 0.05 / len(result)).sum()),
        "max_tvd": float(result.tvd.max()),
        "downloaded_shards": result[result.shard.isin(used)].to_dict("records"),
    }


def person_name(row) -> str:
    """Name as written in the narratives (the dataset has no name column)."""
    counts = Counter()
    for field in PERSONA_FIELDS:
        text = " ".join(row[field].split())
        counts.update({re.sub(r"['’]s$", "", m.group(1))
                       for m in re.finditer(rf"(?=\b({CAP} {CAP}))", text)})
    persona = " ".join(row["persona"].split())
    if counts:
        name, hits = counts.most_common(1)[0]
        if hits >= 3 and name.split()[0] in persona:
            return name
    # First name only: the capitalised persona token found in most of the six narratives.
    singles = [re.sub(r"['’]s$", "", t) for t in re.findall(rf"\b{CAP}", persona)]
    best = max(singles, key=lambda t: sum(t in row[field] for field in PERSONA_FIELDS))
    follow = re.search(rf"\b{re.escape(best)} ({CAP})", persona)
    return f"{best} {follow.group(1)}" if follow else best


def us_line(row) -> str:
    words = lambda value: value.replace("_", " ")
    text = (f"{row.age}-year-old {row.sex.lower()}, marital status: {words(row.marital_status)}, "
            f"education: {words(row.education_level)}, occupation: {words(row.occupation)}, "
            f"{row.city}, {row.state}. {row.persona}")
    if "\n" in text or "\r" in text:
        raise ValueError(f"multi-line persona {row.uuid}")
    return text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-shard-check", action="store_true")
    args = parser.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    fetch_shards()
    if not args.skip_shard_check:
        check = shard_check()
        write_atomic(ROOT / "data" / "shard_check.json", json.dumps(check, indent=1))
        print({k: v for k, v in check.items() if k != "downloaded_shards"})

    pool = load_downloaded()
    adults = pool[pool.age >= MIN_AGE].sort_values("uuid", kind="stable").reset_index(drop=True)
    if adults.uuid.duplicated().any():
        raise RuntimeError("duplicate uuid in source")
    sample = adults.iloc[np.random.default_rng(SEED).permutation(len(adults))[:N]]
    print(f"pool {len(pool)} rows, {len(adults)} aged {MIN_AGE}+, sampled {len(sample)}")

    out = ROOT / "data" / "personas.jsonl"
    old = {}
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            old[item["idx"], item["uuid"]] = (item["render"]["demo"], item["render"]["th"])
    rows, names = [], {}
    for idx, (_, row) in enumerate(sample.iterrows()):
        names[row.uuid] = person_name(row)
        demo = demo_line(row.sex, row.age, row.marital_status, row.education_level, row.occupation)
        old_demo, old_th = old.get((idx, row.uuid), (None, None))
        rows.append({
            "idx": idx, "campaign_index": idx // (N_SEEDS * PANEL),
            "seed": idx // PANEL % N_SEEDS + 1, "slot": idx % PANEL, "uuid": row.uuid,
            "sex": row.sex, "age": int(row.age), "marital_status": row.marital_status,
            "education_level": row.education_level, "occupation": row.occupation,
            "city": row.city, "state": row.state, "persona_raw": row.persona,
            "render": {"us": us_line(row), "demo": demo,
                       "th": old_th if old_demo == demo else None},
        })
    write_atomic(out, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    # Sidecar so the localizer can remove names before the LLM sees them.
    write_atomic(ROOT / "data" / "persona_names.json", json.dumps(names, ensure_ascii=False, indent=0))
    print(f"wrote {out} ({len(rows)} rows, {sum(r['render']['th'] is not None for r in rows)} with th)")


if __name__ == "__main__":
    main()
