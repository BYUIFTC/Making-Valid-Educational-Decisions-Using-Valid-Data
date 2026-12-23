#!/usr/bin/env python3
"""Download GitHub Issue attachments (images/PDFs) into images/ and generate PR/comment text."""

from __future__ import annotations

import hashlib
import html
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image
from pypdf import PdfReader

REPO_ROOT = Path(__file__).resolve().parents[2]
ALLOWED_FOLDERS = {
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
}
ALLOWED_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
FORMAT_TO_EXT = {"PNG": ".png", "JPEG": ".jpg", "GIF": ".gif", "WEBP": ".webp"}
MAX_BYTES = 30 * 1024 * 1024  # 30 MB per downloaded file
MIN_PDF_IMAGE_PX = 100        # Skip tiny icons, bullets, and divider lines

IMG_HTML_RE = re.compile(r"<img\b[^>]*?>", re.IGNORECASE)
ATTR_RE = re.compile(r"""(\w+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\((https://[^)\s]+)\)")
BARE_URL_RE = re.compile(
    r"https://(?:github\.com/user-attachments/[^\s)<>\"']+|(?:private-)?user-images\.githubusercontent\.com/[^\s)<>\"']+)"
)


def is_allowed_attachment_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        return False
    host = parsed.netloc.lower()
    if host == "github.com" and parsed.path.startswith("/user-attachments/"):
        return True
    return host in {
        "user-images.githubusercontent.com",
        "private-user-images.githubusercontent.com",
    }


def parse_issue_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    for line in body.splitlines():
        if line.startswith("### "):
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = line[4:].strip()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return {k: ("" if v == "_No response_" else v) for k, v in sections.items()}


def extract_attachments(body: str) -> list[tuple[str, str]]:
    """Return deduplicated (url, label_hint) pairs in order of appearance."""
    found: dict[str, str] = {}

    for tag in IMG_HTML_RE.findall(body):
        attrs = {
            m.group(1).lower(): html.unescape(m.group(2) or m.group(3) or "")
            for m in ATTR_RE.finditer(tag)
        }
        src = attrs.get("src", "").strip()
        if src and is_allowed_attachment_url(src):
            found.setdefault(src, attrs.get("alt", "").strip())

    for label, url in MD_LINK_RE.findall(body):
        if is_allowed_attachment_url(url):
            if url not in found or (not found[url] and label.strip()):
                found[url] = label.strip()

    for url in BARE_URL_RE.findall(body):
        found.setdefault(url, "")

    return list(found.items())


def slugify(text: str, fallback: str) -> str:
    stem = Path(text).stem
    stem = re.sub(r"[^a-zA-Z0-9]+", "-", stem).strip("-").lower()
    return stem or fallback


def folder_prefix(target_folder: str) -> str:
    m = re.fullmatch(r"images/chapter-(\d+)", target_folder)
    if m:
        return f"ch{int(m.group(1)):02d}"
    return slugify(target_folder.split("/")[-1], "asset")


def unique_path(dest_dir: Path, stem: str, ext: str, allow_overwrite: bool) -> Path:
    candidate = (dest_dir / f"{stem}{ext}").resolve()
    if not candidate.is_relative_to(dest_dir.resolve()):
        raise ValueError(f"Unsafe target path generated for {stem}{ext}")
    if allow_overwrite or not candidate.exists():
        return candidate
    counter = 2
    while True:
        candidate = (dest_dir / f"{stem}-{counter}{ext}").resolve()
        if not candidate.exists():
            return candidate
        counter += 1


def download_file(url: str) -> tuple[bytes, str]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "quarto-textbook-asset-uploader/1.0"},
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        content_disp = resp.headers.get("Content-Disposition", "")
        filename_hint = ""
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";\r\n]+)"?', content_disp, re.I)
        if m:
            filename_hint = urllib.parse.unquote(m.group(1)).strip()

        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_BYTES:
                raise ValueError("File exceeds the 30 MB limit.")
            chunks.append(chunk)
        return b"".join(chunks), filename_hint


def detect_image_ext(data: bytes) -> str | None:
    try:
        with Image.open(io.BytesIO(data)) as img:
            return FORMAT_TO_EXT.get(img.format or "")
    except Exception:
        return None


def extract_pdf_images(
    pdf_bytes: bytes,
    dest_dir: Path,
    prefix: str,
    allow_overwrite: bool,
    warnings: list[str],
) -> list[Path]:
    saved: list[Path] = []
    seen_hashes: set[str] = set()
    reader = PdfReader(io.BytesIO(pdf_bytes))

    for page_num, page in enumerate(reader.pages, start=1):
        try:
            images = list(page.images)
        except Exception as exc:
            warnings.append(f"Page {page_num}: could not read embedded images ({exc}).")
            continue

        for img_idx, img_obj in enumerate(images, start=1):
            try:
                raw = img_obj.data
                digest = hashlib.sha256(raw).hexdigest()
                if digest in seen_hashes:
                    continue
                with Image.open(io.BytesIO(raw)) as pil_img:
                    width, height = pil_img.size
                    fmt = pil_img.format or ""
                    if width < MIN_PDF_IMAGE_PX or height < MIN_PDF_IMAGE_PX:
                        continue
                    ext = FORMAT_TO_EXT.get(fmt)
                    if not ext:
                        buf = io.BytesIO()
                        pil_img.save(buf, format="PNG")
                        raw = buf.getvalue()
                        ext = ".png"
                seen_hashes.add(digest)
                stem = f"{prefix}-page{page_num:02d}-img{img_idx:02d}"
                out_path = unique_path(dest_dir, stem, ext, allow_overwrite)
                out_path.write_bytes(raw)
                saved.append(out_path)
            except Exception as exc:
                warnings.append(f"Page {page_num}, image {img_idx}: skipped ({exc}).")
    return saved


def write_outputs(out_dir: Path, values: dict[str, str]) -> None:
    gh_out = os.environ.get("GITHUB_OUTPUT")
    if not gh_out:
        return
    with open(gh_out, "a", encoding="utf-8") as fh:
        for key, val in values.items():
            clean = val.replace("\r", " ").replace("\n", " ").strip()
            fh.write(f"{key}={clean}\n")


def main() -> int:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    out_dir = Path(os.environ.get("OUT_DIR", ".asset-upload-tmp"))
    out_dir.mkdir(parents=True, exist_ok=True)
    if not event_path:
        print("Missing GITHUB_EVENT_PATH", file=sys.stderr)
        return 1

    event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    issue = event.get("issue", {})
    issue_num = issue.get("number", 0)
    body = issue.get("body") or ""

    sections = parse_issue_sections(body)
    target_folder = sections.get("Target folder", "").strip()
    custom_name = sections.get("Optional filename or prefix", "").strip()
    notes = sections.get("Instructions for Codex (plus any extra drag-and-drop files)", "").strip()
    allow_overwrite = bool(re.search(r"-\s*\[[xX]\]", sections.get("Replace existing file?", "")))

    warnings: list[str] = []
    errors: list[str] = []
    saved_files: list[Path] = []
    pdf_used = False

    if target_folder not in ALLOWED_FOLDERS:
        errors.append(
            f"Unrecognized target folder `{target_folder or '(empty)'}`. "
            "Please select one of the folders from the dropdown."
        )

    attachments = extract_attachments(body)
    if not attachments:
        errors.append(
            "No uploaded files were found in this issue. Drag and drop an image or PDF "
            "into the form and try again."
        )

    if not errors:
        dest_dir = (REPO_ROOT / target_folder).resolve()
        dest_dir.mkdir(parents=True, exist_ok=True)
        default_prefix = folder_prefix(target_folder)
        pdf_prefix = slugify(custom_name, default_prefix) if custom_name else default_prefix

        for idx, (url, label_hint) in enumerate(attachments, start=1):
            try:
                data, disp_name = download_file(url)
            except urllib.error.HTTPError as exc:
                if exc.code in {401, 403, 404}:
                    errors.append(
                        f"Could not download attachment #{idx} (HTTP {exc.code}). "
                        "If this repository is private, GitHub blocks automated downloads of "
                        "issue attachments—please upload the image directly via **Add file → Upload files** "
                        "or ask FTC for help."
                    )
                else:
                    errors.append(f"Failed to download attachment #{idx} (HTTP {exc.code}).")
                continue
            except Exception as exc:
                errors.append(f"Failed to download attachment #{idx}: {exc}")
                continue

            if data.startswith(b"%PDF"):
                pdf_used = True
                extracted = extract_pdf_images(data, dest_dir, pdf_prefix, allow_overwrite, warnings)
                if not extracted:
                    warnings.append(
                        f"PDF attachment #{idx} had no extractable raster images (>= {MIN_PDF_IMAGE_PX}px). "
                        "Diagrams built from vector shapes/text must be exported or screenshotted separately."
                    )
                saved_files.extend(extracted)
                continue

            img_ext = detect_image_ext(data)
            if not img_ext or img_ext not in ALLOWED_EXTS:
                warnings.append(f"Attachment #{idx} was skipped (unsupported format; use PNG, JPG, GIF, WebP, or PDF).")
                continue

            if custom_name and len(attachments) == 1:
                stem = slugify(custom_name, f"{default_prefix}-image-{idx:02d}")
                custom_ext = Path(custom_name).suffix.lower()
                if custom_ext in ALLOWED_EXTS and custom_ext == img_ext:
                    pass
            else:
                hint = disp_name or label_hint
                if hint and hint.lower() not in {"image", "upload", "screenshot"}:
                    base = slugify(hint, f"image-{idx:02d}")
                else:
                    base = f"image-{idx:02d}"
                prefix = pdf_prefix if custom_name else default_prefix
                stem = base if base.startswith(f"{prefix}-") else f"{prefix}-{base}"

            out_path = unique_path(dest_dir, stem, img_ext, allow_overwrite)
            out_path.write_bytes(data)
            saved_files.append(out_path)

    rel_paths = [p.relative_to(REPO_ROOT).as_posix() for p in saved_files]
    branch_name = f"assets/issue-{issue_num}"
    pr_title = f"Add uploaded assets to {target_folder} (Issue #{issue_num})"

    if rel_paths:
        file_bullets = "\n".join(f"- `{p}`" for p in rel_paths)
        rel_for_md = "\n".join(f"- `../{p}`" for p in rel_paths)
        note_block = notes or "(See issue for placement details.)"
        pdf_note = (
            "\n\n> **PDF check:** Please visually confirm these extracted images against the PDF pages—"
            "vector diagrams built from shapes/text don't always extract as single image files."
            if pdf_used
            else ""
        )
        warn_block = ("\n\n### Warnings\n" + "\n".join(f"- {w}" for w in warnings)) if warnings else ""
        err_block = ("\n\n### Errors\n" + "\n".join(f"- {e}" for e in errors)) if errors else ""

        pr_body = (
            f"Closes #{issue_num}\n\n"
            f"Added **{len(rel_paths)}** file(s) to `{target_folder}/`:\n\n"
            f"{file_bullets}{pdf_note}{warn_block}{err_block}\n\n"
            f"### Plain-English notes from submitter\n{note_block}\n"
        )
        (out_dir / "pr_body.md").write_text(pr_body, encoding="utf-8")

        codex_prompt = (
            f"These image files have already been added in branch `{branch_name}` under `{target_folder}/`:\n"
            f"{rel_for_md}\n\n"
            f"Instructions: {note_block}\n\n"
            "Requirements:\n"
            "- Follow `AGENTS.md` and do NOT modify `.github/`, `tests/`, or `styles.css`.\n"
            "- Embed each image using a relative path and descriptive alt text inside `![...](...)` "
            "(empty alt text fails CI).\n"
            "- If adding a new chapter, uncomment ONLY that chapter's line in `_quarto.yml` and start the "
            "file with `# Chapter X - Title` (no `{.unnumbered}`, no duplicate header lines below it)."
        )

        comment_lines = [
            f"Saved **{len(rel_paths)}** image file(s) into `{target_folder}/` on branch `{branch_name}`:",
            "",
            file_bullets,
        ]
        if pdf_used:
            comment_lines += [
                "",
                "**Note on PDF extraction:** Check the files in the PR against the PDF pages to make sure "
                "no vector diagrams were missed or split, and rename any `pageXX-imgXX` files if you prefer descriptive names.",
            ]
        if warnings:
            comment_lines += ["", "**Warnings:**", *[f"- {w}" for w in warnings]]
        if errors:
            comment_lines += ["", "**Errors:**", *[f"- {e}" for e in errors]]
        comment_lines += [
            "",
            "**Next step — copy this into Codex once the PR is merged (or point Codex at the PR branch):**",
            "",
            "```text",
            codex_prompt,
            "```",
        ]
        (out_dir / "issue_comment.md").write_text("\n".join(comment_lines) + "\n", encoding="utf-8")
        write_outputs(
            out_dir,
            {
                "saved_count": str(len(rel_paths)),
                "branch_name": branch_name,
                "pr_title": pr_title,
                "target_folder": target_folder,
                "failed": "false",
            },
        )
        return 0

    # Nothing saved -> write clear error comment and fail the job
    msg_lines = ["Could not create an asset PR from this issue."]
    if errors:
        msg_lines += ["", "**Errors:**", *[f"- {e}" for e in errors]]
    if warnings:
        msg_lines += ["", "**Warnings:**", *[f"- {w}" for w in warnings]]
    (out_dir / "issue_comment.md").write_text("\n".join(msg_lines) + "\n", encoding="utf-8")
    write_outputs(out_dir, {"saved_count": "0", "failed": "true"})
    return 1


if __name__ == "__main__":
    raise SystemExit(main())