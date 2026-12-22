"""Unit tests for `styles.css` (shared textbook stylesheet).

Purpose:
    Verifies that `styles.css` has valid comment/brace structure, avoids brittle
    external `@import` dependencies, and preserves core desktop, mobile-phone,
    math, table, image, and print rules.

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    `styles.css` instead.

Run locally:
    pytest tests/test_styles.py
"""

from __future__ import annotations

from pathlib import Path
import re
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
STYLES_PATH = REPO_ROOT / "styles.css"


def _strip_css_comments(css: str) -> str:
    """Remove `/* ... */` block comments from CSS text."""
    return re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)


@pytest.fixture(scope="module")
def raw_css() -> str:
    """Load `styles.css` once for all tests in this module."""
    assert STYLES_PATH.is_file(), "Missing `styles.css` in repository root."
    content = STYLES_PATH.read_text(encoding="utf-8")
    assert content.strip(), "`styles.css` cannot be empty."
    return content


def test_css_comments_and_braces_are_balanced(raw_css: str) -> None:
    """Catch unclosed `/*` comments or mismatched `{}` braces that disable styles."""
    assert raw_css.count("/*") == raw_css.count("*/"), (
        "Unbalanced CSS comment markers (`/*` vs `*/`) in `styles.css`."
    )

    clean_css = _strip_css_comments(raw_css)
    depth = 0
    for ch in clean_css:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            assert depth >= 0, "Unexpected closing `}` with no matching `{` in `styles.css`."

    assert depth == 0, f"Unclosed `{{` brace(s) in `styles.css` (unclosed count: {depth})."


def test_no_external_css_imports(raw_css: str) -> None:
    """Avoid external `@import` rules that can break offline or slow down mobile loads."""
    clean_css = _strip_css_comments(raw_css)
    assert not re.search(r"@import\b", clean_css, flags=re.IGNORECASE), (
        "Do not use `@import` in `styles.css`; keep styling self-contained."
    )


def test_core_image_and_caption_rules_present(raw_css: str) -> None:
    """Ensure responsive image rules, mobile-safe callout images, and captions remain intact."""
    clean_css = _strip_css_comments(raw_css)

    assert "main img" in clean_css, "Missing `main img` selector in `styles.css`."
    assert re.search(r"max-width\s*:\s*100%", clean_css), (
        "Images must keep `max-width: 100%` so they scale down cleanly on phone screens."
    )
    assert ".callout img" in clean_css, "Missing `.callout img` sizing rule in `styles.css`."
    assert re.search(r"min\(\s*360px\s*,\s*100%\s*\)", clean_css), (
        "`.callout img` should use `max-width: min(360px, 100%)` so images never overflow narrow phones."
    )
    assert "figcaption" in clean_css, "Missing `figcaption` styling in `styles.css`."


def test_mobile_table_math_and_print_rules_present(raw_css: str) -> None:
    """Ensure mobile scroll protection (tables & MathJax), word wrap, and print rules remain."""
    clean_css = _strip_css_comments(raw_css)

    # Mobile reading & horizontal overflow safeguards
    assert "overflow-wrap" in clean_css, (
        "Keep `overflow-wrap` on `main` so long URLs don't cause horizontal scrolling on phones."
    )
    assert re.search(r"@media\s*\(\s*max-width\s*:\s*768px\s*\)", clean_css), (
        "Missing mobile `@media (max-width: 768px)` block for phone screens."
    )
    assert "main table" in clean_css, "Missing `main table` styling in `styles.css`."
    assert "overflow-x: auto" in clean_css, (
        "Keep `overflow-x: auto` so wide tables and equations swipe horizontally on phones."
    )

    # MathJax display formula protection (Chapters 3–4)
    assert 'mjx-container[display="true"]' in clean_css, (
        'Missing `mjx-container[display="true"]` rule for mobile-safe display equations.'
    )

    # Print / Save-to-PDF safeguard
    assert "@media print" in clean_css, "Missing `@media print` block for clean PDF/print output."