"""Automated QA checks for the rendered Quarto book (_book/).

Runs in GitHub Actions on every Pull Request (and locally via Codex/FTC) to
catch site-breaking issues before changes are merged to `main`.

Usage:
    python3 .github/scripts/check_book.py           # checks default `_book/`
    python3 .github/scripts/check_book.py path/dir  # checks a custom folder

Exit codes:
    0 -> All required checks passed (warnings may still be printed)
    1 -> One or more site-breaking errors found (blocks PR merge)
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
import sys
from urllib.parse import unquote

# Default Quarto output folder (must match `project.output-dir` in `_quarto.yml`).
DEFAULT_BOOK_DIR = Path("_book")

# Images larger than this trigger a warning (not a build failure) to keep pages fast.
MAX_IMAGE_MB = 3.0

# URL prefixes that point outside the local `_book/` folder and are skipped here.
EXTERNAL_PREFIXES = (
    "http://",
    "https://",
    "//",          # protocol-relative external URLs
    "mailto:",
    "tel:",
    "#",           # same-page anchor links
    "javascript:",
    "data:",       # inline base64 images/URIs
)


@dataclass
class CheckReport:
    """Structured result returned by `validate_book()` for both CLI output and unit tests."""

    pages_checked: int = 0
    images_checked: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """A build passes as long as there are zero blocking errors."""
        return len(self.errors) == 0


class AssetParser(HTMLParser):
    """Lightweight HTML scanner that collects local <img> and <a> targets from a page."""

    def __init__(self) -> None:
        super().__init__()
        self.images: list[tuple[str, str]] = []  # (src, alt)
        self.links: list[str] = []               # href values

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k: (v or "") for k, v in attrs}
        if tag == "img" and "src" in attr_map:
            self.images.append((attr_map["src"], attr_map.get("alt", "")))
        elif tag == "a" and "href" in attr_map:
            self.links.append(attr_map["href"])


def is_external(url: str) -> bool:
    """Return True if `url` does not point to a local file inside `_book/`."""
    return url.strip().startswith(EXTERNAL_PREFIXES)


def strip_url_extras(url: str) -> str:
    """Remove query strings (?v=1), hash anchors (#sec-1), and URL encoding (%20)."""
    return unquote(url.split("#", 1)[0].split("?", 1)[0]).strip()


def resolve_inside_book(
    book_root: Path, html_file: Path, raw_url: str
) -> tuple[Path | None, str | None]:
    """Resolve a relative URL and ensure it stays inside `_book/`.

    Returns:
        (resolved_path, None) on valid local path, or
        (None, error_reason) if the path would break on GitHub Pages.
    """
    clean_url = strip_url_extras(raw_url)
    if not clean_url:
        return None, None

    # GitHub Pages serves project repos from `/<repo-name>/`, so leading `/` paths 404.
    if clean_url.startswith("/"):
        return None, (
            f"Root-relative path '{raw_url}' breaks on GitHub Pages; "
            "use a relative path instead."
        )

    target = (html_file.parent / clean_url).resolve()

    # Guard against `../../` paths that exist in the repo but are NOT deployed in `_book/`.
    if not target.is_relative_to(book_root):
        return None, (
            f"Path '{raw_url}' resolves outside '{book_root.name}/' "
            "and will not exist on the live site."
        )

    return target, None


def validate_book(
    book_dir: Path = DEFAULT_BOOK_DIR,
    max_image_mb: float = MAX_IMAGE_MB,
) -> CheckReport:
    """Validate all rendered HTML pages, images, and internal links inside `book_dir`."""
    report = CheckReport()
    book_root = book_dir.resolve()

    if not book_root.exists() or not book_root.is_dir():
        report.errors.append(f"Rendered book directory '{book_dir}' was not found.")
        return report

    # Confirm the textbook homepage exists; without it, the live URL returns a 404.
    if not (book_root / "index.html").is_file():
        report.errors.append(f"Missing homepage 'index.html' in '{book_dir}'.")

    # Skip Quarto's bundled Bootstrap/JS folder (`site_libs`) if it ever contains HTML.
    html_files = sorted(
        p for p in book_root.rglob("*.html") if "site_libs" not in p.relative_to(book_root).parts
    )
    if not html_files:
        report.errors.append(f"No HTML pages found in '{book_dir}'.")
        return report

    report.pages_checked = len(html_files)
    checked_images: set[Path] = set()

    for html_file in html_files:
        rel_page = html_file.relative_to(book_root).as_posix()
        parser = AssetParser()
        parser.feed(html_file.read_text(encoding="utf-8", errors="ignore"))

        # --- 1. Verify all local images ---
        for src, alt in parser.images:
            if is_external(src):
                continue

            target, path_error = resolve_inside_book(book_root, html_file, src)
            if path_error:
                report.errors.append(f"Invalid image in {rel_page}: {path_error}")
                continue
            if target is None:
                continue

            if not target.is_file() or target.stat().st_size == 0:
                report.errors.append(f"Broken or empty image in {rel_page}: {src}")
            else:
                if target not in checked_images:
                    checked_images.add(target)
                    size_mb = target.stat().st_size / (1024 * 1024)
                    if size_mb > max_image_mb:
                        report.warnings.append(
                            f"Large image ({size_mb:.1f} MB): {target.name} "
                            f"(recommended under {max_image_mb:.1f} MB)"
                        )

            # Accessibility warning: encourages descriptive alt text without blocking edits.
            if not alt.strip():
                report.warnings.append(f"Missing alt text in {rel_page}: {src}")

        # --- 2. Verify all internal links ---
        for href in parser.links:
            if is_external(href):
                continue

            target, path_error = resolve_inside_book(book_root, html_file, href)
            if path_error:
                report.errors.append(f"Invalid internal link in {rel_page}: {path_error}")
                continue
            if target is None:
                continue

            # Directory links (e.g., `chapters/`) are valid only if an `index.html` exists inside.
            exists = (target / "index.html").is_file() if target.is_dir() else target.exists()
            if not exists:
                report.errors.append(f"Broken internal link in {rel_page}: {href}")

    report.images_checked = len(checked_images)
    return report


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for GitHub Actions and local validation."""
    arg_parser = argparse.ArgumentParser(
        description="Verify rendered Quarto HTML pages, images, and internal links."
    )
    arg_parser.add_argument(
        "book_dir",
        nargs="?",
        default=str(DEFAULT_BOOK_DIR),
        help="Path to the rendered Quarto book directory (default: _book).",
    )
    args = arg_parser.parse_args(argv)

    report = validate_book(Path(args.book_dir))

    print(
        f"Checked {report.pages_checked} HTML page(s) and "
        f"{report.images_checked} unique image(s)."
    )
    for warning in report.warnings:
        print(f"WARNING: {warning}")
    for error in report.errors:
        print(f"ERROR: {error}")

    if not report.passed:
        print(f"FAILED: {len(report.errors)} issue(s) found.")
        return 1

    print("PASSED: All pages, images, and internal links verified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())