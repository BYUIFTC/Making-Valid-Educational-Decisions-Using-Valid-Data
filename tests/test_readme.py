"""Unit tests for `README.md` (FTC Admin, Architecture & Handoff Documentation).

Purpose:
    Keeps `README.md` accurate and synced with the repository layout and CI/CD
    pipeline:
      1. Exists, is non-empty, has a single `#` title, and contains no raw inline HTML
      2. Every local Markdown link resolves to an existing file (no empty targets)
      3. Workflow name, status check name, and `allow-ci-edits` label match `publish.yml`
      4. Core repository layout paths and local verification commands remain documented

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    `README.md` (or update it after an intentional CI/layout change) instead.

Run locally:
    pytest tests/test_readme.py
"""

from __future__ import annotations

from pathlib import Path
import re
from urllib.parse import unquote
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
README_PATH = REPO_ROOT / "README.md"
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
def readme_text() -> str:
    """Load `README.md` once for all tests in this module."""
    assert README_PATH.is_file(), "Missing `README.md` in repository root."
    content = README_PATH.read_text(encoding="utf-8")
    assert content.strip(), "`README.md` cannot be empty."
    return content


def test_single_top_level_heading_and_no_raw_html(readme_text: str) -> None:
    """README must have one `#` title and avoid raw inline HTML tags."""
    lines = _strip_code_blocks(readme_text)
    h1_lines = [(num, line) for num, line in lines if re.match(r"^#\s+\S", line)]
    assert len(h1_lines) == 1, (
        f"`README.md` must have exactly one `# Title` heading "
        f"(found {len(h1_lines)}: {[f'line {n}' for n, _ in h1_lines]})."
    )

    html_hits: list[str] = []
    for line_num, raw_line in lines:
        line = _strip_inline_code(raw_line)
        for match in DISALLOWED_HTML_RE.finditer(line):
            html_hits.append(f"Line {line_num}: `{match.group(0)}`")

    assert not html_hits, (
        "Do not use raw inline HTML in `README.md`:\n"
        + "\n".join(f"  - {hit}" for hit in html_hits)
    )


def test_all_local_links_resolve(readme_text: str) -> None:
    """Verify every relative Markdown link in `README.md` points to an existing file."""
    lines = _strip_code_blocks(readme_text)
    errors: list[str] = []

    for line_num, raw_line in lines:
        # Check links on the raw line (preserving inline-code link labels like [`AGENTS.md`](AGENTS.md))
        for match in MD_LINK_RE.finditer(raw_line):
            dest = match.group("dest").strip()
            if not dest:
                errors.append(f"Line {line_num}: empty link target `()` in `{match.group(0)}`.")
                continue

            if dest.startswith(EXTERNAL_PREFIXES):
                continue

            title_match = re.match(r'^(\S+)\s+(".*"|\'.*\')$', dest)
            if title_match:
                dest = title_match.group(1)

            clean_path = unquote(dest.split("#", 1)[0].split("?", 1)[0]).strip()
            if not clean_path:
                continue

            if clean_path.startswith("/"):
                errors.append(f"Line {line_num}: root-relative link `{dest}` should be relative.")
                continue

            target = (README_PATH.parent / clean_path).resolve()
            if not target.is_relative_to(REPO_ROOT) or not target.exists():
                errors.append(f"Line {line_num}: broken local link target `{dest}`.")

    assert not errors, (
        "Broken or empty local link(s) in `README.md`:\n"
        + "\n".join(f"  - {e}" for e in errors)
    )


def test_workflow_names_and_guard_label_match_publish_yml(readme_text: str) -> None:
    """Verify workflow name, check name, and `allow-ci-edits` label stay synced with `publish.yml`."""
    assert WORKFLOW_PATH.is_file(), f"Missing workflow file: {WORKFLOW_PATH}"
    workflow = yaml.safe_load(WORKFLOW_PATH.read_text(encoding="utf-8"))

    workflow_name = workflow.get("name")
    build_job_name = workflow.get("jobs", {}).get("build-and-test", {}).get("name")

    assert workflow_name, "`name` must be defined in `.github/workflows/publish.yml`."
    assert build_job_name, "`jobs.build-and-test.name` must be defined in `publish.yml`."

    assert workflow_name in readme_text, (
        f"`README.md` must reference the exact workflow name `{workflow_name}` from `publish.yml`."
    )
    assert build_job_name in readme_text, (
        f"`README.md` must reference the exact status check name `{build_job_name}` from `publish.yml`."
    )
    assert "allow-ci-edits" in readme_text, (
        "`README.md` must document the `allow-ci-edits` label used to protect `tests/` and `.github/`."
    )


def test_core_layout_and_local_commands_documented(readme_text: str) -> None:
    """Confirm key repo paths and local verification commands stay documented for FTC handoff."""
    required_paths = [
        "_quarto.yml",
        "index.md",
        "styles.css",
        "tests/",
        "AGENTS.md",
        "docs/PROFESSOR-GUIDE.md",
        ".github/workflows/publish.yml",
        ".github/scripts/check_book.py",
    ]
    missing_paths = [p for p in required_paths if p not in readme_text]
    assert not missing_paths, (
        f"`README.md` is missing core repository paths from its documentation: {missing_paths}"
    )

    required_commands = [
        "pytest",
        "quarto render",
        "python3 .github/scripts/check_book.py",
    ]
    missing_commands = [cmd for cmd in required_commands if cmd not in readme_text]
    assert not missing_commands, (
        f"`README.md` is missing local FTC verification command(s): {missing_commands}"
    )