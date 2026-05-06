"""CLI: explain the score of one candidate against one job."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import CANDIDATES_PATH, JOBS_PATH
from app.io_utils import find_candidate, find_job, load_candidates, load_jobs
from matching.embeddings import Encoder
from matching.pipeline import explain_one


def _human_readable(payload: dict) -> str:
    lines = []
    lines.append(f"Job:       {payload['jobId']}")
    lines.append(f"Candidate: {payload['candidateId']}")
    lines.append(f"Score:     {payload['score']:.4f}")
    lines.append(f"Approach:  {payload['meta']['approach']}")
    lines.append("")
    lines.append("Components:")
    for k, v in payload["components"].items():
        lines.append(f"  - {k:<24s} {v:.4f}")
    lines.append("")
    lines.append("Reasons:")
    for r in payload["reasons"]:
        sign = "+" if r["weight"] >= 0 else "-"
        lines.append(f"  {sign} [{r['type']}] {r['evidence']} (w={r['weight']:+.3f})")
    if payload["matchedSkills"]:
        lines.append("")
        lines.append(f"Matched skills:        {', '.join(payload['matchedSkills'])}")
    if payload["missingMustHaveSkills"]:
        lines.append(f"Missing must-have:     {', '.join(payload['missingMustHaveSkills'])}")
    if payload["missingNiceToHaveSkills"]:
        lines.append(f"Missing nice-to-have:  {', '.join(payload['missingNiceToHaveSkills'])}")
    lines.append("")
    lines.append("Strengths:")
    for s in payload["insights"]["strengths"]:
        lines.append(f"  - {s['skill']}: {s['evidence']}")
    if payload["insights"]["recommendedNextSteps"]:
        lines.append("")
        lines.append("Recommended next steps:")
        for r in payload["insights"]["recommendedNextSteps"]:
            lines.append(f"  - [{r['priority']}] {r['skill']}: {r['action']}")
    lines.append("")
    lines.append(f"Summary: {payload['summary']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.explain", description="Explain a candidate vs a job.")
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--candidate-id", required=True)
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON output path.")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of human-readable text.")
    parser.add_argument("--no-embeddings", action="store_true")
    parser.add_argument("--jobs", type=Path, default=JOBS_PATH)
    parser.add_argument("--candidates", type=Path, default=CANDIDATES_PATH)
    args = parser.parse_args(argv)

    jobs = load_jobs(args.jobs)
    candidates = load_candidates(args.candidates)
    try:
        job = find_job(jobs, args.job_id)
        candidate = find_candidate(candidates, args.candidate_id)
    except KeyError as e:
        print(f"[error] {e}", file=sys.stderr)
        return 2

    encoder = None if args.no_embeddings else Encoder()
    payload = explain_one(job, candidate, encoder=encoder)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {args.out}", file=sys.stderr)

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(_human_readable(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
