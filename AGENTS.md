# AI Editing Rules (Token-Optimized)

This is a Quarto textbook hosted on GitHub Pages and maintained by the BYU-Idaho Faculty Technology Center (FTC).

## Save Tokens
- Read ONLY `_quarto.yml` and the specific file(s) needed for the request.
- Never scan unrelated chapters, `docs/`, binary files in `images/`, or `tests/` (read a test file only when diagnosing a failure).
- Keep edits minimal and diffs small. Preserve the author's tone and never rewrite untouched paragraphs.

## Protected Files (Hard Guardrails)
- **AI-Read-Only (NEVER modify):** `tests/`, `.github/workflows/`, and `.github/scripts/`. Never edit, skip, or weaken tests to make checks pass—if a test fails, fix the chapter or config file instead. CI automatically blocks any PR touching these paths unless FTC applies the `allow-ci-edits` label.
- **Do not modify unless explicitly requested:** `styles.css`, `AGENTS.md`, `docs/`, and `README.md`.

## Content & Formatting Rules
1. **Branch & Scope:** Always work on a new branch—never commit directly to `main`. Keep each PR focused on one chapter or update.
2. **Structure & Headings:** Place chapters in `chapters/##-slug.md` (lowercase, hyphenated) and list them in `_quarto.yml`. Start every file with one `# Title`, do not skip heading levels, and keep `{.unnumbered}` on all `index.md` headings.
3. **Markdown, Math & HTML:** Close every Quarto callout (`:::`), keep consistent Markdown table column counts, use balanced LaTeX math (`$...$` / `$$...$$`), match all footnote references and definitions, and use `https://` for external links. Never write raw inline HTML (`<div>`, `<style>`, `<img>`, `<br>`, etc.)—`styles.css` handles layout.
4. **Images:** Store graphics in `images/` with lowercase hyphenated names (**no spaces**) under **3 MB**. Use relative paths only (`images/file.jpg` from `index.md`, `../images/file.jpg` from `chapters/`—never `/images/...`) and always include descriptive alt text.

## Verify & Open Pull Request
1. Before creating a PR, run `pytest -v` (and `quarto render` followed by `python3 .github/scripts/check_book.py` if Quarto is installed in your environment). Fix any failures in content or config files—never modify `tests/`.
2. Open a Pull Request with a **3-bullet plain-English summary** for the professor:
    - **What changed:** Brief summary of the edit.
    - **Files touched:** List of modified/added files.
    - **Anything to double-check:** Any spot the professor should glance at before merging.