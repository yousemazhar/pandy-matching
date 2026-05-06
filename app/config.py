"""Central configuration: weights, paths, defaults.

All scoring weights and tunables live here so they can be adjusted without
touching logic. Per-job overrides are supported via `requirements.weights`
in jobs.json (see `_effective_weights` in `matching/scoring.py`).
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = ROOT / "cache"
OUTPUTS_DIR = ROOT / "outputs"

JOBS_PATH = DATA_DIR / "jobs.json"
CANDIDATES_PATH = DATA_DIR / "candidates.json"

DEFAULT_TOP_K = 10

# ---------------------------------------------------------------------------
# Scoring weights — must sum to 1.0. Per-job overrides supported.
# ---------------------------------------------------------------------------
WEIGHTS = {
    "must_have":     0.45,
    "nice_to_have":  0.13,
    "experience":    0.18,
    "location":      0.04,
    "semantic":      0.15,
    "recency":       0.05,
}

# Penalty exponent applied when must-haves are missing.
# final *= must_have_coverage ** MUST_HAVE_PENALTY_EXP
MUST_HAVE_PENALTY_EXP = 1.5

# Experience fit: linear ramp below minYears, mild capped bonus above.
EXP_OVER_BONUS_PER_YEAR = 0.05  # +5% per year above minYears
EXP_OVER_BONUS_CAP = 0.20       # capped at +20%

# ---------------------------------------------------------------------------
# Skill credit policy
# ---------------------------------------------------------------------------
# Direct listed match counts as 1.0.
FAMILY_SKILL_CREDIT = 0.8        # candidate has a family member of the must-have
INFERRED_SKILL_CREDIT = 0.5      # skill is evidenced in text but not in skills[]

# Skill families: an abstract must-have is satisfied (partially) by any of its
# concrete members. Keys + values are passed through skill normalization.
SKILL_FAMILIES: dict[str, set[str]] = {
    "Forms":              {"React Hook Form", "Formik", "Zod"},
    "Data Visualization": {"D3", "Recharts", "Chart.js", "Visx", "Nivo"},
    "Performance":        {"Code Splitting", "Lighthouse", "Web Vitals", "Core Web Vitals"},
    "Testing Library":    {"Jest", "Vitest", "Cypress", "Playwright"},
    "Accessibility":      {"axe-core", "ARIA"},
}

# ---------------------------------------------------------------------------
# Recruiter-state multipliers (applied as final multipliers on the raw score)
# ---------------------------------------------------------------------------
STATUS_MULTIPLIERS: dict[str, float] = {
    "Open to work": 1.00,
    "Interviewing": 0.97,
    "Hired":        0.00,   # filter out
    "Not looking":  0.00,   # filter out
}

AVAILABILITY_MULTIPLIERS: dict[str, float] = {
    "Immediate": 1.05,
    "2 weeks":   1.03,
    "1 month":   1.00,
    "2 months":  0.99,
    "3 months":  0.97,
}

# ---------------------------------------------------------------------------
# Recency / freshness signal (anchored to most recent updatedAt in the dataset)
# ---------------------------------------------------------------------------
RECENCY_HALF_LIFE_DAYS = 180

# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_CACHE_FILE = CACHE_DIR / "embeddings.npz"
