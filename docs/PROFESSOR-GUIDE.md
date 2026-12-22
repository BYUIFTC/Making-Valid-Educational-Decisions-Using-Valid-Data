# Quick Guide: Updating Your Textbook with AI

You never need to write code or use a terminal. Every update follows 3 simple steps: **Ask AI → Check the Green Checkmark → Click Merge**.

---

## One-Time Setup (5 Minutes)

1. Sign into your **GitHub** account and accept the invitation to this repository.
2. Open **ChatGPT → Codex** (web or desktop app).
3. Go to **Plugins / Connectors → GitHub**, sign in, and grant access to **`Making-Valid-Educational-Decisions-Using-Valid-Data`**.

*(Need help with setup? Contact the Faculty Technology Center and we will walk through it with you.)*

---

## How to Make an Update

1. Open **ChatGPT Codex** and select the textbook repository.
2. Type what you want in plain English (see examples below).
3. When Codex finishes, click **Create PR** (Pull Request).
4. Open the Pull Request link on GitHub and wait ~1–2 minutes for the **green checkmark** (`Build & Verify Book — Passed`).
    - This automatically checks that the website builds cleanly and verifies your images, links, math formulas, tables, and callout boxes.
    - GitHub will block the **Merge** button until this check passes, so broken edits cannot accidentally go live.
5. **Quick 10-second review:** Click the **Files changed** tab near the top of the Pull Request and glance through the highlighted green/red lines to confirm Codex only changed the section you asked for.
6. Return to the **Conversation** tab and click **Merge pull request → Confirm merge**.
7. Wait ~1–2 minutes and refresh your textbook website—your changes are live!

---

## How to Upload an Image First

Before asking Codex to place a new figure or diagram in a chapter, upload the image file to GitHub:

1. In GitHub, open the **`images/`** folder.
2. Click **Add file → Upload files**, drag in your image, and click **Commit changes**.
3. Follow two quick file rules so the automated checks pass:
    - **No spaces in filenames:** Use hyphens instead (for example, `chart-1.png` instead of `Chart 1.png`).
    - **Keep images under 3 MB:** Large raw photos slow down student phones and trigger a size warning.

---

## Copy-Paste Prompt Examples

**Edit a section:**
> In `chapters/01-validity.md`, revise the "Construct Validity" section to include an example about reading fluency. Keep my tone and don't change the rest of the chapter.

**Add a new chapter:**
> Create a new chapter file `chapters/02-reliability.md` using the text below, add it to `_quarto.yml`, and format the case study in a callout box.

**Fix typos:**
> Proofread `index.md` for spelling and grammar only. Do not rewrite my sentences.

**Add an image:**
> *(Upload `chart-1.png` to the `images/` folder on GitHub first, then prompt:)*
> Add `images/chart-1.png` under the "Data Collection" heading in `chapters/01-validity.md` with descriptive alt text and a short caption.

---

## Tips & Troubleshooting

- **Name the chapter file** in your prompt (e.g., `chapters/01-validity.md`)—it's faster and keeps edits focused.
- **Make one change at a time** so the **Files changed** preview stays short and easy to review.
- **If the check shows a red X:** Do not merge! Click **Details** next to the red X, copy the error message back into Codex, and say: *"Fix this build error without changing any other sections."*
- **If the red X mentions protected `tests/` or `.github/` files:** Tell Codex: *"Revert any edits to `tests/` or `.github/` and fix the chapter file instead."* (Tests and site automation are locked so AI cannot bypass quality checks.)
- **Made a mistake after merging?** Don't worry—GitHub saves every previous version of the book. Message the Faculty Technology Center and we can restore the earlier version in seconds.