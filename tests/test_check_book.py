"""Unit tests for `.github/scripts/check_book.py`.

Purpose:
    Verifies that our automated QA script accurately catches site-breaking
    issues (missing homepage, broken/empty images, root-relative paths, paths
    escaping `_book/`, and dead internal links) while allowing valid builds
    and reporting non-blocking accessibility/size warnings.

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    the underlying script or book content instead.

Run locally:
    pytest tests/test_check_book.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

# Resolve paths relative to the repository root so tests work from any directory.
REPO_ROOT = Path(__file__).resolve().parent.parent
CHECK_BOOK_PATH = REPO_ROOT / ".github" / "scripts" / "check_book.py"


def _load_check_book_module():
    """Dynamically load `.github/scripts/check_book.py`.

    Standard `import .github.scripts.check_book` fails in Python because
    `.github` starts with a dot. Loading by file path keeps imports clean and
    independent of `PYTHONPATH`.
    """
    assert CHECK_BOOK_PATH.is_file(), f"QA script not found: {CHECK_BOOK_PATH}"
    module_name = "check_book_under_test"
    spec = importlib.util.spec_from_file_location(module_name, CHECK_BOOK_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # Register in sys.modules before executing so `@dataclass` + postponed annotations resolve cleanly.
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


check_book = _load_check_book_module()


def _create_valid_book(tmp_path: Path) -> Path:
    """Helper that builds a minimal, valid mock `_book/` folder for testing."""
    book_dir = tmp_path / "_book"
    (book_dir / "images").mkdir(parents=True)
    (book_dir / "chapters").mkdir(parents=True)

    # Create a non-empty dummy image file
    (book_dir / "images" / "cover.jpg").write_bytes(b"fake-jpg-bytes")

    # Homepage linking to Chapter 1, local image, and external/anchor links
    (book_dir / "index.html").write_text(
        """
        <html><body>
          <img src="images/cover.jpg" alt="Textbook cover">
          <a href="chapters/01-intro.html#section-1">Chapter 1</a>
          <a href="https://example.com">External Link</a>
          <a href="mailto:test@example.com">Email</a>
          <a href="#top">Back to top</a>
        </body></html>
        """,
        encoding="utf-8",
    )

    # Chapter 1 referencing the image via relative path `../images/cover.jpg`
    (book_dir / "chapters" / "01-intro.html").write_text(
        """
        <html><body>
          <img src="../images/cover.jpg" alt="Cover thumbnail">
          <a href="../index.html">Home</a>
        </body></html>
        """,
        encoding="utf-8",
    )
    return book_dir


def test_valid_book_passes_without_errors_or_warnings(tmp_path: Path) -> None:
    """A clean rendered book with valid images and links should pass completely."""
    book_dir = _create_valid_book(tmp_path)

    report = check_book.validate_book(book_dir)

    assert report.passed is True
    assert report.errors == []
    assert report.warnings == []
    assert report.pages_checked == 2
    assert report.images_checked == 1


def test_missing_book_directory_fails(tmp_path: Path) -> None:
    """Missing `_book/` output folder must fail the check immediately."""
    report = check_book.validate_book(tmp_path / "does_not_exist")

    assert report.passed is False
    assert any("was not found" in err for err in report.errors)


def test_missing_homepage_index_html_fails(tmp_path: Path) -> None:
    """A build without `index.html` causes a 404 on GitHub Pages and must fail."""
    book_dir = tmp_path / "_book"
    book_dir.mkdir()
    (book_dir / "chapter1.html").write_text("<html><body>Hi</body></html>", encoding="utf-8")

    report = check_book.validate_book(book_dir)

    assert report.passed is False
    assert any("index.html" in err for err in report.errors)


def test_broken_and_empty_images_fail(tmp_path: Path) -> None:
    """Both nonexistent image files and 0-byte corrupted images must fail."""
    book_dir = _create_valid_book(tmp_path)
    (book_dir / "images" / "empty.png").write_bytes(b"")  # 0-byte image
    (book_dir / "index.html").write_text(
        """
        <html><body>
          <img src="images/missing.png" alt="Missing graphic">
          <img src="images/empty.png" alt="Empty graphic">
        </body></html>
        """,
        encoding="utf-8",
    )

    report = check_book.validate_book(book_dir)

    assert report.passed is False
    assert any("missing.png" in err for err in report.errors)
    assert any("empty.png" in err for err in report.errors)


def test_root_relative_paths_fail_for_github_pages(tmp_path: Path) -> None:
    """Leading `/` paths break on GitHub Pages project URLs and must be rejected."""
    book_dir = _create_valid_book(tmp_path)
    (book_dir / "index.html").write_text(
        """
        <html><body>
          <img src="/images/cover.jpg" alt="Root relative image">
          <a href="/chapters/01-intro.html">Root relative link</a>
        </body></html>
        """,
        encoding="utf-8",
    )

    report = check_book.validate_book(book_dir)

    assert report.passed is False
    assert len(report.errors) == 2
    assert all("Root-relative path" in err for err in report.errors)


def test_path_escaping_book_directory_fails(tmp_path: Path) -> None:
    """Paths traversing outside `_book/` must fail even if the target exists in the repo."""
    book_dir = _create_valid_book(tmp_path)
    # Create an image OUTSIDE `_book/` (simulating a repo root file not copied to `_book/`)
    (tmp_path / "outside.jpg").write_bytes(b"repo-only-image")
    (book_dir / "index.html").write_text(
        '<html><body><img src="../outside.jpg" alt="Outside image"></body></html>',
        encoding="utf-8",
    )

    report = check_book.validate_book(book_dir)

    assert report.passed is False
    assert any("resolves outside" in err for err in report.errors)


def test_broken_internal_link_fails(tmp_path: Path) -> None:
    """Links pointing to nonexistent local HTML files must fail."""
    book_dir = _create_valid_book(tmp_path)
    (book_dir / "index.html").write_text(
        '<html><body><a href="chapters/99-nonexistent.html">Ghost chapter</a></body></html>',
        encoding="utf-8",
    )

    report = check_book.validate_book(book_dir)

    assert report.passed is False
    assert any("99-nonexistent.html" in err for err in report.errors)


def test_missing_alt_text_and_large_image_warn_without_failing(tmp_path: Path) -> None:
    """Missing alt text and oversized images should produce warnings, not block merges."""
    book_dir = _create_valid_book(tmp_path)
    # Create a ~2 KB file and pass a tiny threshold (0.001 MB) so the test stays fast.
    (book_dir / "images" / "heavy.png").write_bytes(b"x" * 2048)
    (book_dir / "index.html").write_text(
        '<html><body><img src="images/heavy.png" alt=""></body></html>',
        encoding="utf-8",
    )

    report = check_book.validate_book(book_dir, max_image_mb=0.001)

    assert report.passed is True
    assert any("Missing alt text" in w for w in report.warnings)
    assert any("Large image" in w for w in report.warnings)


def test_cli_main_returns_correct_exit_codes(tmp_path: Path) -> None:
    """Verify CLI exit code is 0 on a valid book and 1 on a broken book."""
    book_dir = _create_valid_book(tmp_path)
    assert check_book.main([str(book_dir)]) == 0

    # Break the homepage and confirm non-zero exit code for GitHub Actions
    (book_dir / "index.html").unlink()
    assert check_book.main([str(book_dir)]) == 1