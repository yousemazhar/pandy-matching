"""CLI: rank candidates for a single job and write JSON output."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import CANDIDATES_PATH, DEFAULT_TOP_K, JOBS_PATH, OUTPUTS_DIR
from app.io_utils import find_job, load_candidates, load_jobs
from matching.embeddings import Encoder
from matching.pipeline import rank_for_job


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.rank", description="Rank candidates for a job.")
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--out", type=Path, default=None, help="Output JSON file path.")
    parser.add_argument("--no-embeddings", action="store_true", help="Force baseline-only scoring.")
    parser.add_argument("--jobs", type=Path, default=JOBS_PATH)
    parser.add_argument("--candidates", type=Path, default=CANDIDATES_PATH)
    args = parser.parse_args(argv)

    jobs = load_jobs(args.jobs)
    candidates = load_candidates(args.candidates)
    try:
        job = find_job(jobs, args.job_id)
    except KeyError as e:
        print(f"[error] {e}", file=sys.stderr)
        return 2

    encoder = None if args.no_embeddings else Encoder()
    payload = rank_for_job(job, candidates, top_k=args.top_k, encoder=encoder)

    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
