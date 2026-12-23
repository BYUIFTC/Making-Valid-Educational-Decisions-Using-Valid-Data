"""Tests for the browser-based asset upload form, script, and GitHub Actions workflow."""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import sys
import types
import urllib.error
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ISSUE_FORM_PATH = REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / "add-images.yml"
SCRIPT_PATH = REPO_ROOT / ".github" / "scripts" / "process_issue_uploads.py"
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "process-image-upload.yml"

EXPECTED_FOLDERS = [
    "images/chapter-1",
    "images/chapter-2",
    "images/chapter-3",
    "images/chapter-4",
    "images/chapter-5",
    "images/chapter-6",
    "images/chapter-7",
    "images/appendices",
    "images/glossary",
    "images/cover",
]


def _load_yaml_if_available(path: Path):
    """Parse YAML when PyYAML is installed; otherwise return None so tests stay stdlib-only."""
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError:
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _load_upload_script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """Import process_issue_uploads.py cleanly even when Pillow/pypdf are not installed in CI."""
    if importlib.util.find_spec("PIL") is None:
        pil_pkg = types.ModuleType("PIL")
        pil_img = types.ModuleType("PIL.Image")
        pil_img.open = lambda *args, **kwargs: (_ for _ in ()).throw(  # type: ignore[attr-defined]
            AssertionError("PIL.Image.open must be mocked in stdlib-only unit tests")
        )
        pil_pkg.Image = pil_img  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "PIL", pil_pkg)
        monkeypatch.setitem(sys.modules, "PIL.Image", pil_img)

    if importlib.util.find_spec("pypdf") is None:
        pypdf_pkg = types.ModuleType("pypdf")
        pypdf_pkg.PdfReader = lambda *args, **kwargs: (_ for _ in ()).throw(  # type: ignore[attr-defined]
            AssertionError("pypdf.PdfReader must be mocked in stdlib-only unit tests")
        )
        monkeypatch.setitem(sys.modules, "pypdf", pypdf_pkg)

    spec = importlib.util.spec_from_file_location("process_issue_uploads_under_test", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _make_fake_pil(size: tuple[int, int] = (400, 300), fmt: str = "PNG"):
    class _FakeImg:
        def __init__(self, img_size: tuple[int, int], img_fmt: str) -> None:
            self.size = img_size
            self.format = img_fmt

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def save(self, buf, format: str = "PNG") -> None:
            buf.write(b"converted-png-bytes")

    class _FakeImageModule:
        @staticmethod
        def open(_stream):
            return _FakeImg(size, fmt)

    return _FakeImageModule()


def _parse_github_output(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, val = line.split("=", 1)
            values[key] = val
    return values


def _build_issue_body(
    folder: str = "images/chapter-2",
    upload: str = "",
    filename: str = "",
    notes: str = "",
    overwrite: bool = False,
) -> str:
    checkbox = (
        "- [x] Allow overwriting an existing image with the exact same filename"
        if overwrite
        else "- [ ] Allow overwriting an existing image with the exact same filename"
    )
    return (
        f"### Target folder\n\n{folder}\n\n"
        f"### Upload image or PDF\n\n{upload or '_No response_'}\n\n"
        f"### Optional filename or prefix\n\n{filename or '_No response_'}\n\n"
        f"### Instructions for Codex (plus any extra drag-and-drop files)\n\n{notes or '_No response_'}\n\n"
        f"### Replace existing file?\n\n{checkbox}\n"
    )


# ---------------------------------------------------------------------------
# 1. Issue Form (.github/ISSUE_TEMPLATE/add-images.yml)
# ---------------------------------------------------------------------------


def test_asset_upload_files_exist() -> None:
    assert ISSUE_FORM_PATH.is_file(), f"Missing {ISSUE_FORM_PATH}"
    assert SCRIPT_PATH.is_file(), f"Missing {SCRIPT_PATH}"
    assert WORKFLOW_PATH.is_file(), f"Missing {WORKFLOW_PATH}"


def test_issue_form_structure_and_folders() -> None:
    text = ISSUE_FORM_PATH.read_text(encoding="utf-8")
    data = _load_yaml_if_available(ISSUE_FORM_PATH)

    if data is not None:
        assert data.get("labels") == ["asset-upload"]
        body = data.get("body", [])
        by_id = {item["id"]: item for item in body if isinstance(item, dict) and "id" in item}
        assert by_id["target_folder"]["type"] == "dropdown"
        assert by_id["target_folder"]["attributes"]["options"] == EXPECTED_FOLDERS
        assert by_id["target_folder"]["validations"]["required"] is True
        assert by_id["upload_file"]["type"] == "upload"
        assert by_id["custom_filename"]["type"] == "input"
        assert by_id["notes"]["type"] == "textarea"
        assert by_id["overwrite"]["type"] == "checkboxes"
    else:
        assert 'labels: ["asset-upload"]' in text
        for field_id in ("target_folder", "upload_file", "custom_filename", "notes", "overwrite"):
            assert f"id: {field_id}" in text
        for folder in EXPECTED_FOLDERS:
            assert f"- {folder}" in text


def test_issue_form_folders_and_labels_match_script_and_workflow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mod = _load_upload_script(monkeypatch)
    form_text = ISSUE_FORM_PATH.read_text(encoding="utf-8")
    wf_text = WORKFLOW_PATH.read_text(encoding="utf-8")

    form_folders = set(re.findall(r"^\s*-\s*(images/[a-z0-9-]+)\s*$", form_text, re.MULTILINE))
    assert form_folders == mod.ALLOWED_FOLDERS
    assert "asset-upload" in form_text
    assert "'asset-upload'" in wf_text or '"asset-upload"' in wf_text


# ---------------------------------------------------------------------------
# 2. Workflow (.github/workflows/process-image-upload.yml)
# ---------------------------------------------------------------------------


def test_upload_workflow_triggers_permissions_and_guards() -> None:
    wf_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    data = _load_yaml_if_available(WORKFLOW_PATH)

    # Confirm least-privilege permissions and trigger safety
    assert "write-all" not in wf_text
    assert "contents: write" in wf_text
    assert "pull-requests: write" in wf_text
    assert "issues: write" in wf_text
    assert "github.event.issue.author_association" in wf_text
    for role in ("OWNER", "MEMBER", "COLLABORATOR"):
        assert role in wf_text

    # Prevent shell injection from untrusted issue text in run blocks
    assert "${{ github.event.issue.body }}" not in wf_text
    assert "${{ github.event.issue.title }}" not in wf_text

    # Confirm workflow invokes the real script and scopes PR changes to images/
    assert "python .github/scripts/process_issue_uploads.py" in wf_text
    assert "add-paths: images/" in wf_text
    assert "peter-evans/create-pull-request@" in wf_text
    assert "--body-file" in wf_text

    if data is not None:
        triggers = data.get("on", data.get(True, {}))
        assert "issues" in triggers
        assert triggers["issues"]["types"] == ["opened", "labeled"]
        assert data["permissions"] == {
            "contents": "write",
            "pull-requests": "write",
            "issues": "write",
        }


# ---------------------------------------------------------------------------
# 3. Processing Script (.github/scripts/process_issue_uploads.py)
# ---------------------------------------------------------------------------


def test_upload_script_has_valid_python_syntax() -> None:
    source = SCRIPT_PATH.read_text(encoding="utf-8")
    ast.parse(source, filename=str(SCRIPT_PATH))


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/user-attachments/assets/abc-123", True),
        ("https://github.com/user-attachments/files/123/chapter2.pdf", True),
        ("https://user-images.githubusercontent.com/12345/img.png", True),
        ("https://private-user-images.githubusercontent.com/12345/img.png", True),
        ("http://github.com/user-attachments/assets/abc-123", False),
        ("https://github.com/BYUIFTC/repo/blob/main/file.png", False),
        ("https://github.com.evil.example/user-attachments/assets/x", False),
        ("https://example.com/image.png", False),
    ],
)
def test_is_allowed_attachment_url(
    monkeypatch: pytest.MonkeyPatch,
    url: str,
    expected: bool,
) -> None:
    mod = _load_upload_script(monkeypatch)
    assert mod.is_allowed_attachment_url(url) is expected


def test_extract_attachments_deduplicates_and_filters(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_upload_script(monkeypatch)
    body = (
        '<img alt="Diagram One" src="https://github.com/user-attachments/assets/aaa-111" />\n'
        "[chapter-2.pdf](https://github.com/user-attachments/files/99/chapter-2.pdf)\n"
        "Duplicate bare link: https://github.com/user-attachments/assets/aaa-111\n"
        "Ignore me: https://example.com/not-an-attachment.png\n"
    )
    results = mod.extract_attachments(body)
    assert results == [
        ("https://github.com/user-attachments/assets/aaa-111", "Diagram One"),
        ("https://github.com/user-attachments/files/99/chapter-2.pdf", "chapter-2.pdf"),
    ]


def test_slugify_and_folder_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    mod = _load_upload_script(monkeypatch)
    assert mod.slugify("My Diagram (Final)!.PNG", "fallback") == "my-diagram-final"
    assert mod.slugify("!!!", "fallback") == "fallback"
    assert mod.folder_prefix("images/chapter-2") == "ch02"
    assert mod.folder_prefix("images/chapter-10") == "ch10"
    assert mod.folder_prefix("images/appendices") == "appendices"


def test_unique_path_handles_collisions_overwrite_and_traversal(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    mod = _load_upload_script(monkeypatch)
    dest = tmp_path / "images" / "chapter-2"
    dest.mkdir(parents=True)
    first = dest / "ch02-chart.png"
    first.write_bytes(b"existing")

    assert (
        mod.unique_path(dest, "ch02-chart", ".png", allow_overwrite=False)
        == dest / "ch02-chart-2.png"
    )
    assert mod.unique_path(dest, "ch02-chart", ".png", allow_overwrite=True) == first

    with pytest.raises(ValueError, match="Unsafe target path"):
        mod.unique_path(dest, "../../escape", ".png", allow_overwrite=False)


def test_main_saves_single_image_and_generates_codex_prompt(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    mod = _load_upload_script(monkeypatch)
    monkeypatch.setattr(mod, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(mod, "Image", _make_fake_pil(fmt="PNG"))
    monkeypatch.setattr(mod, "download_file", lambda _url: (b"fake-png-data", "uploaded.png"))

    url = "https://github.com/user-attachments/assets/abc-123"
    event_file = tmp_path / "event.json"
    event_file.write_text(
        json.dumps(
            {
                "issue": {
                    "number": 42,
                    "body": _build_issue_body(
                        folder="images/chapter-2",
                        upload=f"![Chart]({url})",
                        filename="ch02-cycle.png",
                        notes="Add under Section 2.1",
                    ),
                }
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    gh_output = tmp_path / "gh_output.txt"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))
    monkeypatch.setenv("OUT_DIR", str(out_dir))
    monkeypatch.setenv("GITHUB_OUTPUT", str(gh_output))

    assert mod.main() == 0

    saved = tmp_path / "images" / "chapter-2" / "ch02-cycle.png"
    assert saved.read_bytes() == b"fake-png-data"

    outputs = _parse_github_output(gh_output)
    assert outputs["saved_count"] == "1"
    assert outputs["failed"] == "false"
    assert outputs["branch_name"] == "assets/issue-42"

    comment = (out_dir / "issue_comment.md").read_text(encoding="utf-8")
    assert "../images/chapter-2/ch02-cycle.png" in comment
    assert "Add under Section 2.1" in comment
    assert "alt text" in comment


def test_main_fails_gracefully_without_attachments(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    mod = _load_upload_script(monkeypatch)
    monkeypatch.setattr(mod, "REPO_ROOT", tmp_path)

    event_file = tmp_path / "event.json"
    event_file.write_text(
        json.dumps({"issue": {"number": 7, "body": _build_issue_body(folder="images/chapter-2")}}),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    gh_output = tmp_path / "gh_output.txt"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))
    monkeypatch.setenv("OUT_DIR", str(out_dir))
    monkeypatch.setenv("GITHUB_OUTPUT", str(gh_output))

    assert mod.main() == 1
    assert _parse_github_output(gh_output)["saved_count"] == "0"
    assert "No uploaded files were found" in (out_dir / "issue_comment.md").read_text(
        encoding="utf-8"
    )


def test_main_reports_private_repo_http_403_hint(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    mod = _load_upload_script(monkeypatch)
    monkeypatch.setattr(mod, "REPO_ROOT", tmp_path)

    def _raise_403(url: str):
        raise urllib.error.HTTPError(url, 403, "Forbidden", hdrs=None, fp=None)  # type: ignore[arg-type]

    monkeypatch.setattr(mod, "download_file", _raise_403)
    url = "https://github.com/user-attachments/assets/secret-img"
    event_file = tmp_path / "event.json"
    event_file.write_text(
        json.dumps({"issue": {"number": 9, "body": _build_issue_body(upload=url)}}),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))
    monkeypatch.setenv("OUT_DIR", str(out_dir))
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)

    assert mod.main() == 1
    comment = (out_dir / "issue_comment.md").read_text(encoding="utf-8")
    assert "HTTP 403" in comment
    assert "Add file → Upload files" in comment


def test_extract_pdf_images_filters_small_and_duplicate_images(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    mod = _load_upload_script(monkeypatch)
    dest = tmp_path / "images" / "chapter-2"
    dest.mkdir(parents=True)

    class _ImgObj:
        def __init__(self, data: bytes) -> None:
            self.data = data

    class _FakePage:
        def __init__(self, imgs) -> None:
            self.images = imgs

    class _FakeReader:
        def __init__(self, _stream) -> None:
            self.pages = [
                _FakePage([_ImgObj(b"big-img"), _ImgObj(b"tiny-icon"), _ImgObj(b"big-img")])
            ]

    class _SizeAwareImg:
        def __init__(self, data: bytes) -> None:
            self.size = (20, 20) if data == b"tiny-icon" else (600, 400)
            self.format = "PNG"

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class _FakePIL:
        @staticmethod
        def open(stream):
            return _SizeAwareImg(stream.read())

    monkeypatch.setattr(mod, "PdfReader", _FakeReader)
    monkeypatch.setattr(mod, "Image", _FakePIL())

    warnings: list[str] = []
    saved = mod.extract_pdf_images(b"%PDF-1.4", dest, "ch02", False, warnings)
    assert [p.name for p in saved] == ["ch02-page01-img01.png"]
    assert warnings == []