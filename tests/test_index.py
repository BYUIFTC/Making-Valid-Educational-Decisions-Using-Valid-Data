"""Unit tests for `index.md` (Textbook Homepage, Preface, and Introduction).

Purpose:
    Protects homepage-specific structure and front-matter content from
    accidental regressions during future edits:
      1. Preface headings stay `{.unnumbered}` so Chapter 1 always renders as Chapter 1
      2. Every footnote reference (`[^1]`) has a matching definition (`[^1]: ...`)
      3. All external resource links use secure `https://` URLs
      4. No raw inline HTML tags (`<div>`, `<style>`, `<img>`, `<center>`, etc.)
      5. Core front-matter elements (title/author, Case Study: Emily, engagement table) remain intact

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    `index.md` instead.

Run locally:
    pytest tests/test_index.py
"""

from __future__ import annotations

from pathlib import Path
import re
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
INDEX_PATH = REPO_ROOT / "index.md"

# Matches Markdown headings (`#` through `######`)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")

# Matches fenced code block boundaries (``` or ~~~)
CODE_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

# Matches raw inline HTML layout/styling tags that belong in `styles.css` or Quarto syntax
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
    """Remove inline backtick spans (`...`) so code examples don't trigger HTML/link checks."""
    return re.sub(r"`+[^`]*`+", "", text)


@pytest.fixture(scope="module")
def index_text() -> str:
    """Load `index.md` once for all tests in this module."""
    assert INDEX_PATH.is_file(), "Missing `index.md` in repository root."
    content = INDEX_PATH.read_text(encoding="utf-8")
    assert content.strip(), "`index.md` cannot be empty."
    return content


def test_preface_headings_are_unnumbered(index_text: str) -> None:
    """All headings in `index.md` must carry `{.unnumbered}` so Chapter 1 starts at 1."""
    lines = _strip_code_blocks(index_text)
    numbered_headings: list[str] = []

    for line_num, line in lines:
        match = HEADING_RE.match(line)
        if not match:
            continue
        heading_text = match.group(2)
        if "{.unnumbered}" not in heading_text and ".unnumbered" not in heading_text:
            numbered_headings.append(f"Line {line_num}: `{line.strip()}`")

    assert not numbered_headings, (
        "All headings in `index.md` should include `{.unnumbered}` so Chapter 1 "
        "is numbered Chapter 1 (not Chapter 2):\n"
        + "\n".join(f"  - {h}" for h in numbered_headings)
    )


def test_footnotes_have_matching_references_and_definitions(index_text: str) -> None:
    """Verify every footnote reference (`[^id]`) has a definition (`[^id]:`) and vice versa."""
    body = "\n".join(_strip_inline_code(line) for _, line in _strip_code_blocks(index_text))

    defined_ids = set(re.findall(r"^\[\^([^\]]+)\]:", body, flags=re.MULTILINE))
    # Match references `[^id]` not immediately followed by `:`
    referenced_ids = set(re.findall(r"\[\^([^\]]+)\](?!:)", body))

    missing_defs = sorted(referenced_ids - defined_ids)
    unused_defs = sorted(defined_ids - referenced_ids)

    assert not missing_defs, (
        f"Footnote reference(s) missing a definition in `index.md`: {missing_defs}"
    )
    assert not unused_defs, (
        f"Orphaned footnote definition(s) never referenced in `index.md`: {unused_defs}"
    )


def test_external_links_use_https(index_text: str) -> None:
    """Ensure all external links in `index.md` use `https://` rather than insecure `http://`."""
    lines = _strip_code_blocks(index_text)
    insecure_links: list[str] = []

    for line_num, raw_line in lines:
        line = _strip_inline_code(raw_line)
        for url in re.findall(r"http://[^\s)\]>\"']+", line, flags=re.IGNORECASE):
            insecure_links.append(f"Line {line_num}: {url}")

    assert not insecure_links, (
        "Use `https://` instead of `http://` for external links in `index.md`:\n"
        + "\n".join(f"  - {link}" for link in insecure_links)
    )


def test_no_raw_inline_html_tags(index_text: str) -> None:
    """Enforce pure Quarto Markdown + `styles.css` instead of hand-written inline HTML."""
    lines = _strip_code_blocks(index_text)
    html_hits: list[str] = []

    for line_num, raw_line in lines:
        line = _strip_inline_code(raw_line)
        for match in DISALLOWED_HTML_RE.finditer(line):
            html_hits.append(f"Line {line_num}: `{match.group(0)}`")

    assert not html_hits, (
        "Do not write inline HTML in `index.md`; use Quarto Markdown and `styles.css` instead:\n"
        + "\n".join(f"  - {hit}" for hit in html_hits)
    )


def test_core_front_matter_elements_preserved(index_text: str) -> None:
    """Ensure key homepage anchors (author, Case Study: Emily, engagement table) stay intact."""
    required_snippets = [
        ("Book title", "Making Valid Educational Decisions Using Valid Data"),
        ("Author credit", "R. Dean Cloward"),
        ("Emily case study callout", "Case Study: Emily"),
        ("Emily image", "images/intro/emily.jpg"),
        ("Course engagement table (Wading)", "**Wading**"),
        ("Course engagement table (Snorkeling)", "**Snorkeling**"),
        ("Course engagement table (Scuba Diving)", "**Scuba Diving**"),
    ]

    missing = [label for label, snippet in required_snippets if snippet not in index_text]
    assert not missing, (
        "Core front-matter content appears to have been accidentally removed from `index.md`: "
        f"{missing}"
    )