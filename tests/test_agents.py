"""Unit tests for `AGENTS.md` (AI Editing Rules & Token-Optimized Guardrails).

Purpose:
    Protects the AI agent rulebook from accidental bloat or weakening of
    engineering guardrails:
      1. Exists, is non-empty, has a single `#` title, contains no raw inline HTML,
         and stays concise (under 100 lines) to conserve Codex tokens
      2. Preserves AI-Read-Only lock on `tests/`, `.github/workflows/`, and
         `.github/scripts/`, forbids weakening tests, and stays synced with the
         `allow-ci-edits` guard in `.github/workflows/publish.yml`
      3. Preserves core content, Markdown, and image rules matching our CI suite
      4. Preserves pre-PR verification commands (`pytest`, `quarto render`,
         `check_book.py`) and the 3-bullet plain-English PR summary for faculty

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    `AGENTS.md` (only when explicitly requested by FTC) instead.

Run locally:
    pytest tests/test_agents.py
"""

from __future__ import annotations

from pathlib import Path
import re
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENTS_PATH = REPO_ROOT / "AGENTS.md"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "publish.yml"

MAX_AGENTS_LINES = 100

CODE_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
DISALLOWED_HTML_RE = re.compile(
    r"<\s*/?\s*(div|span|style|center|font|img|table|tr|td|th|br|hr|script)\b[^>]*>",
    flags=re.IGNORECASE,
)


def _strip_code_blocks(text: str) -> list[tuple[int, str]]:
    """Return (1-based line_number, line) pairs excluding fenced code blocks."""
    lines = text.splitlines()
    result: list[tuple[int, str]] = []
    in_code_block = False
    fence_char = ""
    fence_len = 0

    for idx, line in enumerate(lines, start=1):
        fence_match = CODE_FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_code_block:
                in_code_block = True
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and line.strip() == marker:
                in_code_block = False
                continue

        if not in_code_block:
            result.append((idx, line))

    return result


def _strip_inline_code(text: str) -> str:
    """Remove inline backtick spans (`...`) so code literals don't trigger HTML checks."""
    return re.sub(r"`+[^`]*`+", "", text)


@pytest.fixture(scope="module")
def agents_text() -> str:
    """Load `AGENTS.md` once for all tests in this module."""
    assert AGENTS_PATH.is_file(), "Missing `AGENTS.md` in repository root."
    content = AGENTS_PATH.read_text(encoding="utf-8")
    assert content.strip(), "`AGENTS.md` cannot be empty."
    return content


def test_clean_structure_no_raw_html_and_token_budget(agents_text: str) -> None:
    """`AGENTS.md` must stay concise (<100 lines), have one `#` title, and avoid raw HTML."""
    total_lines = len(agents_text.splitlines())
    assert total_lines < MAX_AGENTS_LINES, (
        f"`AGENTS.md` is {total_lines} lines (limit: <{MAX_AGENTS_LINES}). "
        "Keep it concise so AI agents don't burn extra tokens on every prompt."
    )

    lines = _strip_code_blocks(agents_text)
    h1_lines = [(num, line) for num, line in lines if re.match(r"^#\s+\S", line)]
    assert len(h1_lines) == 1, (
        f"`AGENTS.md` must have exactly one `# Title` heading "
        f"(found {len(h1_lines)}: {[f'line {n}' for n, _ in h1_lines]})."
    )

    html_hits: list[str] = []
    for line_num, raw_line in lines:
        line = _strip_inline_code(raw_line)
        for match in DISALLOWED_HTML_RE.finditer(line):
            html_hits.append(f"Line {line_num}: `{match.group(0)}`")

    assert not html_hits, (
        "Do not use raw inline HTML in `AGENTS.md`:\n"
        + "\n".join(f"  - {hit}" for hit in html_hits)
    )


def test_ai_read_only_guardrails_stay_intact(agents_text: str) -> None:
    """Confirm `AGENTS.md` locks `tests/` and `.github/` and matches `publish.yml`'s label."""
    lower_text = agents_text.lower()

    required_paths = [
        "tests/",
        ".github/workflows/",
        ".github/scripts/",
    ]
    missing_paths = [p for p in required_paths if p not in agents_text]
    assert not missing_paths, (
        f"`AGENTS.md` must explicitly list all AI-read-only paths: missing {missing_paths}."
    )

    assert "weaken" in lower_text or "never modify" in lower_text, (
        "`AGENTS.md` must explicitly forbid modifying or weakening tests."
    )
    assert "allow-ci-edits" in agents_text, (
        "`AGENTS.md` must document the `allow-ci-edits` label required by `publish.yml`."
    )

    # Confirm the label matches `.github/workflows/publish.yml`
    assert WORKFLOW_PATH.is_file(), f"Missing workflow file: {WORKFLOW_PATH}"
    workflow_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "allow-ci-edits" in workflow_text, (
        "`allow-ci-edits` must remain configured in `.github/workflows/publish.yml`."
    )


def test_content_and_image_rules_match_ci_checks(agents_text: str) -> None:
    """Ensure core branch, Quarto, formatting, and image rules remain documented for Codex."""
    lower_text = agents_text.lower()

    required_rules = [
        (
            "No direct commits to `main`",
            "never commit directly to `main`" in lower_text
            or ("main" in lower_text and "branch" in lower_text),
        ),
        ("Register chapters in `_quarto.yml`", "_quarto.yml" in agents_text),
        ("Keep `{.unnumbered}` on `index.md`", "{.unnumbered}" in agents_text and "index.md" in agents_text),
        ("Relative image path from root (`images/`)", "images/" in agents_text),
        ("Relative image path from chapters (`../images/`)", "../images/" in agents_text),
        ("No spaces in image filenames", "no spaces" in lower_text),
        ("3 MB image size limit", "3 mb" in lower_text),
        ("No raw inline HTML (`styles.css` handles layout)", "inline html" in lower_text and "styles.css" in agents_text),
    ]

    missing = [label for label, present in required_rules if not present]
    assert not missing, (
        f"Essential content/image rules are missing from `AGENTS.md`: {missing}"
    )


def test_pre_pr_verification_and_faculty_summary_preserved(agents_text: str) -> None:
    """Confirm pre-PR check commands and the 3-bullet plain-English PR summary stay intact."""
    required_checks = [
        ("pytest command", "pytest" in agents_text),
        ("quarto render command", "quarto render" in agents_text),
        ("check_book.py command", ".github/scripts/check_book.py" in agents_text),
        ("PR summary bullet: What changed", "What changed" in agents_text),
        ("PR summary bullet: Files touched", "Files touched" in agents_text),
        ("PR summary bullet: Anything to double-check", "Anything to double-check" in agents_text),
    ]

    missing = [label for label, present in required_checks if not present]
    assert not missing, (
        f"Pre-PR verification or faculty summary instructions missing from `AGENTS.md`: {missing}"
    )