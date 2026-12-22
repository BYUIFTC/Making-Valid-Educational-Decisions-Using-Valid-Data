# Making Valid Educational Decisions Using Valid Data

Open textbook by **R. Dean Cloward, Ph.D.**, built with **Quarto**, hosted on **GitHub Pages**, and maintained by the **BYU-Idaho Faculty Technology Center (FTC)**.

* **Professor Quick-Start Guide:** See [`docs/PROFESSOR-GUIDE.md`](docs/PROFESSOR-GUIDE.md)
* **AI Rules (for ChatGPT Codex):** See [`AGENTS.md`](AGENTS.md)

---

## Repository Layout

| Path | Purpose |
| :--- | :--- |
| `_quarto.yml` | Book title, theme, CSS, math rendering, and chapter order |
| `index.md` | Home page (Preface & Introduction) |
| `chapters/` | Individual chapter Markdown files (`01-slug.md`, `02-slug.md`, ...) |
| `images/` | All textbook graphics (auto-styled by `styles.css`) |
| `styles.css` | Shared responsive styling for images, captions, mobile tables, MathJax formulas, and printing |
| `tests/` | Automated `pytest` suite (**AI-read-only**; locked on PRs unless labeled `allow-ci-edits`) |
| `AGENTS.md` | Rules and token-saving instructions read automatically by ChatGPT Codex |
| `docs/PROFESSOR-GUIDE.md` | Non-technical editing guide for Brother Cloward |
| `.github/workflows/publish.yml` | Automated PR guardrails, testing, Quarto render, and live site deployment |
| `.github/scripts/check_book.py` | Verifies rendered HTML, images, alt text, file sizes, and internal links |

---

## SDLC Workflow

This repository follows a lightweight Software Development Life Cycle (SDLC) so non-technical authors can make safe updates with AI while FTC enforces engineering quality:

1. **Plan:** Author decides on a single focused update (one chapter edit, new chapter, or graphic update per Pull Request).
2. **Develop (AI):** Author prompts ChatGPT Codex (connected to this repo). Codex follows `AGENTS.md`, creates a branch, and updates only the needed files without touching `tests/` or `.github/`.
3. **Test (Automated CI):** Opening a Pull Request triggers **`Build & Verify Book`**, which runs four gates in order:
   1. **Protected-files guard:** Blocks PRs that modify `tests/`, `.github/scripts/`, or `.github/workflows/` unless an FTC maintainer applies the `allow-ci-edits` label.
   2. **Automated test suite (`pytest -v`):** Validates `_quarto.yml`, `check_book.py`, Markdown formatting (headings, Quarto callouts, LaTeX math, tables, images, links), `publish.yml`, `styles.css`, `index.md`, and docs.
   3. **Quarto build (`quarto render`):** Compiles the full HTML textbook into `_book/`.
   4. **Rendered book QA (`check_book.py`):** Verifies every rendered HTML page, relative image path, and internal link inside `_book/`.
4. **Review & Deploy (CD):** Author or FTC waits for the green **All checks passed** badge, does a quick scan of the **Files changed** tab to confirm only the intended section changed, and clicks **Merge**. Merging to `main` automatically deploys `_book/` to GitHub Pages (\~1–2 minutes).
5. **Maintain (FTC):** FTC manages org permissions, updates tests/workflows when needed, optimizes large images, and maintains Quarto and GitHub Actions versions.

---

## FTC Admin & Handoff Notes

### Branch Protection & `allow-ci-edits` Setup (One-Time Org Setup)

To prevent accidental direct pushes, broken merges, or AI agents weakening tests:

1. Go to **Settings → Rules → Rulesets** (or **Branches → Add branch protection rule**) for `main`.
2. Enable **Require a pull request before merging**.
3. Enable **Require status checks to pass before merging** and select **`Build & Verify Book`**.
4. Go to **Issues → Labels → New label** and create a label named **`allow-ci-edits`** (description: *FTC approval to modify protected tests or CI workflows*).
   * Content PRs and AI agents never use this label.
   * When FTC intentionally updates `tests/`, `.github/scripts/`, or `.github/workflows/`, apply `allow-ci-edits` to the PR—the workflow re-runs automatically and clears the guard....

### Managing Access

* Keep the repo under the **FTC GitHub Organization** so student turnover never breaks ownership.
* Give **Brother Cloward** `Write` (or `Maintain`) access so he can create and merge Pull Requests via Codex.
* Give **FTC staff / student leads** `Admin` or `Maintain` access.

### Running Checks Locally (FTC Maintenance)

To run the exact same checks as GitHub Actions on your machine before opening a PR:

```bash
python3 -m pip install pytest pyyaml
pytest -v
quarto render
python3 .github/scripts/check_book.py
```

### Troubleshooting Failed Builds

1. Click the **Actions** tab and open the failed **Build, Test & Publish Book** run.
2. Expand the failing step to see the exact file and line number:
   * **Block unauthorized test or CI edits on PRs:** An AI agent or content PR touched `tests/` or `.github/`. Revert those file changes (or, if intentional FTC maintenance, apply the `allow-ci-edits` label).
   * **Run automated test suite:** A `pytest` check caught a syntax, config, formula, table, callout, CSS, or broken link issue before Quarto built.
   * **Render book:** Quarto hit a Markdown or YAML compilation error.
   * **Verify rendered book (images & links):** `check_book.py` found a missing/empty image, root-relative path (`/images/...`), or dead internal link in `_book/`.

**Common fixes:**

* **Broken image:** Check filename spelling/case (GitHub is case-sensitive), avoid spaces in filenames, and confirm relative paths (`images/...` in `index.md`, `../images/...` inside `chapters/`).
* **Chapter missing from sidebar:** Confirm the `.md` file is listed (uncommented) under `chapters:` in `_quarto.yml`.
* **Formatting error:** Check for unclosed Quarto callouts (`:::`), mismatched table column counts, or unclosed LaTeX `$` / `$$` formulas.

---

### Quick 1-Line Fix for `tests/test_professor_guide.py`

Since the guide lives at `docs/PROFESSOR-GUIDE.md`, update line 26 of `tests/test_professor_guide.py` from:

```python
GUIDE_PATH = REPO_ROOT / "PROFESSOR_GUIDE.md"
```

to:

```python
GUIDE_PATH = REPO_ROOT / "docs" / "PROFESSOR-GUIDE.md"
```