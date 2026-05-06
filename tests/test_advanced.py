"""Tests for the advanced scoring features:

- skill family relaxation
- implicit-skill inference
- recency component
- recruiter-state multipliers
- per-job weight overrides
"""

from matching.pipeline import _recency_scores
from matching.scoring import score_candidate
from matching.skill_inference import infer_skills


def _job(must, nice=None, min_years=3, location="", weights=None):
    reqs = {
        "mustHaveSkills": list(must),
        "niceToHaveSkills": list(nice or []),
        "minYears": min_years,
        "location": location,
    }
    if weights is not None:
        reqs["weights"] = weights
    return {"id": "j-x", "title": "T", "description": "D", "requirements": reqs}


def _cand(cid, skills, **kw):
    base = {
        "id": cid,
        "fullName": cid,
        "headline": "",
        "summary": "",
        "location": "",
        "yearsOfExperience": 5,
        "skills": list(skills),
        "experience": [],
        "projects": [],
        "updatedAt": "2026-01-01",
        "status": "",
        "availability": "",
    }
    base.update(kw)
    return base


# ---------------------------------------------------------------------------
# Skill family relaxation
# ---------------------------------------------------------------------------
def test_family_credit_applies_for_data_visualization():
    job = _job(["React", "TypeScript", "Data Visualization"], min_years=3)
    listed_d3 = _cand("c-1", ["React", "TypeScript", "D3"])
    no_dv = _cand("c-2", ["React", "TypeScript"])
    listed_dv = _cand("c-3", ["React", "TypeScript", "Data Visualization"])

    s_listed = score_candidate(job, listed_d3).score
    s_none = score_candidate(job, no_dv).score
    s_full = score_candidate(job, listed_dv).score
    assert s_full > s_listed > s_none


def test_family_credit_for_forms_via_react_hook_form():
    job = _job(["React", "TypeScript", "Forms", "Accessibility"], min_years=3)
    rhf = _cand("c-1", ["React", "TypeScript", "React Hook Form", "Accessibility"])
    b = score_candidate(job, rhf)
    assert any(p["skill"] == "Forms" and p["kind"] == "family" for p in b.partial_matches)


# ---------------------------------------------------------------------------
# Implicit-skill inference
# ---------------------------------------------------------------------------
def test_infer_from_highlights():
    candidate = {
        "skills": ["React"],
        "headline": "",
        "summary": "",
        "experience": [
            {"company": "Acme", "highlights": ["Improved Lighthouse score from 60 to 95."]}
        ],
        "projects": [],
    }
    inferred = infer_skills(candidate, ["Lighthouse", "React", "Storybook"])
    assert "Lighthouse" in inferred
    assert "React" not in inferred  # already listed
    assert "Storybook" not in inferred


def test_inference_lifts_score_when_skill_evidenced_in_text():
    job = _job(["React", "Performance"], min_years=3)
    listed = _cand("c-listed", ["React", "Performance"])
    evidenced = _cand(
        "c-text", ["React"],
        experience=[{"company": "X", "highlights": ["Improved Lighthouse score by 30 points."]}],
    )
    no_perf = _cand("c-none", ["React"])

    s_listed = score_candidate(job, listed).score
    # Evidenced via text: family for Performance via Lighthouse.
    s_evidenced = score_candidate(job, evidenced, inferred_skills={"Performance": "experience: ..."}).score
    s_none = score_candidate(job, no_perf).score
    assert s_listed > s_evidenced > s_none


# ---------------------------------------------------------------------------
# Recency
# ---------------------------------------------------------------------------
def test_recency_uses_dataset_anchor():
    cands = [
        {"id": "c-old", "updatedAt": "2025-01-01"},
        {"id": "c-new", "updatedAt": "2026-04-01"},
    ]
    rec = _recency_scores(cands)
    assert rec["c-new"] == 1.0
    assert 0.0 < rec["c-old"] < 1.0


def test_lower_recency_reduces_score():
    job = _job(["React"], min_years=3)
    cand = _cand("c-1", ["React"])
    fresh = score_candidate(job, cand, recency_score=1.0).score
    stale = score_candidate(job, cand, recency_score=0.1).score
    assert fresh > stale


# ---------------------------------------------------------------------------
# Recruiter-state multipliers
# ---------------------------------------------------------------------------
def test_status_hired_filters_out_candidate():
    job = _job(["React"], min_years=3)
    cand = _cand("c-1", ["React"], status="Hired")
    assert score_candidate(job, cand).score == 0.0


def test_availability_immediate_boosts_score():
    job = _job(["React"], min_years=3)
    a = _cand("c-imm", ["React"], availability="Immediate")
    b = _cand("c-3mo", ["React"], availability="3 months")
    assert score_candidate(job, a).score > score_candidate(job, b).score


def test_status_open_to_work_neutral():
    job = _job(["React"], min_years=3)
    neutral = _cand("c-1", ["React"])
    open_ = _cand("c-2", ["React"], status="Open to work")
    # Open to work has multiplier 1.0 → identical scores.
    assert score_candidate(job, neutral).score == score_candidate(job, open_).score


# ---------------------------------------------------------------------------
# Per-job weight overrides
# ---------------------------------------------------------------------------
def test_per_job_weight_override_changes_score():
    cand = _cand("c-1", ["React"], yearsOfExperience=10)
    j_default = _job(["React", "TypeScript"], min_years=3)
    j_exp_heavy = _job(
        ["React", "TypeScript"],
        min_years=3,
        weights={"experience": 0.50, "must_have": 0.20},
    )
    s_default = score_candidate(j_default, cand).score
    s_exp = score_candidate(j_exp_heavy, cand).score
    # Exp-heavy weighting should reward this 10-yr partial match more.
    assert s_exp > s_default


def test_overrides_renormalize():
    """An override that doesn't sum to 1.0 still produces score in [0,1]."""
    job = _job(["React"], min_years=3, weights={"must_have": 5.0})
    cand = _cand("c-1", ["React"])
    s = score_candidate(job, cand).score
    assert 0.0 <= s <= 1.0
