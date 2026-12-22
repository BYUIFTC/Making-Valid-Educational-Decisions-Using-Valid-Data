"""Content and formatting validation tests for textbook Markdown files.

Purpose:
    Scans every active chapter and appendix listed in `_quarto.yml` BEFORE
    Quarto builds the site to catch formatting mistakes that break layout,
    navigation, math rendering, tables, or images:
      1. Chapter heading structure (exactly one `# Title` per file)
      2. Balanced Quarto callout / fenced div blocks (`:::`)
      3. Valid LaTeX math delimiters (`$$` and `$`) and balanced braces `{}`
      4. Well-formed Markdown tables/grids (separator row + consistent columns)
      5. Valid Markdown images (alt text, relative path, file exists) and links

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    the Markdown file or missing asset reported in the error message instead.

Run locally:
    pytest tests/test_markdown_content.py
"""

from __future__ import annotations

from pathlib import Path
import re
from urllib.parse import unquote
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
QUARTO_CONFIG_PATH = REPO_ROOT / "_quarto.yml"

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

# Matches standard Markdown links/images: ![alt](target) or [label](target)
MD_LINK_RE = re.compile(r"(?P<bang>!?)\[(?P<text>[^\]]*)\]\((?P<dest>[^)]*)\)")

# Matches Quarto fenced div opener (`::: {.callout-note}` or `:::: columns`)
# vs closer (`:::`). Quarto requires at least 3 colons.
DIV_OPEN_RE = re.compile(r"^\s*(:{3,})\s*\S.*$")
DIV_CLOSE_RE = re.compile(r"^\s*(:{3,})\s*$")

# Matches fenced code block boundaries (``` or ~~~)
CODE_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")

# Pandoc/Quarto inline math rule: opening `$` not followed by space,
# closing `$` not preceded by space and not immediately followed by a digit.
INLINE_MATH_RE = re.compile(
    r"(?<!\\)\$(?!\s)(?P<expr>(?:\\.|[^$\\])+?)(?<!\s)(?<!\\)\$(?!\d)"
)

# Standalone currency literals in prose (e.g., $50, $1,200.00, $1.50M)
CURRENCY_RE = re.compile(
    r"(?<!\\)\$\d[\d,]*(?:\.\d+)?[kKmMbB]?(?=(?:\s|[.,;:!?)\]\-–—]|$))"
)


def _extract_markdown_paths(entries: list) -> list[str]:
    """Flatten Quarto chapter/appendix entries (including nested parts) into file paths."""
    paths: list[str] = []
    for entry in entries:
        if isinstance(entry, str):
            paths.append(entry)
        elif isinstance(entry, dict):
            if isinstance(entry.get("part"), str) and entry["part"].endswith((".md", ".qmd")):
                paths.append(entry["part"])
            nested = entry.get("chapters", [])
            if isinstance(nested, list):
                paths.extend(_extract_markdown_paths(nested))
    return paths


def _get_active_markdown_files() -> list[Path]:
    """Return all active Markdown/Quarto files currently registered in `_quarto.yml`."""
    data = yaml.safe_load(QUARTO_CONFIG_PATH.read_text(encoding="utf-8"))
    book = data.get("book", {}) if isinstance(data, dict) else {}
    rel_paths = _extract_markdown_paths(book.get("chapters", [])) + _extract_markdown_paths(
        book.get("appendices", [])
    )
    return [REPO_ROOT / p for p in rel_paths if (REPO_ROOT / p).is_file()]


def _strip_front_matter_and_code_blocks(text: str) -> list[tuple[int, str]]:
    """Return (1-based line_number, line) pairs excluding YAML front matter and fenced code."""
    lines = text.splitlines()
    start_idx = 0

    # Skip optional YAML front matter (`---` ... `---`) at the very top of a file
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() in ("---", "..."):
                start_idx = idx + 1
                break

    result: list[tuple[int, str]] = []
    in_code_block = False
    fence_char = ""
    fence_len = 0

    for idx in range(start_idx, len(lines)):
        line = lines[idx]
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
            result.append((idx + 1, line))

    return result


def _strip_inline_code(text: str) -> str:
    """Remove inline backtick spans (`...`) so code literals don't trigger math/link checks."""
    return re.sub(r"`+[^`]*`+", "", text)


def _split_table_cells(line: str) -> list[str]:
    """Split a Markdown pipe-table row into cells while preserving escaped pipes (`\\|`)."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    return re.split(r"(?<!\\)\|", stripped)


def _is_table_separator_row(line: str) -> bool:
    """Return True if `line` is a valid Markdown table delimiter row (e.g., `| :--- | --- |`)."""
    cells = [c.strip() for c in _split_table_cells(line)]
    if not cells:
        return False
    return all(bool(re.fullmatch(r":?-{3,}:?", cell)) for cell in cells)


def _parse_link_destination(raw_dest: str) -> tuple[str, str | None]:
    """Extract target path/URL from Markdown `(...)`, rejecting empty or unencoded spaces."""
    dest = raw_dest.strip()
    if not dest:
        return "", "Empty link/image target `()`."

    # Support angle-bracketed destinations: (<path with spaces.png> "optional title")
    if dest.startswith("<"):
        end_idx = dest.find(">")
        if end_idx == -1:
            return "", f"Unclosed angle bracket in destination: `{raw_dest}`."
        return dest[1:end_idx].strip(), None

    # Strip optional quoted title at the end: `images/chart.png "Chart 1"`
    title_match = re.match(r'^(\S+)\s+(".*"|\'.*\')$', dest)
    if title_match:
        dest = title_match.group(1)

    if any(ch.isspace() for ch in dest):
        return "", (
            f"Link/image destination contains spaces (`{raw_dest}`). "
            "Use hyphens in filenames or encode spaces as `%20`."
        )

    return dest, None


def _check_balanced_braces(latex: str) -> bool:
    """Verify `{` and `}` are balanced inside a LaTeX math expression (ignoring `\\{`, `\\}`)."""
    cleaned = re.sub(r"\\[{}]", "", latex)
    depth = 0
    for ch in cleaned:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


@pytest.mark.parametrize(
    "md_path",
    _get_active_markdown_files(),
    ids=lambda p: p.relative_to(REPO_ROOT).as_posix(),
)
def test_single_top_level_heading_per_chapter(md_path: Path) -> None:
    """Every chapter/appendix must have exactly one `# Title` heading for Quarto navigation."""
    lines = _strip_front_matter_and_code_blocks(md_path.read_text(encoding="utf-8"))
    h1_lines = [(num, line) for num, line in lines if re.match(r"^#\s+\S", line)]

    assert len(h1_lines) == 1, (
        f"{md_path.relative_to(REPO_ROOT)} must have exactly one `# Title` heading "
        f"(found {len(h1_lines)}: {[f'line {n}' for n, _ in h1_lines]}). "
        "Use `##` and `###` for subsections."
    )


@pytest.mark.parametrize(
    "md_path",
    _get_active_markdown_files(),
    ids=lambda p: p.relative_to(REPO_ROOT).as_posix(),
)
def test_balanced_quarto_callouts_and_divs(md_path: Path) -> None:
    """Verify every Quarto callout/grid opener (`::: {.callout-...}`) has a matching `:::`."""
    lines = _strip_front_matter_and_code_blocks(md_path.read_text(encoding="utf-8"))
    open_stack: list[int] = []
    errors: list[str] = []

    for line_num, line in lines:
        if DIV_OPEN_RE.match(line):
            open_stack.append(line_num)
        elif DIV_CLOSE_RE.match(line):
            if not open_stack:
                errors.append(f"Line {line_num}: stray closing `:::` with no opening block.")
            else:
                open_stack.pop()

    for unclosed_line in open_stack:
        errors.append(f"Line {unclosed_line}: unclosed Quarto block (`:::`) missing closing `:::`.")

    assert not errors, (
        f"Unbalanced Quarto callout/div blocks in {md_path.relative_to(REPO_ROOT)}:\n"
        + "\n".join(f"  - {e}" for e in errors)
    )


@pytest.mark.parametrize(
    "md_path",
    _get_active_markdown_files(),
    ids=lambda p: p.relative_to(REPO_ROOT).as_posix(),
)
def test_math_formulas_are_balanced(md_path: Path) -> None:
    """Catch unclosed `$$`/`$` math delimiters, spaces inside `$ ... $`, and mismatched `{}`."""
    lines = _strip_front_matter_and_code_blocks(md_path.read_text(encoding="utf-8"))
    body = _strip_inline_code("\n".join(line for _, line in lines))
    errors: list[str] = []

    # 1. Validate display math blocks (`$$ ... $$`)
    display_markers = re.findall(r"(?<!\\)\$\$", body)
    if len(display_markers) % 2 != 0:
        errors.append(
            f"Unbalanced display math `$$` delimiters (found {len(display_markers)}; must be even)."
        )
    else:
        for match in re.finditer(r"(?<!\\)\$\$(.+?)(?<!\\)\$\$", body, flags=re.DOTALL):
            expr = match.group(1)
            if not _check_balanced_braces(expr):
                snippet = expr.strip().splitlines()[0][:60]
                errors.append(f"Unbalanced `{{}}` braces in display formula: `$$ {snippet}... $$`")

    # 2. Validate inline math (`$...$`) per paragraph after removing display math
    without_display = re.sub(r"(?<!\\)\$\$.*?(?<!\\)\$\$", "", body, flags=re.DOTALL)
    for para_idx, paragraph in enumerate(re.split(r"\n\s*\n", without_display), start=1):
        # Validate braces inside every valid Pandoc inline math span, then strip valid spans
        for match in INLINE_MATH_RE.finditer(paragraph):
            expr = match.group("expr")
            if not _check_balanced_braces(expr):
                errors.append(
                    f"Paragraph {para_idx}: unbalanced `{{}}` braces in inline formula `${expr}$`."
                )

        remainder = INLINE_MATH_RE.sub("", paragraph)
        # Strip valid currency ($50, $1.50M) and escaped dollar signs (\$)
        remainder = CURRENCY_RE.sub("", remainder)
        remainder = remainder.replace(r"\$", "")

        if "$" in remainder:
            preview = paragraph.strip().splitlines()[0][:70]
            errors.append(
                f"Paragraph {para_idx}: stray or malformed inline math `$` near `{preview}...` "
                "(check for unclosed `$` or extra spaces right inside `$ ... $`)."
            )

    assert not errors, (
        f"Math formula formatting issues in {md_path.relative_to(REPO_ROOT)}:\n"
        + "\n".join(f"  - {e}" for e in errors)
    )


@pytest.mark.parametrize(
    "md_path",
    _get_active_markdown_files(),
    ids=lambda p: p.relative_to(REPO_ROOT).as_posix(),
)
def test_markdown_tables_are_well_formed(md_path: Path) -> None:
    """Verify every Markdown pipe table has a valid separator row and consistent column counts."""
    lines = _strip_front_matter_and_code_blocks(md_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    i = 0
    while i < len(lines):
        line_num, line = lines[i]
        # Detect the start of a pipe-delimited Markdown table block
        if line.strip().startswith("|") and "|" in line.strip()[1:]:
            table_block: list[tuple[int, str]] = []
            while i < len(lines) and lines[i][1].strip().startswith("|"):
                table_block.append(lines[i])
                i += 1

            if len(table_block) < 2:
                errors.append(
                    f"Line {line_num}: table row starts with `|` but has no separator row (`| --- |`)."
                )
                continue

            header_num, header_line = table_block[0]
            sep_num, sep_line = table_block[1]
            expected_cols = len(_split_table_cells(header_line))

            if not _is_table_separator_row(sep_line):
                errors.append(
                    f"Line {sep_num}: invalid table separator row (expected `| :--- |` style dashes)."
                )
            elif len(_split_table_cells(sep_line)) != expected_cols:
                errors.append(
                    f"Line {sep_num}: separator has {len(_split_table_cells(sep_line))} column(s), "
                    f"but header on line {header_num} has {expected_cols}."
                )

            for row_num, row_line in table_block[2:]:
                actual_cols = len(_split_table_cells(row_line))
                if actual_cols != expected_cols:
                    errors.append(
                        f"Line {row_num}: table row has {actual_cols} column(s), "
                        f"expected {expected_cols} to match header on line {header_num}."
                    )
        else:
            i += 1

    assert not errors, (
        f"Malformed Markdown table(s) in {md_path.relative_to(REPO_ROOT)}:\n"
        + "\n".join(f"  - {e}" for e in errors)
    )


@pytest.mark.parametrize(
    "md_path",
    _get_active_markdown_files(),
    ids=lambda p: p.relative_to(REPO_ROOT).as_posix(),
)
def test_markdown_images_and_links_are_valid(md_path: Path) -> None:
    """Verify source images have alt text & exist, and internal links aren't empty or broken."""
    lines = _strip_front_matter_and_code_blocks(md_path.read_text(encoding="utf-8"))
    errors: list[str] = []

    for line_num, raw_line in lines:
        line = _strip_inline_code(raw_line)
        for match in MD_LINK_RE.finditer(line):
            is_image = match.group("bang") == "!"
            text = match.group("text")
            dest, dest_err = _parse_link_destination(match.group("dest"))

            if is_image and not text.strip():
                errors.append(
                    f"Line {line_num}: image `{match.group(0)}` is missing descriptive alt text."
                )

            if dest_err:
                errors.append(f"Line {line_num}: {dest_err}")
                continue

            if dest.startswith(EXTERNAL_PREFIXES):
                continue

            clean_path = unquote(dest.split("#", 1)[0].split("?", 1)[0]).strip()
            if not clean_path:
                continue

            # Reject leading `/` paths (they 404 on GitHub Pages project URLs)
            if clean_path.startswith("/"):
                errors.append(
                    f"Line {line_num}: root-relative path `{dest}` breaks on GitHub Pages; "
                    "use a relative path (e.g., `images/file.jpg` or `../images/file.jpg`)."
                )
                continue

            target = (md_path.parent / clean_path).resolve()
            if not target.is_relative_to(REPO_ROOT):
                errors.append(f"Line {line_num}: path `{dest}` points outside the repository.")
                continue

            if not target.exists():
                kind = "image" if is_image else "internal link"
                errors.append(f"Line {line_num}: broken {kind} target `{dest}` (file not found).")
            elif is_image and target.stat().st_size == 0:
                errors.append(f"Line {line_num}: image `{dest}` is an empty (0-byte) file.")

    assert not errors, (
        f"Broken images or links in {md_path.relative_to(REPO_ROOT)}:\n"
        + "\n".join(f"  - {e}" for e in errors)
    )