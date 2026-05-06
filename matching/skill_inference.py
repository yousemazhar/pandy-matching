"""Implicit-skill inference from candidate text.

Given a candidate and the set of skills the job cares about, scan
`headline`, `summary`, `experience.highlights`, `projects.description`, and
`projects.tech` for any surface-form (alias) of those skills. Return a
mapping `{canonical_skill -> evidence_quote}` so the scorer can grant
partial credit and explainability can surface the quote.

This is intentionally conservative: we only look for skills the job actually
cares about (must + nice + family members), so we never bloat candidate
profiles with arbitrary keywords.
"""

from __future__ import annotations

import re
from typing import Iterable

from matching.skill_normalization import _ALIASES, normalize


def _surface_forms(canonical: str) -> list[str]:
    """All known surface forms of a canonical skill (canonical + every alias key
    that maps to it). Sorted longest-first so multi-word forms are matched
    before their substrings (avoids "react" matching inside "react query")."""
    forms = {canonical}
    for k, v in _ALIASES.items():
        if v == canonical:
            forms.add(k)
    return sorted(forms, key=lambda s: -len(s))


def _compile_pattern(forms: Iterable[str]) -> re.Pattern[str]:
    # Word-boundary match around each form, case-insensitive.
    parts = [r"\b" + re.escape(f) + r"\b" for f in forms]
    return re.compile("|".join(parts), re.IGNORECASE)


def _candidate_text_blocks(candidate: dict) -> list[tuple[str, str]]:
    """Return [(source_label, text), ...] for every text block on the profile."""
    out: list[tuple[str, str]] = []
    if candidate.get("headline"):
        out.append(("headline", candidate["headline"]))
    if candidate.get("summary"):
        out.append(("summary", candidate["summary"]))
    for exp in candidate.get("experience") or []:
        company = exp.get("company") or "experience"
        for h in exp.get("highlights") or []:
            out.append((f"experience@{company}", h))
    for prj in candidate.get("projects") or []:
        name = prj.get("name") or "project"
        if prj.get("description"):
            out.append((f"project:{name}", prj["description"]))
        techs = prj.get("tech") or []
        if techs:
            out.append((f"project:{name}.tech", ", ".join(str(t) for t in techs)))
    return out


def infer_skills(candidate: dict, target_skills: Iterable[str]) -> dict[str, str]:
    """Return {canonical_skill: evidence_quote} for skills evidenced in text.

    Skills already present in `candidate.skills[]` are NOT reported here; this
    function only surfaces *implicit* evidence. The scorer combines listed +
    inferred, with listed taking precedence.
    """
    targets = sorted({normalize(s) for s in target_skills if normalize(s)})
    if not targets:
        return {}

    listed_norm = {normalize(s) for s in (candidate.get("skills") or [])}
    blocks = _candidate_text_blocks(candidate)
    if not blocks:
        return {}

    found: dict[str, str] = {}
    for skill in targets:
        if skill in listed_norm:
            continue  # already credited as listed; no need to infer
        forms = _surface_forms(skill)
        pattern = _compile_pattern(forms)
        for source, text in blocks:
            m = pattern.search(text)
            if m:
                found[skill] = f"{source}: {text}"
                break
    return found
