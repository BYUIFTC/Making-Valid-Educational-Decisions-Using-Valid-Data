from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CODEOWNERS_PATH = REPO_ROOT / ".github" / "CODEOWNERS"
PUBLISH_WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "publish.yml"

EXPECTED_OWNER = "@BYUIFTC/ftc-programmers"
REQUIRED_PROTECTED_PATHS = [
    "/.github/",
    "/tests/",
    "/styles.css",
    "/.gitignore",
    "/AGENTS.md",
    "/README.md",
    "/docs/PROFESSOR-GUIDE.md",
]


def _parse_codeowners_rules() -> dict[str, list[str]]:
    """Return active CODEOWNERS rules mapped as {pattern: [owners]}."""
    text = CODEOWNERS_PATH.read_text(encoding="utf-8")
    rules: dict[str, list[str]] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        rules[parts[0]] = parts[1:]
    return rules


def test_codeowners_file_exists() -> None:
    assert CODEOWNERS_PATH.is_file(), "`.github/CODEOWNERS` is missing."


def test_codeowners_protects_required_paths() -> None:
    rules = _parse_codeowners_rules()
    for path in REQUIRED_PROTECTED_PATHS:
        assert path in rules, f"`.github/CODEOWNERS` must protect `{path}`."
        assert EXPECTED_OWNER in rules[path], (
            f"`{path}` must be owned by `{EXPECTED_OWNER}`."
        )


def test_codeowners_allows_faculty_self_service() -> None:
    rules = _parse_codeowners_rules()
    assert "*" not in rules and "/*" not in rules, (
        "Do not add a catch-all `*` rule; faculty need to self-merge chapter edits."
    )
    assert "/_quarto.yml" not in rules and "_quarto.yml" not in rules, (
        "`_quarto.yml` must stay unowned so faculty can add or reorder chapters."
    )


def test_publish_workflow_guards_codeowners() -> None:
    workflow_text = PUBLISH_WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "CODEOWNERS" in workflow_text, (
        "`.github/workflows/publish.yml` must guard `.github/CODEOWNERS`."
    )