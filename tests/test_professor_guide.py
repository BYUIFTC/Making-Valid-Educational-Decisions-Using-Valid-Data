"""Unit tests for `PROFESSOR_GUIDE.md` (Faculty Quick-Start Guide).

Purpose:
    Ensures the faculty-facing guide stays accurate, clean, and synced with the
    real GitHub Actions pipeline and repository guardrails:
      1. Exists, is non-empty, and has exactly one top-level `#` heading
      2. References the exact GitHub status check name from `.github/workflows/publish.yml`
      3. Preserves core safety instructions (Files changed review, red X rule,
         locked `tests/` & `.github/` recovery prompt, and `images/` upload rules)
      4. Contains no raw inline HTML tags, empty link targets, or broken local links

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    `PROFESSOR_GUIDE.md` (or update it after an intentional CI job rename) instead.

Run locally:
    pytest tests/test_professor_guide.py
"""

from __future__ import annotations

from pathlib import Path
import re
from urllib.parse import unquote
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
GUIDE_PATH = REPO_ROOT / "docs" / "PROFESSOR-GUIDE.md"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "publish.yml"

EXTERNAL_PREFIXES = (
    "http://",
    "https://",
    "//",
    "mailto:",
    "tel:",
    "#",
    "javascript:",
    "data:",
)

CODE_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
MD_LINK_RE = re.compile(r"(?P<bang>!?)\[(?P<text>[^\]]*)\]\((?P<dest>[^)]*)\)")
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
    """Remove inline backtick spans (`...`) so code literals don't trigger HTML/link checks."""
    return re.sub(r"`+[^`]*`+", "", text)


@pytest.fixture(scope="module")
def guide_text() -> str:
    """Load `PROFESSOR_GUIDE.md` once for all tests in this module."""
    assert GUIDE_PATH.is_file(), "Missing `PROFESSOR_GUIDE.md` in repository root."
    content = GUIDE_PATH.read_text(encoding="utf-8")
    assert content.strip(), "`PROFESSOR_GUIDE.md` cannot be empty."
    return content


def test_single_top_level_heading(guide_text: str) -> None:
    """Guide must have exactly one `# Title` heading for clean GitHub rendering."""
    lines = _strip_code_blocks(guide_text)
    h1_lines = [(num, line) for num, line in lines if re.match(r"^#\s+\S", line)]

    assert len(h1_lines) == 1, (
        f"`PROFESSOR_GUIDE.md` must have exactly one `# Title` heading "
        f"(found {len(h1_lines)}: {[f'line {n}' for n, _ in h1_lines]})."
    )


def test_status_check_name_matches_publish_workflow(guide_text: str) -> None:
    """Verify the guide names the exact CI status check defined in `publish.yml`."""
    assert WORKFLOW_PATH.is_file(), f"Missing workflow file: {WORKFLOW_PATH}"
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))
    build_job = workflow.get("jobs", {}).get("build-and-test", {})
    expected_check_name = build_job.get("name")

    assert expected_check_name, "`build-and-test.name` must be defined in `publish.yml`."
    assert expected_check_name in guide_text, (
        f"`PROFESSOR_GUIDE.md` must reference the exact GitHub status check name "
        f"`{expected_check_name}` from `.github/workflows/publish.yml`."
    )


def test_core_safety_and_workflow_instructions_preserved(guide_text: str) -> None:
    """Confirm critical faculty guardrails (review, red X, locked tests, image rules) stay intact."""
    lower_text = guide_text.lower()

    required_checks = [
        ("Files changed review step", "files changed" in lower_text),
        ("Do-not-merge red X guidance", "red x" in lower_text and "do not merge" in lower_text),
        ("Protected `tests/` guardrail recovery", "tests/" in guide_text and ".github/" in guide_text),
        ("`images/` upload folder instruction", "images/" in guide_text),
        ("No spaces in image filenames rule", "no spaces" in lower_text),
        ("3 MB image size guideline", "3 mb" in lower_text),
    ]

    missing = [label for label, present in required_checks if not present]
    assert not missing, (
        "Essential faculty safety instructions are missing from `PROFESSOR_GUIDE.md`: "
        f"{missing}"
    )


def test_no_raw_html_or_broken_local_links(guide_text: str) -> None:
    """Ensure `PROFESSOR_GUIDE.md` contains no inline HTML, empty targets, or dead local links."""
    lines = _strip_code_blocks(guide_text)
    errors: list[str] = []

    for line_num, raw_line in lines:
        line = _strip_inline_code(raw_line)

        for html_match in DISALLOWED_HTML_RE.finditer(line):
            errors.append(f"Line {line_num}: raw inline HTML `{html_match.group(0)}` is not allowed.")

        for link_match in MD_LINK_RE.finditer(line):
            dest = link_match.group("dest").strip()
            if not dest:
                errors.append(f"Line {line_num}: empty link target `()` in `{link_match.group(0)}`.")
                continue

            if dest.startswith(EXTERNAL_PREFIXES):
                continue

            # Strip optional title (`path "Title"`) and URL fragment/query
            title_match = re.match(r'^(\S+)\s+(".*"|\'.*\')$', dest)
            if title_match:
                dest = title_match.group(1)

            clean_path = unquote(dest.split("#", 1)[0].split("?", 1)[0]).strip()
            if not clean_path:
                continue

            if clean_path.startswith("/"):
                errors.append(f"Line {line_num}: root-relative link `{dest}` should be relative.")
                continue

            target = (GUIDE_PATH.parent / clean_path).resolve()
            if not target.is_relative_to(REPO_ROOT) or not target.exists():
                errors.append(f"Line {line_num}: broken local link target `{dest}`.")

    assert not errors, (
        "Formatting or link issues in `PROFESSOR_GUIDE.md`:\n"
        + "\n".join(f"  - {e}" for e in errors)
    )