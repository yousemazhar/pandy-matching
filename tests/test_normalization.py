from matching.skill_normalization import normalize, normalize_set


def test_aliases_case_insensitive():
    assert normalize("js") == "JavaScript"
    assert normalize("JS") == "JavaScript"
    assert normalize("JavaScript") == "JavaScript"
    assert normalize("ts") == "TypeScript"
    assert normalize("ReactJS") == "React"
    assert normalize("react") == "React"
    assert normalize("Node") == "Node.js"
    assert normalize("nodeJS") == "Node.js"


def test_strips_whitespace():
    assert normalize("  React  ") == "React"
    assert normalize("\tTypeScript\n") == "TypeScript"


def test_unknown_passes_through_stripped():
    assert normalize("  Rust  ") == "Rust"


def test_empty_inputs():
    assert normalize("") == ""
    assert normalize("   ") == ""
    assert normalize(None) == ""  # type: ignore[arg-type]


def test_normalize_set_dedups():
    s = normalize_set(["react", "React", "ReactJS", " react.js "])
    assert s == {"React"}


def test_normalize_set_handles_none_and_empty():
    assert normalize_set(None) == set()
    assert normalize_set([]) == set()
    assert normalize_set(["", "  "]) == set()


def test_multiple_aliases_collapse():
    s = normalize_set(["JS", "javascript", "TS", "typescript"])
    assert s == {"JavaScript", "TypeScript"}
