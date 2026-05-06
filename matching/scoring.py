"""Hybrid scoring engine.

Per (job, candidate) pair, produces a `ScoreBreakdown` with:
  - the final score in [0, 1]
  - matched / partial / inferred / missing skill lists (normalized canonical forms)
  - a list of `Reason` objects with concrete evidence and weights
  - the raw component scores (for the README/report and for explainability)

Skill credit policy:
  - listed in `candidate.skills[]`         -> 1.00
  - family member of an abstract must-have -> 0.80 (e.g. "D3" credits "Data Visualization")
  - evidenced in candidate text only       -> 0.50 (inferred from highlights/projects)
  - otherwise                              -> 0.00 (treated as missing)

Recency, status, and availability are applied as final multipliers on top of
the weighted-component sum, so a "Hired" candidate is filtered out (×0)
without polluting the component scores.

Per-job weight overrides: jobs.json may set `requirements.weights = {...}` to
override any subset of the global weights; the scorer renormalizes to sum 1.0.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from app.config import (
    AVAILABILITY_MULTIPLIERS,
    EXP_OVER_BONUS_CAP,
    EXP_OVER_BONUS_PER_YEAR,
    FAMILY_SKILL_CREDIT,
    INFERRED_SKILL_CREDIT,
    MUST_HAVE_PENALTY_EXP,
    SKILL_FAMILIES,
    STATUS_MULTIPLIERS,
    WEIGHTS,
)
from matching.skill_normalization import normalize, normalize_set


@dataclass
class Reason:
    type: str
    evidence: str
    weight: float

    def to_dict(self) -> dict:
        return {"type": self.type, "evidence": self.evidence, "weight": round(self.weight, 4)}


@dataclass
class ScoreBreakdown:
    candidate_id: str
    score: float
    matched_skills: list[str]
    partial_matches: list[dict]   # [{skill, kind, evidence, credit}]
    missing_must_have: list[str]
    missing_nice_to_have: list[str]
    reasons: list[Reason]
    components: dict[str, float]
    semantic_used: bool
    # Tie-break helpers (not serialised in main output)
    _matched_must_count: int = 0
    _years: int = 0
    _updated_at: str = ""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize_families() -> dict[str, set[str]]:
    return {normalize(k): normalize_set(v) for k, v in SKILL_FAMILIES.items()}


_FAMILIES_NORMALIZED = _normalize_families()


def _effective_weights(job: dict, has_semantic: bool) -> dict[str, float]:
    """Resolve final per-job weights:
      1. start from globals
      2. apply requirements.weights overrides (if any)
      3. drop semantic if no encoder available
      4. renormalize so the dict sums to 1.0
    """
    base = dict(WEIGHTS)
    overrides = (job.get("requirements", {}) or {}).get("weights") or {}
    for k, v in overrides.items():
        if k in base:
            base[k] = float(v)
    if not has_semantic:
        base["semantic"] = 0.0
    total = sum(base.values()) or 1.0
    return {k: v / total for k, v in base.items()}


def _experience_fit(years: int, min_years: int) -> tuple[float, float, str]:
    """Return (component_value [0..1], over_bonus [1..1+cap], evidence)."""
    if min_years <= 0:
        return 1.0, 1.0, f"{years} years (no minimum required)"
    if years >= min_years:
        over = years - min_years
        bonus = min(over * EXP_OVER_BONUS_PER_YEAR, EXP_OVER_BONUS_CAP)
        return 1.0, 1.0 + bonus, f"{years} years >= {min_years}"
    return years / float(min_years), 1.0, f"{years} years < {min_years} (below minimum)"


def _location_fit(candidate_location: str, job_location: str) -> tuple[float, str]:
    if not job_location:
        return 1.0, "no location requirement"
    if not candidate_location:
        return 0.0, "candidate location unknown"
    cl = candidate_location.strip().casefold()
    jl = job_location.strip().casefold()
    if cl == jl:
        return 1.0, f"exact match: {candidate_location}"
    cl_country = cl.split(",")[-1].strip()
    jl_country = jl.split(",")[-1].strip()
    if cl_country and cl_country == jl_country:
        return 0.6, f"same country ({candidate_location} / {job_location})"
    if "remote" in cl:
        return 0.5, "candidate is remote"
    return 0.0, f"different location ({candidate_location} vs {job_location})"


def _skill_strength(
    skill: str,
    listed: set[str],
    inferred: Mapping[str, str],
) -> tuple[float, str, str | None]:
    """Return (credit in [0..1], kind, evidence_or_match_token).

    kind in {"listed", "family", "inferred", "missing"}.
    """
    if skill in listed:
        return 1.0, "listed", skill
    family = _FAMILIES_NORMALIZED.get(skill, set())
    fam_hit = sorted(family & listed)
    if fam_hit:
        return FAMILY_SKILL_CREDIT, "family", fam_hit[0]
    if skill in inferred:
        return INFERRED_SKILL_CREDIT, "inferred", inferred[skill]
    return 0.0, "missing", None


def _state_multiplier(candidate: dict) -> tuple[float, str]:
    """Combined status × availability multiplier with explanation."""
    status = (candidate.get("status") or "").strip()
    avail = (candidate.get("availability") or "").strip()
    s = STATUS_MULTIPLIERS.get(status, 1.0)
    a = AVAILABILITY_MULTIPLIERS.get(avail, 1.0)
    notes = []
    if s != 1.0:
        notes.append(f"status={status} (×{s:.2f})")
    if a != 1.0:
        notes.append(f"availability={avail} (×{a:.2f})")
    evidence = "; ".join(notes) if notes else "neutral"
    return s * a, evidence


# ---------------------------------------------------------------------------
# Main entry points
# ---------------------------------------------------------------------------

def score_candidate(
    job: dict,
    candidate: dict,
    semantic_score: float | None = None,
    inferred_skills: Mapping[str, str] | None = None,
    recency_score: float = 1.0,
) -> ScoreBreakdown:
    """Compute the full score breakdown for one candidate against one job."""

    inferred = dict(inferred_skills or {})
    must_set = normalize_set(job["requirements"]["mustHaveSkills"])
    nice_set = normalize_set(job["requirements"]["niceToHaveSkills"])
    listed = normalize_set(candidate.get("skills"))

    must_results = {s: _skill_strength(s, listed, inferred) for s in must_set}
    nice_results = {s: _skill_strength(s, listed, inferred) for s in nice_set}

    matched_must = sorted(s for s, (c, _, _) in must_results.items() if c >= 1.0)
    missing_must = sorted(s for s, (c, _, _) in must_results.items() if c == 0.0)
    matched_nice = sorted(s for s, (c, _, _) in nice_results.items() if c >= 1.0)
    missing_nice = sorted(s for s, (c, _, _) in nice_results.items() if c == 0.0)

    partial_must = [
        {"skill": s, "kind": kind, "evidence": ev, "credit": round(c, 2)}
        for s, (c, kind, ev) in sorted(must_results.items())
        if 0.0 < c < 1.0
    ]
    partial_nice = [
        {"skill": s, "kind": kind, "evidence": ev, "credit": round(c, 2)}
        for s, (c, kind, ev) in sorted(nice_results.items())
        if 0.0 < c < 1.0
    ]
    partials = partial_must + partial_nice

    must_cov = (
        sum(c for (c, _, _) in must_results.values()) / len(must_set)
        if must_set
        else 1.0
    )
    nice_cov = (
        sum(c for (c, _, _) in nice_results.values()) / len(nice_set)
        if nice_set
        else 0.0
    )

    exp_component, exp_bonus, exp_evidence = _experience_fit(
        candidate.get("yearsOfExperience", 0),
        job["requirements"].get("minYears", 0),
    )
    loc_fit, loc_evidence = _location_fit(
        candidate.get("location", ""),
        job["requirements"].get("location", ""),
    )

    use_semantic = semantic_score is not None
    sem = max(0.0, min(1.0, float(semantic_score))) if use_semantic else 0.0
    weights = _effective_weights(job, has_semantic=use_semantic)
    recency = max(0.0, min(1.0, float(recency_score)))

    components = {
        "must_have_coverage":    round(must_cov, 4),
        "nice_to_have_coverage": round(nice_cov, 4),
        "experience_fit":        round(exp_component, 4),
        "location_fit":          round(loc_fit, 4),
        "semantic_similarity":   round(sem, 4),
        "recency":               round(recency, 4),
    }

    raw = (
        weights["must_have"]    * must_cov
        + weights["nice_to_have"] * nice_cov
        + weights["experience"]   * exp_component
        + weights["location"]     * loc_fit
        + weights["semantic"]     * sem
        + weights["recency"]      * recency
    )

    if must_set and must_cov < 1.0:
        raw *= must_cov ** MUST_HAVE_PENALTY_EXP

    if exp_bonus > 1.0:
        raw *= exp_bonus

    state_mult, state_evidence = _state_multiplier(candidate)
    raw *= state_mult

    raw = max(0.0, min(1.0, raw))

    # ------------------------------------------------------------------
    # Reasons (evidence-anchored, weighted contributions)
    # ------------------------------------------------------------------
    reasons: list[Reason] = []
    if matched_must:
        reasons.append(Reason(
            "must_have_match",
            ", ".join(matched_must),
            weights["must_have"] * (len(matched_must) / max(len(must_set), 1)),
        ))
    for p in partial_must:
        reasons.append(Reason(
            f"must_have_{p['kind']}_match",
            f"{p['skill']} via {p['evidence']} (credit {p['credit']:.2f})",
            weights["must_have"] * p["credit"] / max(len(must_set), 1),
        ))
    if missing_must:
        reasons.append(Reason("must_have_gap", ", ".join(missing_must),
                              -weights["must_have"] * (len(missing_must) / max(len(must_set), 1))))
    if matched_nice:
        reasons.append(Reason(
            "nice_to_have_match",
            ", ".join(matched_nice),
            weights["nice_to_have"] * (len(matched_nice) / max(len(nice_set), 1)),
        ))
    for p in partial_nice:
        reasons.append(Reason(
            f"nice_to_have_{p['kind']}_match",
            f"{p['skill']} via {p['evidence']} (credit {p['credit']:.2f})",
            weights["nice_to_have"] * p["credit"] / max(len(nice_set), 1),
        ))
    reasons.append(Reason("experience_fit", exp_evidence,
                          weights["experience"] * exp_component))
    reasons.append(Reason("location_fit", loc_evidence,
                          weights["location"] * loc_fit))
    if use_semantic:
        reasons.append(Reason("semantic_similarity",
                              f"profile/job text cosine={sem:.2f}",
                              weights["semantic"] * sem))
    reasons.append(Reason("recency",
                          f"profile freshness factor={recency:.2f}",
                          weights["recency"] * recency))
    if state_mult != 1.0:
        reasons.append(Reason("recruiter_state", state_evidence, state_mult - 1.0))

    return ScoreBreakdown(
        candidate_id=candidate["id"],
        score=round(raw, 4),
        matched_skills=sorted(set(matched_must) | set(matched_nice)),
        partial_matches=partials,
        missing_must_have=missing_must,
        missing_nice_to_have=missing_nice,
        reasons=reasons,
        components=components,
        semantic_used=use_semantic,
        _matched_must_count=len(matched_must),
        _years=candidate.get("yearsOfExperience", 0),
        _updated_at=candidate.get("updatedAt", ""),
    )


def rank(
    job: dict,
    candidates: list[dict],
    top_k: int,
    semantic_scores: dict[str, float] | None = None,
    inferred_skills_map: dict[str, dict[str, str]] | None = None,
    recency_scores: dict[str, float] | None = None,
) -> list[ScoreBreakdown]:
    """Score every candidate and return the top_k breakdowns, deterministically."""
    breakdowns: list[ScoreBreakdown] = []
    for c in candidates:
        sem = semantic_scores.get(c["id"]) if semantic_scores else None
        inf = inferred_skills_map.get(c["id"]) if inferred_skills_map else None
        rec = recency_scores.get(c["id"], 1.0) if recency_scores else 1.0
        breakdowns.append(score_candidate(job, c, sem, inf, rec))
    breakdowns.sort(
        key=lambda b: (
            -b.score,
            -b._matched_must_count,
            -b._years,
            _DescStr(b._updated_at),
            b.candidate_id,
        )
    )
    return breakdowns[:top_k]


class _DescStr:
    """Sort strings descending while keeping numeric keys ascending in the tuple."""

    __slots__ = ("s",)

    def __init__(self, s: str):
        self.s = s

    def __lt__(self, other: "_DescStr") -> bool:  # noqa: D401
        return self.s > other.s

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _DescStr) and self.s == other.s


def breakdown_to_result(b: ScoreBreakdown) -> dict:
    return {
        "candidateId": b.candidate_id,
        "score": b.score,
        "matchedSkills": b.matched_skills,
        "partialMatches": b.partial_matches,
        "missingMustHaveSkills": b.missing_must_have,
        "missingNiceToHaveSkills": b.missing_nice_to_have,
        "reasons": [r.to_dict() for r in b.reasons],
        "components": b.components,
    }
