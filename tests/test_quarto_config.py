"""Unit tests for `_quarto.yml` (Quarto book configuration).

Purpose:
    Catches configuration mistakes (bad YAML indentation, missing chapter files,
    renamed output directory, broken stylesheet/cover paths, or disabled math
    rendering) BEFORE Quarto even tries to build the site.

IMPORTANT FOR AI AGENTS:
    Do NOT modify or weaken this test file. If a test fails, fix `_quarto.yml`
    or the missing repository file instead.

Run locally:
    pytest tests/test_quarto_config.py
"""

from __future__ import annotations

from pathlib import Path
import pytest
import yaml

# Resolve the repository root relative to this test file (`tests/` -> repo root).
REPO_ROOT = Path(__file__).resolve().parent.parent
QUARTO_CONFIG_PATH = REPO_ROOT / "_quarto.yml"


def _extract_markdown_paths(entries: list) -> list[str]:
    """Flatten Quarto chapter/appendix entries into a list of file paths.

    Supports both flat lists (`- chapters/01.md`) and grouped parts
    (`- part: "Unit 1" / chapters: [...]`) in case the book adds Parts later.
    """
    paths: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            paths.append(entry)
        elif isinstance(entry, dict):
            # Handle Quarto "part" entries (a part title plus nested chapters)
            if isinstance(entry.get("part"), str) and entry["part"].endswith((".md", ".qmd")):
                paths.append(entry["part"])
            nested = entry.get("chapters", [])
            if isinstance(nested, list):
                paths.extend(_extract_markdown_paths(nested))
    return paths


@pytest.fixture(scope="module")
def quarto_config() -> dict:
    """Load and parse `_quarto.yml` once for all tests in this module."""
    assert QUARTO_CONFIG_PATH.is_file(), "Missing `_quarto.yml` in repository root."

    raw_text = QUARTO_CONFIG_PATH.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        pytest.fail(f"`_quarto.yml` has invalid YAML syntax (check indentation): {exc}")

    assert isinstance(data, dict), "`_quarto.yml` must parse to a YAML mapping (key: value)."
    return data


def test_project_settings_match_ci_pipeline(quarto_config: dict) -> None:
    """Verify core project keys expected by GitHub Actions and `check_book.py`."""
    project = quarto_config.get("project", {})
    assert project.get("type") == "book", "`project.type` must be 'book'."
    assert project.get("output-dir") == "_book", (
        "`project.output-dir` must stay '_book' so GitHub Pages and check_book.py find it."
    )


def test_book_metadata_and_homepage(quarto_config: dict) -> None:
    """Verify title, author, and that `index.md` is the first chapter (homepage)."""
    book = quarto_config.get("book", {})
    assert book.get("title"), "`book.title` cannot be empty."
    assert book.get("author"), "`book.author` cannot be empty."

    chapters = _extract_markdown_paths(book.get("chapters", []))
    assert chapters, "`book.chapters` must list at least one file."
    assert chapters[0] == "index.md", (
        "`index.md` must be the first item under `book.chapters` so the homepage builds."
    )


def test_all_listed_chapters_and_appendices_exist(quarto_config: dict) -> None:
    """Ensure every uncommented chapter/appendix exists, is non-empty, and isn't duplicated."""
    book = quarto_config.get("book", {})
    chapter_paths = _extract_markdown_paths(book.get("chapters", []))
    appendix_paths = _extract_markdown_paths(book.get("appendices", []))
    all_paths = chapter_paths + appendix_paths

    # Catch accidental duplicate listings in `_quarto.yml`
    duplicates = [p for p in all_paths if all_paths.count(p) > 1]
    assert not duplicates, f"Duplicate entries found in `_quarto.yml`: {sorted(set(duplicates))}"

    # Verify every listed file actually exists and has content
    for rel_path in all_paths:
        full_path = REPO_ROOT / rel_path
        assert full_path.is_file(), f"Listed file in `_quarto.yml` does not exist: {rel_path}"
        assert full_path.stat().st_size > 0, f"Listed file is empty: {rel_path}"


def test_cover_image_and_stylesheet_exist(quarto_config: dict) -> None:
    """Verify the cover image and CSS stylesheet referenced by `_quarto.yml` exist."""
    book = quarto_config.get("book", {})
    cover = book.get("cover-image")
    if cover:
        cover_path = REPO_ROOT / cover
        assert cover_path.is_file(), f"Cover image not found: {cover}"
        assert cover_path.stat().st_size > 0, f"Cover image is empty: {cover}"

    html_format = quarto_config.get("format", {}).get("html", {})
    css_setting = html_format.get("css")
    assert css_setting, "`format.html.css` should point to `styles.css` for image styling."

    css_files = [css_setting] if isinstance(css_setting, str) else list(css_setting)
    for css_rel in css_files:
        css_path = REPO_ROOT / css_rel
        assert css_path.is_file(), f"Stylesheet listed in `_quarto.yml` not found: {css_rel}"
        assert css_path.stat().st_size > 0, f"Stylesheet is empty: {css_rel}"


def test_math_and_navigation_enabled(quarto_config: dict) -> None:
    """Ensure math rendering (for Chapters 3-4 formulas) and TOC remain enabled."""
    html_format = quarto_config.get("format", {}).get("html", {})
    assert html_format.get("html-math-method") in {"mathjax", "katex"}, (
        "`format.html.html-math-method` must be 'mathjax' or 'katex' so formulas render."
    )
    assert html_format.get("toc") is True, "`format.html.toc` should remain enabled."