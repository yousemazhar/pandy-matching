"""Skill normalization: case-insensitive matching + alias mapping + dedup.

Canonical forms are the casing used in the source job postings (e.g. "React",
"TypeScript", "Node.js"). The alias table is keyed by lowercased + stripped
input, so any casing/spacing variant maps to the same canonical form.
"""

from __future__ import annotations

from typing import Iterable

# alias_lookup_key (lowercased, stripped) -> canonical form
_ALIASES: dict[str, str] = {
    # JavaScript / TypeScript family
    "js": "JavaScript",
    "javascript": "JavaScript",
    "ecmascript": "JavaScript",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    # React ecosystem
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "react js": "React",
    "react query": "React Query",
    "reactquery": "React Query",
    "tanstack query": "React Query",
    "react router": "React Router",
    "react-router": "React Router",
    "react hook form": "React Hook Form",
    "react-hook-form": "React Hook Form",
    "rhf": "React Hook Form",
    # Next / Vue / others
    "next": "Next.js",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "vue": "Vue",
    "vuejs": "Vue",
    "vue.js": "Vue",
    # Node
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    # Styling
    "css": "CSS",
    "css3": "CSS",
    "css modules": "CSS Modules",
    "scss": "Sass",
    "sass": "Sass",
    "tailwind": "Tailwind",
    "tailwindcss": "Tailwind",
    "tailwind css": "Tailwind",
    # Testing
    "rtl": "Testing Library",
    "react testing library": "Testing Library",
    "testing library": "Testing Library",
    "vitest": "Vitest",
    "jest": "Jest",
    "cypress": "Cypress",
    "playwright": "Playwright",
    # Tooling
    "webpack": "Webpack",
    "vite": "Vite",
    "storybook": "Storybook",
    # State / data
    "redux": "Redux Toolkit",
    "redux toolkit": "Redux Toolkit",
    "rtk": "Redux Toolkit",
    "zustand": "Zustand",
    # Concepts
    "a11y": "Accessibility",
    "accessibility": "Accessibility",
    "perf": "Performance",
    "performance": "Performance",
    "design tokens": "Design Tokens",
    "design system": "Design System",
    "data viz": "Data Visualization",
    "dataviz": "Data Visualization",
    "data visualization": "Data Visualization",
    "data visualisation": "Data Visualization",
    "d3": "D3",
    "d3.js": "D3",
    "recharts": "Recharts",
    "lighthouse": "Lighthouse",
    "code splitting": "Code Splitting",
    "url state": "URL State",
    "monorepos": "Monorepos",
    "monorepo": "Monorepos",
    "visual regression testing": "Visual Regression Testing",
    "tanstack table": "TanStack Table",
    "forms": "Forms",
    "zod": "Zod",
    "error handling": "Error Handling",
    "figma": "Figma",
}


def normalize(skill: str) -> str:
    """Normalize a single skill string to its canonical form.

    Returns "" for empty/whitespace input. Unknown skills are returned with
    their surrounding whitespace stripped but otherwise unchanged so we still
    surface them rather than silently dropping data.
    """
    if not isinstance(skill, str):
        return ""
    stripped = skill.strip()
    if not stripped:
        return ""
    key = stripped.casefold()
    if key in _ALIASES:
        return _ALIASES[key]
    return stripped


def normalize_set(skills: Iterable[str] | None) -> set[str]:
    """Normalize an iterable of skills into a deduplicated set."""
    if not skills:
        return set()
    out: set[str] = set()
    for s in skills:
        n = normalize(s)
        if n:
            out.add(n)
    return out
