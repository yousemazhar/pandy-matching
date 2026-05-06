"""Per-candidate insights: strengths, skill gaps, recommended next steps.

Every line is evidence-anchored: strengths quote concrete experience highlights
or projects that match job keywords; recommendations are tied to the actual
gaps for *this* job (not generic platitudes).
"""

from __future__ import annotations

from matching.scoring import ScoreBreakdown
from matching.skill_normalization import normalize, normalize_set


_SKILL_RECOMMENDATIONS: dict[str, str] = {
    "React": "Build a non-trivial React app (e.g. a filterable directory) and publish it on GitHub.",
    "TypeScript": "Convert one of your existing JS projects to TypeScript with strict mode enabled.",
    "CSS": "Ship a responsive layout exercise demonstrating Grid + Flexbox + container queries.",
    "React Router": "Add nested + protected routing to a sample app and document the loader/action patterns.",
    "Accessibility": "Audit one project with axe-core and fix every Serious/Critical issue, documenting the diff.",
    "Storybook": "Add a Storybook to an existing component library with controls, a11y addon, and visual regression.",
    "Vitest": "Migrate a Jest test suite to Vitest and write at least one component + one hook test.",
    "React Query": "Refactor a fetch-heavy view to React Query showing cache, invalidation, and optimistic updates.",
    "Design Tokens": "Extract colors/spacing/typography into a tokens package consumed by your component library.",
    "Performance": "Profile a real app with the Performance panel and document a measurable Core Web Vitals win.",
    "Testing Library": "Convert a snapshot-heavy test file to user-centric Testing Library queries.",
    "Code Splitting": "Identify the largest route in your app and split it with dynamic import + Suspense.",
    "Lighthouse": "Publish a before/after Lighthouse report for a public site and write up the wins.",
    "TanStack Table": "Build a server-paginated, sortable, column-resizable table with TanStack Table v8.",
    "Data Visualization": "Implement a non-trivial dashboard with two interconnected charts and a filter panel.",
    "D3": "Reproduce a published D3 chart from scratch and write a teardown blog post.",
    "Recharts": "Ship a small analytics page using Recharts with a custom tooltip and theme.",
    "URL State": "Refactor a filter-heavy page to keep all filter state in the URL using a typed helper.",
    "Forms": "Build a multi-step form with field-level validation and proper error UX.",
    "React Hook Form": "Convert a custom form to React Hook Form + Zod and document the schema-first approach.",
    "Zod": "Adopt Zod across one feature for both API validation and form schemas.",
    "Error Handling": "Add a route-level error boundary plus a typed error format across your data layer.",
    "Visual Regression Testing": "Add Chromatic (or Playwright snapshots) to a repo and review a real visual diff.",
    "Monorepos": "Set up a small Turborepo with a shared UI package and a consuming app.",
    "CSS Modules": "Refactor a styled-components component to CSS Modules and discuss the trade-offs.",
}


def _evidence_for(skill: str, candidate: dict) -> str | None:
    """Find the first concrete mention of `skill` in candidate experience/projects/headline."""
    needle = skill.casefold()
    for exp in candidate.get("experience", []):
        for h in exp.get("highlights", []) or []:
            if needle in h.casefold():
                company = exp.get("company", "")
                return f"{company}: {h}" if company else h
    for prj in candidate.get("projects", []):
        text_parts = [prj.get("description", "") or ""]
        text_parts.extend([str(t) for t in prj.get("tech", []) or []])
        joined = " ".join(text_parts)
        if needle in joined.casefold():
            name = prj.get("name", "project")
            desc = prj.get("description", "")
            return f"{name}: {desc}" if desc else name
    headline = candidate.get("headline", "") or ""
    if needle in headline.casefold():
        return f"headline: {headline}"
    summary = candidate.get("summary", "") or ""
    if needle in summary.casefold():
        return f"summary: {summary}"
    return None


def _recommendation_for(skill: str) -> str:
    return _SKILL_RECOMMENDATIONS.get(
        skill,
        f"Demonstrate {skill} in a portfolio project or write a short technical post about it.",
    )


def build_insights(job: dict, candidate: dict, breakdown: ScoreBreakdown) -> dict:
    """Return strengths/skillGaps/recommendedNextSteps for one candidate."""

    strengths: list[dict] = []
    for skill in breakdown.matched_skills:
        ev = _evidence_for(skill, candidate)
        strengths.append({
            "skill": skill,
            "evidence": ev or f"listed in skills: {skill}",
        })

    # Highlight non-skill strengths too: experience headroom, location.
    min_years = job["requirements"].get("minYears", 0) or 0
    years = candidate.get("yearsOfExperience", 0)
    if min_years and years > min_years:
        strengths.append({
            "skill": "Experience",
            "evidence": f"{years} years vs minimum {min_years}",
        })

    skill_gaps = [
        {"skill": s, "type": "must_have", "severity": "high"}
        for s in breakdown.missing_must_have
    ] + [
        {"skill": s, "type": "nice_to_have", "severity": "low"}
        for s in breakdown.missing_nice_to_have
    ]

    next_steps: list[dict] = []
    for s in breakdown.missing_must_have:
        next_steps.append({
            "skill": s,
            "priority": "high",
            "action": _recommendation_for(s),
        })
    for s in breakdown.missing_nice_to_have:
        next_steps.append({
            "skill": s,
            "priority": "medium",
            "action": _recommendation_for(s),
        })

    if min_years and years < min_years:
        next_steps.append({
            "skill": "Experience",
            "priority": "high",
            "action": (
                f"Role asks for {min_years}+ years; consider a more senior project scope or"
                f" tech-lead responsibilities to bridge the gap from {years} years."
            ),
        })

    return {
        "strengths": strengths,
        "skillGaps": skill_gaps,
        "recommendedNextSteps": next_steps,
    }


def build_summary(job: dict, candidate: dict, breakdown: ScoreBreakdown) -> str:
    """One-line natural-language summary anchored to evidence."""
    name = candidate.get("fullName", candidate["id"])
    matched_count = len(breakdown.matched_skills)
    must_total = len(normalize_set(job["requirements"]["mustHaveSkills"]))
    must_matched = len(set(breakdown.matched_skills) & normalize_set(job["requirements"]["mustHaveSkills"]))
    if breakdown.missing_must_have:
        gap = ", ".join(breakdown.missing_must_have)
        return (
            f"{name} matches {must_matched}/{must_total} must-haves; key gap: {gap}."
        )
    return (
        f"Strong fit: {name} covers all {must_total} must-haves "
        f"and {matched_count - must_matched} nice-to-haves."
    )
