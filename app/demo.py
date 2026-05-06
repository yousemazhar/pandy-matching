"""CLI: run rank for every job and write outputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import CANDIDATES_PATH, DEFAULT_TOP_K, JOBS_PATH, OUTPUTS_DIR
from app.io_utils import load_candidates, load_jobs
from matching.embeddings import Encoder
from matching.pipeline import rank_for_job


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.demo", description="Rank candidates for all jobs.")
    parser.add_argument("--out-dir", type=Path, default=OUTPUTS_DIR)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--no-embeddings", action="store_true")
    parser.add_argument("--jobs", type=Path, default=JOBS_PATH)
    parser.add_argument("--candidates", type=Path, default=CANDIDATES_PATH)
    args = parser.parse_args(argv)

    jobs = load_jobs(args.jobs)
    candidates = load_candidates(args.candidates)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    encoder = None if args.no_embeddings else Encoder()

    for job in jobs:
        payload = rank_for_job(job, candidates, top_k=args.top_k, encoder=encoder)
        out_path = args.out_dir / f"{job['id']}.json"
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        approach = payload["meta"]["approach"]
        print(f"[{approach}] {job['id']} -> {out_path} ({len(payload['results'])} candidates)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
