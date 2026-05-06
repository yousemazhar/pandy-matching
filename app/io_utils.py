"""Schema-tolerant loaders for jobs and candidates.

Validation is intentionally manual (no extra deps). Malformed entries trigger
warnings on stderr and are skipped — processing continues so a single bad row
cannot take down a batch run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REQUIRED_JOB_FIELDS = ("id", "title", "description", "requirements")
REQUIRED_CANDIDATE_FIELDS = ("id", "fullName", "skills")


def _warn(msg: str) -> None:
    print(f"[warn] {msg}", file=sys.stderr)


def _read_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(f"Data file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _norm_job(raw: dict) -> dict | None:
    for field in REQUIRED_JOB_FIELDS:
        if field not in raw:
            _warn(f"job missing field {field!r}; skipping entry: {raw.get('id', '?')}")
            return None
    reqs = raw.get("requirements") or {}
    weights_override = reqs.get("weights") or {}
    if not isinstance(weights_override, dict):
        _warn(f"job {raw['id']}: requirements.weights is not an object; ignoring")
        weights_override = {}
    return {
        "id": raw["id"],
        "title": raw.get("title", ""),
        "description": raw.get("description", ""),
        "requirements": {
            "mustHaveSkills": list(reqs.get("mustHaveSkills") or []),
            "niceToHaveSkills": list(reqs.get("niceToHaveSkills") or []),
            "minYears": int(reqs.get("minYears") or 0),
            "location": reqs.get("location") or "",
            "weights": {k: float(v) for k, v in weights_override.items()},
        },
    }


def _norm_candidate(raw: dict) -> dict | None:
    for field in REQUIRED_CANDIDATE_FIELDS:
        if field not in raw:
            _warn(f"candidate missing field {field!r}; skipping entry: {raw.get('id', '?')}")
            return None
    try:
        years = int(raw.get("yearsOfExperience") or 0)
    except (TypeError, ValueError):
        _warn(f"candidate {raw['id']}: yearsOfExperience not numeric; defaulting to 0")
        years = 0
    return {
        "id": raw["id"],
        "fullName": raw.get("fullName", ""),
        "headline": raw.get("headline", "") or "",
        "location": raw.get("location", "") or "",
        "yearsOfExperience": years,
        "skills": list(raw.get("skills") or []),
        "availability": raw.get("availability", "") or "",
        "updatedAt": raw.get("updatedAt", "") or "",
        "status": raw.get("status", "") or "",
        "score": raw.get("score"),
        "summary": raw.get("summary", "") or "",
        "experience": list(raw.get("experience") or []),
        "projects": list(raw.get("projects") or []),
        "notes": list(raw.get("notes") or []),
    }


def load_jobs(path: Path) -> list[dict]:
    raw = _read_json(path)
    if not isinstance(raw, list):
        raise ValueError(f"{path}: expected a JSON array of jobs")
    out = []
    for entry in raw:
        if not isinstance(entry, dict):
            _warn(f"non-object job entry skipped")
            continue
        normed = _norm_job(entry)
        if normed:
            out.append(normed)
    out.sort(key=lambda j: j["id"])
    return out


def load_candidates(path: Path) -> list[dict]:
    raw = _read_json(path)
    if not isinstance(raw, list):
        raise ValueError(f"{path}: expected a JSON array of candidates")
    out = []
    for entry in raw:
        if not isinstance(entry, dict):
            _warn("non-object candidate entry skipped")
            continue
        normed = _norm_candidate(entry)
        if normed:
            out.append(normed)
    out.sort(key=lambda c: c["id"])
    return out


def find_job(jobs: list[dict], job_id: str) -> dict:
    for j in jobs:
        if j["id"] == job_id:
            return j
    valid = ", ".join(j["id"] for j in jobs)
    raise KeyError(f"Unknown job id {job_id!r}. Valid ids: {valid}")


def find_candidate(candidates: list[dict], candidate_id: str) -> dict:
    for c in candidates:
        if c["id"] == candidate_id:
            return c
    valid = ", ".join(c["id"] for c in candidates)
    raise KeyError(f"Unknown candidate id {candidate_id!r}. Valid ids: {valid}")
