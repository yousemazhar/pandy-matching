from matching.scoring import rank, score_candidate


def _job(must, nice=None, min_years=3, location=""):
    return {
        "id": "j-x",
        "title": "T",
        "description": "D",
        "requirements": {
            "mustHaveSkills": list(must),
            "niceToHaveSkills": list(nice or []),
            "minYears": min_years,
            "location": location,
        },
    }


def _cand(cid, skills, years=5, location="", updated="2026-01-01"):
    return {
        "id": cid,
        "fullName": cid,
        "headline": "",
        "summary": "",
        "location": location,
        "yearsOfExperience": years,
        "skills": list(skills),
        "experience": [],
        "projects": [],
        "updatedAt": updated,
    }


def test_full_match_high_score():
    job = _job(["React", "TypeScript"], ["Vitest"], min_years=3)
    cand = _cand("c-1", ["React", "TypeScript", "Vitest"], years=5)
    b = score_candidate(job, cand)
    assert b.score > 0.9
    assert b.missing_must_have == []
    assert "React" in b.matched_skills


def test_missing_must_have_penalises_heavily():
    job = _job(["React", "TypeScript", "CSS"], min_years=3)
    full = _cand("c-full", ["React", "TypeScript", "CSS"], years=5)
    partial = _cand("c-partial", ["React", "TypeScript"], years=5)
    none = _cand("c-none", ["Vue"], years=5)

    s_full = score_candidate(job, full).score
    s_partial = score_candidate(job, partial).score
    s_none = score_candidate(job, none).score

    assert s_full > s_partial > s_none
    # Heavy penalty: partial coverage should not be close to full.
    assert s_partial < 0.75 * s_full


def test_experience_below_minimum_penalises():
    job = _job(["React"], min_years=5)
    junior = _cand("c-j", ["React"], years=2)
    senior = _cand("c-s", ["React"], years=5)
    assert score_candidate(job, junior).score < score_candidate(job, senior).score


def test_experience_over_bonus_capped():
    job = _job(["React"], min_years=3)
    a = _cand("c-a", ["React"], years=3)
    b = _cand("c-b", ["React"], years=20)
    sa = score_candidate(job, a).score
    sb = score_candidate(job, b).score
    # Bonus is capped, so 20yrs cannot dramatically dominate a 3yr full match.
    assert sb >= sa
    assert sb <= sa * 1.25  # capped at +20%


def test_nice_to_have_is_not_dominant():
    job = _job(["React", "TypeScript"], nice=["Storybook", "Vitest"], min_years=3)
    full_must_no_nice = _cand("c-1", ["React", "TypeScript"], years=5)
    one_must_all_nice = _cand("c-2", ["React", "Storybook", "Vitest"], years=5)
    assert score_candidate(job, full_must_no_nice).score > score_candidate(job, one_must_all_nice).score


def test_tie_breakers():
    job = _job(["React"], min_years=3)
    a = _cand("c-1", ["React"], years=4, updated="2026-01-01")
    b = _cand("c-2", ["React"], years=6, updated="2026-01-01")
    out = rank(job, [a, b], top_k=2)
    # Same score → higher experience wins.
    assert out[0].candidate_id == "c-2"


def test_unknown_skills_ignored_for_must_have():
    job = _job(["React", "TypeScript"], min_years=3)
    cand = _cand("c-1", ["React", "TypeScript", "Esperanto"], years=5)
    b = score_candidate(job, cand)
    assert "Esperanto" not in b.matched_skills


def test_empty_skills_does_not_crash():
    job = _job(["React"], min_years=3)
    cand = _cand("c-1", [], years=5)
    b = score_candidate(job, cand)
    assert b.score >= 0.0
    assert "React" in b.missing_must_have


def test_aliases_match():
    job = _job(["JavaScript", "TypeScript"], min_years=2)
    cand = _cand("c-1", ["js", "TS"], years=3)
    b = score_candidate(job, cand)
    assert b.missing_must_have == []


def test_location_match():
    job = _job(["React"], min_years=3, location="Cairo, Egypt")
    same = _cand("c-1", ["React"], years=5, location="Cairo, Egypt")
    other_country = _cand("c-2", ["React"], years=5, location="Berlin, Germany")
    assert score_candidate(job, same).score > score_candidate(job, other_country).score


def test_semantic_score_used_when_provided():
    job = _job(["React"], min_years=3)
    cand = _cand("c-1", ["React"], years=5)
    low = score_candidate(job, cand, semantic_score=0.0).score
    high = score_candidate(job, cand, semantic_score=1.0).score
    assert high > low
