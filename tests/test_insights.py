from matching.insights import build_insights, build_summary
from matching.scoring import score_candidate


def _job():
    return {
        "id": "j-x",
        "title": "Frontend Engineer",
        "description": "React app",
        "requirements": {
            "mustHaveSkills": ["React", "TypeScript", "CSS"],
            "niceToHaveSkills": ["Storybook"],
            "minYears": 3,
            "location": "Cairo, Egypt",
        },
    }


def _cand_full():
    return {
        "id": "c-1",
        "fullName": "Alice",
        "headline": "React + TS engineer",
        "summary": "",
        "location": "Cairo, Egypt",
        "yearsOfExperience": 5,
        "skills": ["React", "TypeScript", "CSS"],
        "experience": [
            {"company": "Acme", "title": "FE", "start": "2020-01", "end": "Present",
             "highlights": ["Led the React migration across 12 screens."]}
        ],
        "projects": [{"name": "UI Kit", "description": "Storybook-driven library", "tech": ["React"]}],
        "updatedAt": "2026-01-01",
    }


def test_strengths_use_evidence_when_present():
    job = _job()
    cand = _cand_full()
    b = score_candidate(job, cand)
    ins = build_insights(job, cand, b)
    react_strength = next(s for s in ins["strengths"] if s["skill"] == "React")
    assert "Acme" in react_strength["evidence"] or "React" in react_strength["evidence"]


def test_skill_gaps_classify_must_vs_nice():
    job = _job()
    cand = {**_cand_full(), "skills": ["React"]}
    b = score_candidate(job, cand)
    ins = build_insights(job, cand, b)
    types = {g["skill"]: g["type"] for g in ins["skillGaps"]}
    assert types.get("TypeScript") == "must_have"
    assert types.get("CSS") == "must_have"
    assert types.get("Storybook") == "nice_to_have"


def test_recommendations_target_specific_gaps():
    job = _job()
    cand = {**_cand_full(), "skills": ["React", "TypeScript"]}
    b = score_candidate(job, cand)
    ins = build_insights(job, cand, b)
    skills = [r["skill"] for r in ins["recommendedNextSteps"]]
    assert "CSS" in skills


def test_summary_flags_missing_must_have():
    job = _job()
    cand = {**_cand_full(), "skills": ["React"]}
    b = score_candidate(job, cand)
    s = build_summary(job, cand, b)
    assert "TypeScript" in s or "CSS" in s


def test_summary_strong_when_complete():
    job = _job()
    cand = _cand_full()
    b = score_candidate(job, cand)
    s = build_summary(job, cand, b)
    assert s.startswith("Strong fit")
