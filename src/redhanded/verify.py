"""The fix gate: a fix is accepted only if it flips the repro test and nothing else.

Checks, run in a throwaway worktree so the user's checkout is untouched:
1. On the base commit plus only the repro test, the repro test FAILS.
2. On the base commit plus the full fix, the repro test PASSES, every run.
3. The rest of the suite has no new failures compared with the base.
4. The fix does not edit existing tests (an agent "fixing" a bug by changing
   the tests that catch it is the most common way to fake a green build).

With ``{junit}`` in the suite command, test-level results are compared, so a
suite that already had failures on the base can still be gated fairly.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from . import gitutil, runner

_TEST_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.[^/]+$|\.(test|spec)\.[^/]+$")


def is_test_path(path: str) -> bool:
    return bool(_TEST_PATH_RE.search(path))


@dataclass
class GateResult:
    passed: bool
    reason: str
    base: str
    changed_files: list[str] = field(default_factory=list)
    test_edits: list[str] = field(default_factory=list)
    checks: dict[str, object] = field(default_factory=dict)
    newly_failing: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return self.__dict__.copy()


def working_patch(repo: Path) -> tuple[str, list[str]]:
    """Patch of all working-tree changes (untracked files included) vs HEAD,
    built with a temporary index so the user's index is not modified."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def g(*args: str) -> str:
            proc = subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, text=True)
            if proc.returncode != 0:
                raise gitutil.GitError(proc.stderr.strip())
            return proc.stdout

        g("read-tree", "HEAD")
        g("add", "-A")
        patch = g("diff", "--cached", "--binary", "HEAD")
        names = [n for n in g("diff", "--cached", "--name-only", "HEAD").splitlines() if n]
        if patch and not patch.endswith("\n"):
            patch += "\n"
    return patch, names


def junit_failures(path: Path) -> set[str] | None:
    if not path.exists():
        return None
    failed: set[str] = set()
    # The JUnit file is written locally by the user's own test runner.
    for case in ET.parse(path).getroot().iter("testcase"):  # noqa: S314
        if case.find("failure") is not None or case.find("error") is not None:
            failed.add(f"{case.get('classname', '')}::{case.get('name', '')}")
    return failed


def _run_suite(cmd: str, wt: Path, timeout: int) -> tuple[runner.Outcome, set[str] | None]:
    junit = Path(tempfile.mkdtemp(prefix="redhanded-junit-")) / "junit.xml"
    outcome = runner.run_test(runner.render(cmd, wt).replace("{junit}", str(junit)), wt, timeout)
    return outcome, (junit_failures(junit) if "{junit}" in cmd else None)


def gate(
    repo: Path | str,
    repro_test: str,
    repro_cmd: str,
    suite_cmd: str,
    confirm_runs: int = 3,
    allow_test_edits: bool = False,
    timeout: int = 1800,
) -> GateResult:
    repo = gitutil.repo_root(repo)
    base = gitutil.resolve(repo, "HEAD")
    patch, changed = working_patch(repo)
    result = GateResult(False, "", base, changed_files=changed)

    if not patch.strip():
        result.reason = "no working-tree changes to gate"
        return result
    repro_file = repo / repro_test
    if not repro_file.is_file():
        result.reason = f"repro test {repro_test} not found in the working tree"
        return result

    result.test_edits = [f for f in changed if is_test_path(f) and f != repro_test]
    if result.test_edits and not allow_test_edits:
        result.reason = "fix edits existing tests: " + ", ".join(result.test_edits)
        return result

    with gitutil.worktree(repo, base) as wt:
        # 1. Base + repro test only: the test must fail.
        target = wt / repro_test
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(repro_file.read_bytes())
        before_repro = runner.run_repeated(runner.render(repro_cmd, wt), wt, confirm_runs, timeout)
        result.checks["repro_on_base"] = [o.status for o in before_repro]
        if runner.stable_status(before_repro) != runner.FAIL:
            result.reason = "repro test does not fail on the base commit, so it does not prove the bug"
            return result
        target.unlink()

        before_suite, before_failed = _run_suite(suite_cmd, wt, timeout)
        result.checks["suite_on_base"] = before_suite.status

        # 2. Base + full fix: repro must pass.
        apply = subprocess.run(
            ["git", "apply", "--binary", "--whitespace=nowarn", "-"],
            cwd=wt,
            input=patch,
            capture_output=True,
            text=True,
        )
        if apply.returncode != 0:
            result.reason = f"fix does not apply cleanly: {apply.stderr.strip()}"
            return result
        after_repro = runner.run_repeated(runner.render(repro_cmd, wt), wt, confirm_runs, timeout)
        result.checks["repro_with_fix"] = [o.status for o in after_repro]
        if runner.stable_status(after_repro) != runner.PASS:
            result.reason = "repro test does not pass with the fix in every run"
            return result

        # 3. No new failures in the suite.
        after_suite, after_failed = _run_suite(suite_cmd, wt, timeout)
        result.checks["suite_with_fix"] = after_suite.status
        if before_failed is not None and after_failed is not None:
            result.newly_failing = sorted(after_failed - before_failed)
            if result.newly_failing:
                result.reason = f"fix breaks {len(result.newly_failing)} test(s) that passed before"
                return result
        elif before_suite.status == runner.PASS and after_suite.status != runner.PASS:
            result.reason = "suite passed on base and fails with the fix"
            result.checks["suite_tail"] = after_suite.tail
            return result
        elif before_suite.status != runner.PASS:
            result.reason = (
                "suite already fails on base; rerun with {junit} in the suite command to compare test by test"
            )
            return result

    result.passed = True
    result.reason = "repro flips fail to pass; no new suite failures; no edits to existing tests"
    return result
