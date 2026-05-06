"""Glue between IO, embeddings, scoring, and insights.

Provides:
  - rank_for_job(): top-K results with reasons and insights
  - explain_one(): full breakdown for a single candidate vs a single job
"""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.config import DEFAULT_TOP_K, RECENCY_HALF_LIFE_DAYS, SKILL_FAMILIES
from matching.embeddings import Encoder, cosine_to_unit
from matching.insights import build_insights, build_summary
from matching.scoring import breakdown_to_result, rank, score_candidate
from matching.skill_inference import infer_skills


def _candidate_text(c: dict) -> str:
    parts: list[str] = [c.get("headline", ""), c.get("summary", "")]
    parts.append(" ".join(c.get("skills", []) or []))
    for exp in c.get("experience", []) or []:
        parts.extend(exp.get("highlights", []) or [])
    for prj in c.get("projects", []) or []:
        parts.append(prj.get("description", "") or "")
        parts.extend([str(t) for t in (prj.get("tech") or [])])
    return " | ".join([p for p in parts if p])


def _job_text(j: dict) -> str:
    parts = [
        j.get("title", ""),
        j.get("description", ""),
        " ".join(j["requirements"].get("mustHaveSkills", []) or []),
        " ".join(j["requirements"].get("niceToHaveSkills", []) or []),
    ]
    return " | ".join([p for p in parts if p])


def _semantic_scores(job: dict, candidates: list[dict], encoder: Encoder | None) -> dict[str, float] | None:
    if encoder is None or not encoder.available():
        return None
    job_vec = encoder.encode([_job_text(job)])
    cand_vecs = encoder.encode([_candidate_text(c) for c in candidates])
    if job_vec is None or cand_vecs is None:
        return None
    sims = cand_vecs @ job_vec[0]
    return {c["id"]: cosine_to_unit(float(sims[i])) for i, c in enumerate(candidates)}


def _job_target_skills(job: dict) -> set[str]:
    """All skills the scorer cares about for this job, including family members."""
    must = set(job["requirements"].get("mustHaveSkills") or [])
    nice = set(job["requirements"].get("niceToHaveSkills") or [])
    targets = must | nice
    for must_skill in list(must):
        if must_skill in SKILL_FAMILIES:
            targets |= SKILL_FAMILIES[must_skill]
    return targets


def _inferred_skills_map(job: dict, candidates: list[dict]) -> dict[str, dict[str, str]]:
    targets = _job_target_skills(job)
    return {c["id"]: infer_skills(c, targets) for c in candidates}


def _parse_date(s: str) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _recency_scores(candidates: list[dict]) -> dict[str, float]:
    """Anchor recency to the most-recent updatedAt in the dataset.

    Each candidate gets r = 0.5 ** (days_back / half_life). Anchoring on the
    dataset rather than 'today' keeps outputs deterministic regardless of
    when the script runs.
    """
    dates = [_parse_date(c.get("updatedAt", "")) for c in candidates]
    valid = [d for d in dates if d is not None]
    if not valid:
        return {c["id"]: 1.0 for c in candidates}
    anchor = max(valid)
    out: dict[str, float] = {}
    for c in candidates:
        d = _parse_date(c.get("updatedAt", ""))
        if d is None:
            out[c["id"]] = 0.5  # unknown freshness -> middle of the road
            continue
        days_back = max((anchor - d).days, 0)
        out[c["id"]] = 0.5 ** (days_back / RECENCY_HALF_LIFE_DAYS)
    return out


def _approach_label(used_semantic: bool) -> str:
    return "hybrid-v2" if used_semantic else "baseline-v2"


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rank_for_job(
    job: dict,
    candidates: list[dict],
    top_k: int = DEFAULT_TOP_K,
    encoder: Encoder | None = None,
) -> dict:
    sem = _semantic_scores(job, candidates, encoder)
    inferred_map = _inferred_skills_map(job, candidates)
    recency_map = _recency_scores(candidates)

    breakdowns = rank(
        job,
        candidates,
        top_k=top_k,
        semantic_scores=sem,
        inferred_skills_map=inferred_map,
        recency_scores=recency_map,
    )

    cand_by_id = {c["id"]: c for c in candidates}
    results = []
    for b in breakdowns:
        cand = cand_by_id[b.candidate_id]
        result = breakdown_to_result(b)
        result["insights"] = build_insights(job, cand, b)
        result["summary"] = build_summary(job, cand, b)
        results.append(result)

    used_semantic = sem is not None
    return {
        "jobId": job["id"],
        "topK": top_k,
        "results": results,
        "meta": {
            "approach": _approach_label(used_semantic),
            "weightsConfig": "see app/config.py (per-job overrides via requirements.weights)",
            "generatedAt": _now_iso(),
        },
    }


def explain_one(
    job: dict,
    candidate: dict,
    encoder: Encoder | None = None,
) -> dict:
    sem_map = _semantic_scores(job, [candidate], encoder)
    sem = sem_map[candidate["id"]] if sem_map else None
    inferred = infer_skills(candidate, _job_target_skills(job))
    b = score_candidate(job, candidate, sem, inferred_skills=inferred, recency_score=1.0)
    out = breakdown_to_result(b)
    out["insights"] = build_insights(job, candidate, b)
    out["summary"] = build_summary(job, candidate, b)
    out["jobId"] = job["id"]
    out["candidateId"] = candidate["id"]
    out["meta"] = {
        "approach": _approach_label(sem is not None),
        "generatedAt": _now_iso(),
    }
    return out
