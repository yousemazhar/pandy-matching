import json

import pytest

from app.io_utils import find_candidate, find_job, load_candidates, load_jobs


def _write(tmp_path, name, data):
    p = tmp_path / name
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


def test_load_jobs_skips_malformed(tmp_path, capsys):
    data = [
        {"id": "j-1", "title": "t", "description": "d", "requirements": {"mustHaveSkills": ["React"]}},
        {"id": "j-bad"},  # missing required fields
        "not-an-object",
    ]
    p = _write(tmp_path, "jobs.json", data)
    jobs = load_jobs(p)
    assert len(jobs) == 1
    assert jobs[0]["id"] == "j-1"
    err = capsys.readouterr().err
    assert "skipped" in err or "skipping" in err


def test_load_candidates_fills_optional_defaults(tmp_path):
    data = [{"id": "c-1", "fullName": "X", "skills": []}]
    p = _write(tmp_path, "c.json", data)
    cands = load_candidates(p)
    assert cands[0]["summary"] == ""
    assert cands[0]["projects"] == []
    assert cands[0]["yearsOfExperience"] == 0


def test_load_candidates_rejects_non_array(tmp_path):
    p = _write(tmp_path, "c.json", {"id": "c-1"})
    with pytest.raises(ValueError):
        load_candidates(p)


def test_find_job_unknown_raises():
    with pytest.raises(KeyError):
        find_job([{"id": "j-1"}], "j-zzz")


def test_find_candidate_unknown_raises():
    with pytest.raises(KeyError):
        find_candidate([{"id": "c-1"}], "c-zzz")


def test_load_jobs_normalizes_requirements(tmp_path):
    data = [{"id": "j-1", "title": "t", "description": "d", "requirements": {}}]
    p = _write(tmp_path, "jobs.json", data)
    jobs = load_jobs(p)
    assert jobs[0]["requirements"]["mustHaveSkills"] == []
    assert jobs[0]["requirements"]["minYears"] == 0


def test_jobs_sorted_deterministically(tmp_path):
    data = [
        {"id": "j-2", "title": "t", "description": "d", "requirements": {}},
        {"id": "j-1", "title": "t", "description": "d", "requirements": {}},
    ]
    p = _write(tmp_path, "jobs.json", data)
    jobs = load_jobs(p)
    assert [j["id"] for j in jobs] == ["j-1", "j-2"]
