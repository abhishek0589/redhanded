"""Public scorecard harness.

Scores redhanded on real, already-fixed regressions from open-source repos.
Only bugs fixed *after* a stated model training cutoff are scored, because a
model may have memorized older fixes. ``--cutoff`` is required for that
reason; pre-cutoff cases can be run as smoke tests but are never counted.

Case file format (JSON list), paths relative to the case file:

    {
      "id": "click-3449",
      "repo": "https://github.com/pallets/click.git",
      "issue": "https://github.com/pallets/click/issues/3449",
      "fixed_at": "2026-05-29",
      "good": "8.3.3",
      "bad": "<sha just before the fix>",
      "culprit": "<sha the maintainers' history shows introduced the bug>",
      "test_file": "cases/click-3449.py",
      "repro_source": "agent",
      "culprit_source": "the issue names the culprit PR",
      "requires": ["optional pip packages the repro needs"],
      "test": "PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider {test_file}"
    }

When ``culprit`` is a merge commit, any commit brought in by that merge
counts as right: bisect is more precise than the merge, not less.
"""

from __future__ import annotations

import datetime as dt
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import gitutil
from .bisect import find_culprit


@dataclass
class CaseResult:
    id: str
    fixed_at: str
    scored: bool
    correct: bool | None
    status: str
    found: str | None
    expected: str
    seconds: float
    note: str = ""
    culprit_source: str = ""


def load_cases(path: Path) -> list[dict[str, Any]]:
    cases = json.loads(path.read_text())
    required = {"id", "repo", "fixed_at", "good", "bad", "culprit", "test_file", "test"}
    for case in cases:
        missing = required - case.keys()
        if missing:
            raise ValueError(f"case {case.get('id', '?')} is missing {sorted(missing)}")
    return cases


def split_by_cutoff(cases: list[dict[str, Any]], cutoff: dt.date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    after = [c for c in cases if dt.date.fromisoformat(c["fixed_at"]) > cutoff]
    before = [c for c in cases if dt.date.fromisoformat(c["fixed_at"]) <= cutoff]
    return after, before


def _checkout(case: dict[str, Any], workdir: Path) -> Path:
    name = case["repo"].rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
    dest = workdir / name
    if not (dest / ".git").exists():
        workdir.mkdir(parents=True, exist_ok=True)
        gitutil.run(["git", "clone", "--quiet", case["repo"], str(dest)], cwd=workdir)
    return dest


def run_case(case: dict[str, Any], case_dir: Path, workdir: Path, scored: bool, runs: int) -> CaseResult:
    start = time.monotonic()
    repo = _checkout(case, workdir)
    test_file = (case_dir / case["test_file"]).resolve()
    cmd = case["test"].replace("{test_file}", str(test_file))
    result = find_culprit(repo, case["good"], case["bad"], cmd, confirm_runs=runs)
    expected = gitutil.resolve(repo, case["culprit"])
    correct = result.status == "confirmed" and result.culprit is not None and matches(repo, result.culprit, expected)
    return CaseResult(
        id=case["id"],
        fixed_at=case["fixed_at"],
        scored=scored,
        correct=correct,
        status=result.status,
        found=result.culprit,
        expected=expected,
        seconds=round(time.monotonic() - start, 1),
        note=result.reason,
        culprit_source=case.get("culprit_source", ""),
    )


def matches(repo: Path, found: str, expected: str) -> bool:
    """True if ``found`` is the expected culprit, or a commit that the expected
    merge commit brought in."""
    if found == expected:
        return True
    parents = gitutil.git(repo, "rev-list", "--parents", "-n", "1", expected).split()[1:]
    if len(parents) < 2:
        return False
    return gitutil.is_ancestor(repo, found, expected) and not gitutil.is_ancestor(repo, found, parents[0])


def scorecard(results: list[CaseResult], cutoff: dt.date, excluded: list[dict[str, Any]]) -> str:
    scored = [r for r in results if r.scored]
    right = sum(1 for r in scored if r.correct)
    unsure = sum(1 for r in scored if r.status == "unsure")
    wrong = len(scored) - right - unsure
    lines = [
        "# redhanded scorecard",
        "",
        f"Bugs fixed after the model cutoff ({cutoff.isoformat()}): **{len(scored)}**",
        f"Right culprit: **{right}** · Said unsure: **{unsure}** · Wrong culprit: **{wrong}**",
        "",
        'Saying unsure is a feature: a wrong culprit costs a reviewer far more time than an honest "unsure".',
        "",
        "| Case | Fixed | Result | Found | Expected | Time | Culprit source |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in results:
        verdict = "right" if r.correct else ("unsure" if r.status == "unsure" else "wrong")
        if not r.scored:
            verdict += " (smoke, not scored)"
        lines.append(
            f"| {r.id} | {r.fixed_at} | {verdict} | `{(r.found or '-')[:10]}` | `{r.expected[:10]}` "
            f"| {r.seconds}s | {r.culprit_source} |"
        )
    if excluded:
        lines += ["", "Excluded as fixed on or before the cutoff: " + ", ".join(c["id"] for c in excluded)]
    return "\n".join(lines) + "\n"


def run(cases_path: Path, cutoff: dt.date, workdir: Path, include_pre_cutoff: bool = False, runs: int = 2) -> str:
    cases = load_cases(cases_path)
    after, before = split_by_cutoff(cases, cutoff)
    results = [run_case(c, cases_path.parent, workdir, True, runs) for c in after]
    if include_pre_cutoff:
        results += [run_case(c, cases_path.parent, workdir, False, runs) for c in before]
        before_excluded: list[dict[str, Any]] = []
    else:
        before_excluded = before
    return scorecard(results, cutoff, before_excluded)
