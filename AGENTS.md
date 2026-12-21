# Textbook AI Editing Instructions

This repository is an open textbook published automatically as a website using **Quarto** and **GitHub Pages**.

## Project Structure
- `_quarto.yml`: Book settings and chapter order.
- `index.md`: Book preface and introduction (landing page).
- `chapters/`: Individual chapters (one Markdown file per chapter, e.g., `chapters/01-validity.md`).
- `images/`: All images and graphics referenced by chapters.
- `.github/workflows/publish.yml`: Auto-publishing workflow (**do not modify** unless explicitly asked).

## Rules for Adding or Editing Content
1. **Adding a chapter:** Create a new `.md` file inside `chapters/` using lowercase hyphenated filenames (e.g., `chapters/01-chapter-title.md`), and add its path to the `chapters:` list in `_quarto.yml`.
2. **Headings:** Start every chapter file with a single `# Chapter Title` heading, and use `##` and `###` for subsections.
3. **Images:** Place new images inside `images/` and reference them with relative paths (e.g., `![Description](../images/filename.jpg)` from inside `chapters/`, or `![Description](images/filename.jpg)` from `index.md`).
4. **Formatting:** Use clean standard Markdown, Markdown tables, and Quarto callouts (`::: {.callout-note}` ... `:::`) for case studies, examples, or reflection boxes.
5. **Voice & Accuracy:** Keep the author's tone, educational intent, and accuracy intact. Fix typos and formatting without changing core teaching concepts unless requested.
6. **Pull Requests:** Write a short, plain-English summary of what you changed so a non-technical reviewer can quickly approve and merge the Pull Request.
