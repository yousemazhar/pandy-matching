# Pandy AI — Candidate Matching Module

A self-contained, local Python module + CLI that ranks candidates against jobs, explains every score with concrete evidence, and produces actionable per-candidate insights. Implements the optional **Option B (embedding + hybrid)** scoring path with a deterministic baseline-only fallback.

---

## How to run the CLI

```bash
# Full install (recommended — enables hybrid embedding scoring)
pip install -r requirements.txt

# OR: minimal install — baseline-only, no embedding model
pip install -r requirements-min.txt

# Rank candidates for one job
python -m app.rank --job-id j-001 --top-k 10 --out outputs/j-001.json

# Explain one (job, candidate) pair (human-readable; add --json for JSON)
python -m app.explain --job-id j-005 --candidate-id c-011

# Run the demo for every job at once
python -m app.demo --out-dir outputs/

# Build the comparison/ablation report
python -m matching.evaluation --out evaluation_report.md

# Tests (41 unit tests across normalization, scoring, IO, insights, families,
# inference, recency, recruiter-state, per-job weights)
python -m pytest -q

# Force baseline-only mode (skip embeddings)
python -m app.demo --no-embeddings --out-dir outputs/
```

All CLIs accept `--jobs <path>` and `--candidates <path>` to point at alternate data files. Unknown ids exit with code `2` and print the valid ids on stderr.

---

## Approach (baseline vs embeddings)

**Hybrid scoring** combining a strong deterministic baseline with semantic similarity from a local sentence-transformers model.

The deterministic component dominates so missing must-have skills always heavily reduce a candidate's rank. The embedding component breaks ties between profiles with similar skill coverage and rewards strong domain alignment in headline / summary / project text.

If `sentence-transformers` is not installed, or the model fails to download, the scorer logs a warning and falls back to baseline-only mode. The semantic weight is redistributed proportionally so component weights still sum to 1.0. Output `meta.approach` reads `hybrid-v2` in the full path and `baseline-v2` in the fallback path.

**Embedding model:** `sentence-transformers/all-MiniLM-L6-v2` (≈80 MB, CPU-friendly, Apache 2.0, fully offline after first download). Vectors are unit-normalized and cached to `cache/embeddings.npz` keyed by SHA-1 of input text — reruns are byte-identical and fast.

---

## Scoring formula (with weights)

```
raw =  0.45 · must_have_coverage         # weighted by per-skill credit (see below)
     + 0.13 · nice_to_have_coverage
     + 0.18 · experience_fit             # 1.0 if years ≥ minYears, linear ramp below
     + 0.04 · location_fit               # 1.0 exact, 0.6 same country, 0.5 remote, 0.0 else
     + 0.15 · semantic_similarity        # cosine(job_text, candidate_text) ∈ [0,1]
     + 0.05 · recency                    # 0.5 ** (days_since_anchor / half_life=180d)

if any must-have is missing/partial:
    raw *= must_have_coverage ** 1.5     # heavy non-linear penalty

if years > minYears:
    raw *= min(1 + 0.05·(years − minYears), 1.20)   # capped over-experience bonus

raw *= status_multiplier × availability_multiplier   # recruiter-state filters/boosts

score = clamp(raw, 0.0, 1.0)
```

**Per-skill credit policy** (used for both must- and nice-to-have coverage):

| Match kind | Credit | Example |
|---|---|---|
| Listed in `candidate.skills[]` | 1.00 | candidate has `"React"` and job needs `"React"` |
| Family member of an abstract must-have | 0.80 | candidate has `"D3"` → credits `"Data Visualization"` (0.80) |
| Evidenced in candidate text only (inferred) | 0.50 | highlight mentions `"Lighthouse"` → credits `"Performance"` (0.50) |
| Otherwise | 0.00 | treated as missing |

**Skill families** (configurable in `app/config.py → SKILL_FAMILIES`):
- `Forms ⊇ {React Hook Form, Formik, Zod}`
- `Data Visualization ⊇ {D3, Recharts, Chart.js, Visx, Nivo}`
- `Performance ⊇ {Code Splitting, Lighthouse, Web Vitals, Core Web Vitals}`
- `Testing Library ⊇ {Jest, Vitest, Cypress, Playwright}`
- `Accessibility ⊇ {axe-core, ARIA}`

**Recruiter-state multipliers** (configurable):
- `status="Hired"` or `"Not looking"` → ×0.0 (filters out)
- `status="Interviewing"` → ×0.97
- `availability="Immediate"` → ×1.05; `"3 months"` → ×0.97

**Tie-breakers (deterministic):** higher score → more must-haves matched → more years → newer `updatedAt` → smaller `candidateId`.

**Per-job weight overrides.** Any job in `jobs.json` may set `requirements.weights = {...}` to override any subset of the global weights; the scorer renormalizes to sum 1.0. Useful for senior performance roles (raise `experience`) or design-systems roles (raise `nice_to_have`).

---

## Normalization logic

Implemented in [`matching/skill_normalization.py`](matching/skill_normalization.py).

- **Case-insensitive matching** via `casefold()` on the lookup key.
- **Whitespace stripped**, **deduplication** via `set()`.
- **Alias table** (canonical forms):
  - `JS / javascript / ecmascript → JavaScript`
  - `TS / typescript → TypeScript`
  - `ReactJS / react.js / react js → React`
  - `Node / nodejs / node.js → Node.js`
  - `Tailwindcss / tailwind css → Tailwind`
  - `RTL / react testing library / testing library → Testing Library`
  - `Redux / RTK / redux toolkit → Redux Toolkit`
  - `RHF / react hook form → React Hook Form`
  - `a11y → Accessibility`, `perf → Performance`, `d3.js → D3`, etc.
- **Unknown skills** pass through (whitespace-stripped) instead of being silently dropped, so a skill that's literally identical between job and candidate still matches even if it isn't in the alias table.
- **Implicit-skill inference** (in [`matching/skill_inference.py`](matching/skill_inference.py)) extends normalization to the candidate's *text*: for every skill the job cares about (must, nice, and family members), it scans `headline`, `summary`, `experience.highlights`, `projects.description`, and `projects.tech` using all known surface forms (canonical + aliases) with word-boundary regex. A hit not already listed in `skills[]` is reported with the quoted source so the scorer can grant 0.50 credit and `reasons[]` can show the evidence.

---

## Example output snippet

`python -m app.rank --job-id j-005 --top-k 1` (truncated; `c-011` is the recommended top match — listed React Hook Form + Zod credit the abstract `Forms` must-have via the family table):

```json
{
  "jobId": "j-005",
  "topK": 1,
  "results": [
    {
      "candidateId": "c-011",
      "score": 0.8483,
      "matchedSkills": ["Accessibility", "React", "React Hook Form", "TypeScript", "Zod"],
      "partialMatches": [
        {
          "skill": "Forms",
          "kind": "family",
          "evidence": "React Hook Form",
          "credit": 0.8
        },
        {
          "skill": "Error Handling",
          "kind": "inferred",
          "evidence": "project:Recruiter Notes: Notes editor with validation, autosave, and error handling.",
          "credit": 0.5
        }
      ],
      "missingMustHaveSkills": [],
      "missingNiceToHaveSkills": ["Vitest"],
      "reasons": [
        { "type": "must_have_match",          "evidence": "Accessibility, React, TypeScript",                   "weight":  0.397 },
        { "type": "must_have_family_match",   "evidence": "Forms via React Hook Form (credit 0.80)",            "weight":  0.106 },
        { "type": "nice_to_have_match",       "evidence": "React Hook Form, Zod",                                "weight":  0.076 },
        { "type": "experience_fit",           "evidence": "3 years >= 3",                                        "weight":  0.212 },
        { "type": "location_fit",             "evidence": "exact match: Cairo, Egypt",                           "weight":  0.047 },
        { "type": "recency",                  "evidence": "profile freshness factor=1.00",                       "weight":  0.059 }
      ],
      "components": {
        "must_have_coverage":    0.95,
        "nice_to_have_coverage": 0.625,
        "experience_fit":        1.0,
        "location_fit":          1.0,
        "semantic_similarity":   0.0,
        "recency":               1.0
      },
      "insights": {
        "strengths": [
          { "skill": "Accessibility",     "evidence": "Formly: Improved accessibility for form errors and helper text." },
          { "skill": "React Hook Form",   "evidence": "Recruiter Notes: Notes editor with validation, autosave, and error handling." }
        ],
        "skillGaps": [
          { "skill": "Vitest", "type": "nice_to_have", "severity": "low" }
        ],
        "recommendedNextSteps": [
          { "skill": "Vitest", "priority": "medium",
            "action": "Migrate a Jest test suite to Vitest and write at least one component + one hook test." }
        ]
      },
      "summary": "Strong fit: Mai Sherif covers all 4 must-haves and 2 nice-to-haves."
    }
  ],
  "meta": {
    "approach": "baseline-v2",
    "weightsConfig": "see app/config.py (per-job overrides via requirements.weights)",
    "generatedAt": "2026-05-04T00:00:00Z"
  }
}
```

A full demo run produces one such file per job in `outputs/` (`j-001.json` … `j-005.json`). Reruns are byte-identical apart from `meta.generatedAt`.

---

## Trade-offs and next improvements

**Trade-offs in the current design**

- **Embedding contribution is capped at 15%** by design, so it can break ties but cannot override a missing must-have. To make it more decisive in close races, raise `WEIGHTS["semantic"]` in `app/config.py` and re-run the evaluation report.
- **Inference credit is conservative (0.50).** A skill demonstrated in a project but not listed earns half-credit. This avoids over-rewarding a one-off keyword mention but means a candidate whose entire profile is project-driven (sparse `skills[]`) is still slightly under-scored vs one who lists everything.
- **Skill families are manually curated** in `app/config.py`. They cover the obvious cases for this dataset; growing them is a knob, not an algorithmic problem.
- **Location matching is string-based** ("Cairo, Egypt" / same-country / remote). A geocoder + commute-radius signal would handle relocations and metropolitan areas better.
- **Recency uses a 180-day half-life anchored on the most recent profile in the dataset** (not on "today"), which keeps outputs deterministic but means freshness is *relative*. For a live system, anchor on the run date.

**Next improvements (ranked, audit-driven)**

The audit script (`python -m matching.evaluation`) compared rankings to the underlying data and surfaced:

1. **Eight job × candidate pairs that gain ≥10 ranks under the new scorer** (e.g. c-005 onto j-004 #1, c-011 onto j-005 #1, c-001 onto j-002 #1) — demonstrating that families + inference are doing real work. Review with a recruiter to set seeded judgments and measure NDCG@10 on future changes.
2. **Curate skill families per job category** rather than globally. A "Performance" role might want a tighter family ({Web Vitals, Lighthouse}) than a "Frontend Engineer" role.
3. **Decay listed-but-unevidenced skills.** A candidate who lists "Accessibility" but never mentions it in any project should arguably get less than 1.00 credit. Combine listing-with-evidence into a single 0–1 credit.
4. **Per-job weight overrides — actually use them in jobs.json.** The infra is in place; recruiters can now tune individual postings without touching code.
5. **Surface partial matches in the human-readable explain output.** Currently shown via dedicated reason types (`must_have_family_match`, `must_have_inferred_match`); adding a one-line "Partial credit: ..." block in the CLI would aid recruiter review.
6. **Negative signals.** A "Hired" candidate is filtered (×0); also consider down-weighting candidates whose `notes[]` flag concerns, or who haven't updated `updatedAt` in 12+ months.

---

## Time spent

I worked through this with help from Claude code — I drove the design choices, reviewed every file, ran tests, and made the final calls; the AI wrote the bulk of the boilerplate code, tests, and README scaffolding under my direction.

| Phase | Wall-clock | Mostly me / mostly AI |
|---|---|---|
| Reading the spec, sketching the approach, choosing baseline + hybrid path | ~15 min | me |
| Project scaffold (`app/`, `matching/`, `tests/`, `data/`, `requirements*.txt`, `.gitignore`) | ~10 min | AI |
| `skill_normalization.py` (alias table + tests) | ~15 min | AI; me curated the alias list |
| `io_utils.py` (schema-tolerant loaders, malformed-skip, unknown-id errors) | ~15 min | AI |
| `scoring.py` v1 (formula, weights, must-have penalty, tie-breakers, reasons) | ~30 min | me on the formula/weights, AI on dataclasses + plumbing |
| `embeddings.py` (lazy encoder, `.npz` cache, graceful fallback) | ~25 min | AI |
| `insights.py` (strengths/gaps/recommendations, per-skill action templates) | ~20 min | AI; me curated the recommendation templates |
| `pipeline.py` + 3 CLI entry points (`rank`, `explain`, `demo`) | ~20 min | AI |
| Unit tests v1 (30 across normalization / scoring / IO / insights) | ~25 min | AI; me reviewed for coverage gaps |
| `evaluation.py` ablation report + manual inspection | ~15 min | AI |
| Pin failure on Python 3.14 (relaxed torch/numpy ranges) | ~5 min | me from the install log, AI updated pins |
| Data audit (output ↔ input) — surfaced families + inference gaps | ~15 min | me framed the questions, AI ran the audit script |
| **Round 2 — feature work driven by the audit** | | |
| Implicit-skill inference (`skill_inference.py`) | ~15 min | me on policy (0.50 credit, surface forms), AI on impl |
| Skill-family relaxation (config + scoring integration) | ~15 min | me curated family lists, AI on plumbing |
| Recency / freshness signal (dataset-anchored half-life) | ~10 min | me chose dataset-anchor, AI implemented |
| Recruiter-state filters/boosts (status × availability multipliers) | ~10 min | me chose multipliers, AI implemented |
| Per-job weight overrides (`requirements.weights` → renormalize) | ~10 min | AI |
| 11 new unit tests for the round-2 features | ~15 min | AI; me reviewed |
| README rewrite to the 7 specified sections | ~25 min | both |
| **Total** | **~5 h 10 min** | |
