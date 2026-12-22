"""Unit tests for `.github/workflows/publish.yml` (CI/CD pipeline).

Purpose:
    Verifies that our GitHub Actions workflow keeps all safety guardrails intact:
      1. Valid YAML syntax
      2. Required triggers (`pull_request` with label events, `push` to `main`, `workflow_dispatch`)
      3. Least-privilege permissions (read-only by default; Pages write only on `deploy`)
      4. Protected-files PR guard blocking edits to `tests/` and `.github/` without `allow-ci-edits`
      5. Correct step order (`pytest` -> `quarto render` -> `check_book.py`)
      6. Safe deployment gating (never uploads/deploys on PRs; `deploy` requires `build-and-test`)

IMPORTANT FOR AI AGENTS:
    Do NOT modify, weaken, or delete tests in this file. If a test fails, fix
    `.github/workflows/publish.yml` instead.

Run locally:
    pytest tests/test_workflow.py
"""

from __future__ import annotations

from pathlib import Path
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW_PATH = REPO_ROOT / ".github" / "workflows" / "publish.yml"


def _get_triggers(workflow: dict) -> dict:
    """Return the `on:` trigger mapping from a GitHub Actions workflow.

    Note: PyYAML follows YAML 1.1, which parses an unquoted `on:` key as the
    boolean `True`. Supporting both `"on"` and `True` keeps this check reliable.
    """
    triggers = workflow.get("on")
    if triggers is None:
        triggers = workflow.get(True)
    assert isinstance(triggers, dict), "Workflow must define an `on:` trigger mapping."
    return triggers


def _find_step_index(steps: list[dict], predicate) -> int | None:
    """Return the index of the first workflow step matching `predicate`, or None."""
    for idx, step in enumerate(steps):
        if isinstance(step, dict) and predicate(step):
            return idx
    return None


@pytest.fixture(scope="module")
def workflow_config() -> dict:
    """Load and parse `.github/workflows/publish.yml` once for all tests in this module."""
    assert WORKFLOW_PATH.is_file(), f"Missing workflow file: {WORKFLOW_PATH}"

    raw_text = WORKFLOW_PATH.read_text(encoding="utf-8")
    try:
        data = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        pytest.fail(f"`publish.yml` has invalid YAML syntax (check indentation): {exc}")

    assert isinstance(data, dict), "`publish.yml` must parse to a YAML mapping."
    return data


def test_required_triggers_are_configured(workflow_config: dict) -> None:
    """Verify workflow runs on PRs to `main` (with label events), pushes to `main`, and manual runs."""
    triggers = _get_triggers(workflow_config)

    assert "pull_request" in triggers, "Workflow must run on `pull_request`."
    pr_trigger = triggers["pull_request"] or {}
    assert "main" in pr_trigger.get("branches", []), "`pull_request` must target `main`."

    pr_types = set(pr_trigger.get("types", []))
    required_types = {"opened", "synchronize", "reopened", "labeled", "unlabeled"}
    assert required_types.issubset(pr_types), (
        "`pull_request.types` must include label events so `allow-ci-edits` re-triggers CI "
        f"(missing: {sorted(required_types - pr_types)})."
    )

    assert "push" in triggers, "Workflow must run on `push` to `main`."
    push_trigger = triggers["push"] or {}
    assert "main" in push_trigger.get("branches", []), "`push` trigger must target `main`."

    assert "workflow_dispatch" in triggers, "Workflow must support manual `workflow_dispatch` runs."


def test_least_privilege_permissions(workflow_config: dict) -> None:
    """Top-level permissions must be read-only; only `deploy` should hold Pages write access."""
    top_perms = workflow_config.get("permissions", {})
    assert top_perms == {"contents": "read"}, (
        f"Top-level permissions must stay read-only (`contents: read`), got: {top_perms}"
    )

    jobs = workflow_config.get("jobs", {})
    build_job = jobs.get("build-and-test", {})
    assert "permissions" not in build_job or build_job["permissions"] == {"contents": "read"}, (
        "`build-and-test` must not have write permissions."
    )

    deploy_job = jobs.get("deploy", {})
    deploy_perms = deploy_job.get("permissions", {})
    assert deploy_perms.get("pages") == "write", "`deploy` job must have `pages: write`."
    assert deploy_perms.get("id-token") == "write", "`deploy` job must have `id-token: write`."


def test_protected_files_guard_runs_on_pull_requests(workflow_config: dict) -> None:
    """Verify PRs modifying `tests/`, `.github/scripts/`, or `.github/workflows/` are blocked unless labeled."""
    steps = workflow_config["jobs"]["build-and-test"]["steps"]

    guard_idx = _find_step_index(
        steps,
        lambda s: "tests/" in str(s.get("run", "")) and "allow-ci-edits" in str(s.get("env", "")),
    )
    assert guard_idx is not None, (
        "`build-and-test` must include the PR guard blocking edits to `tests/` unless `allow-ci-edits` is applied."
    )

    guard_step = steps[guard_idx]
    assert "pull_request" in str(guard_step.get("if", "")), (
        "Protected files guard should run specifically on `pull_request` events."
    )

    run_script = str(guard_step.get("run", ""))
    for protected_prefix in ("tests/", ".github/scripts/", ".github/workflows/"):
        assert protected_prefix in run_script, (
            f"Protected files guard must check `{protected_prefix}`."
        )

    # Confirm checkout fetches full history on PRs so `git diff origin/main...HEAD` works
    checkout_step = next(
        (s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@")),
        None,
    )
    assert checkout_step is not None, "Missing `actions/checkout` step."
    fetch_depth = str(checkout_step.get("with", {}).get("fetch-depth", ""))
    assert "0" in fetch_depth, (
        "`actions/checkout` must set `fetch-depth` to 0 on PRs so git diff works reliably."
    )


def test_build_and_test_step_order(workflow_config: dict) -> None:
    """Verify pipeline executes in strict order: `pytest` -> `quarto render` -> `check_book.py`."""
    steps = workflow_config["jobs"]["build-and-test"]["steps"]

    pytest_idx = _find_step_index(steps, lambda s: "pytest" in str(s.get("run", "")))
    render_idx = _find_step_index(steps, lambda s: "quarto render" in str(s.get("run", "")))
    qa_idx = _find_step_index(
        steps, lambda s: ".github/scripts/check_book.py" in str(s.get("run", ""))
    )

    assert pytest_idx is not None, "Missing `pytest` step in `build-and-test`."
    assert render_idx is not None, "Missing `quarto render` step in `build-and-test`."
    assert qa_idx is not None, "Missing `check_book.py` step in `build-and-test`."

    assert pytest_idx < render_idx, "`pytest` must run BEFORE `quarto render` for fast feedback."
    assert render_idx < qa_idx, "`check_book.py` must run AFTER `quarto render` to inspect `_book/`."


def test_deployment_is_gated_from_pull_requests(workflow_config: dict) -> None:
    """Ensure neither Pages artifact upload nor deployment can ever run on a Pull Request."""
    jobs = workflow_config.get("jobs", {})
    build_steps = jobs["build-and-test"]["steps"]

    upload_step = next(
        (s for s in build_steps if "upload-pages-artifact" in str(s.get("uses", ""))),
        None,
    )
    assert upload_step is not None, "Missing `actions/upload-pages-artifact` step."
    assert upload_step.get("with", {}).get("path") == "_book", (
        "Pages artifact must upload `_book`."
    )
    assert "!= 'pull_request'" in str(upload_step.get("if", "")), (
        "`Upload Pages artifact` must be skipped on `pull_request` events."
    )

    deploy_job = jobs.get("deploy", {})
    assert deploy_job, "Missing `deploy` job."
    assert "!= 'pull_request'" in str(deploy_job.get("if", "")), (
        "`deploy` job must never run on `pull_request` events."
    )

    needs = deploy_job.get("needs")
    needs_list = [needs] if isinstance(needs, str) else list(needs or [])
    assert "build-and-test" in needs_list, (
        "`deploy` job must depend on `needs: build-and-test`."
    )