"""Find the first bad commit with ``git bisect run`` and prove it.

The proof has three parts, all recorded as evidence:
1. The repro test passes on ``good`` and fails on ``bad``, every run.
2. ``git bisect run`` names a single first bad commit.
3. The test passes on the culprit's parent and fails on the culprit, every run.

If any part fails, the result is ``unsure`` with the reason. redhanded never
guesses a culprit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from . import gitutil, runner

# Newer git quotes the term ("is the first 'bad' commit"); accept both forms.
_FIRST_BAD_RE = re.compile(r"^(?P<sha>[0-9a-f]{40}) is the first '?bad'? commit", re.M)
# `git bisect log` records the answer in a stable form across git versions,
# while the wording of `git bisect run` output has changed over time.
_BISECT_LOG_RE = re.compile(r"^# first '?bad'? commit: \[(?P<sha>[0-9a-f]{40})\]", re.M)
_SKIPPED_RE = re.compile(r"only 'skip'ped commits left to test", re.I)


@dataclass
class BisectResult:
    status: str  # "confirmed" | "unsure"
    reason: str
    good: str
    bad: str
    culprit: str | None = None
    culprit_subject: str = ""
    candidates: list[str] = field(default_factory=list)
    checks: dict[str, dict[str, object]] = field(default_factory=dict)
    steps: int = 0

    def to_dict(self) -> dict[str, object]:
        return self.__dict__.copy()


def _checkout(wt: Path, sha: str) -> None:
    gitutil.git(wt, "checkout", "--detach", "--force", "--quiet", sha)
    # Drop untracked leftovers from earlier runs (ignored build output is kept).
    gitutil.git(wt, "clean", "-fdq")


def _probe(wt: Path, sha: str, cmd: str, runs: int, timeout: int) -> tuple[str | None, list[runner.Outcome]]:
    _checkout(wt, sha)
    outcomes = runner.run_repeated(runner.render(cmd, wt), wt, runs, timeout)
    return runner.stable_status(outcomes), outcomes


def _last_line(outcomes: list[runner.Outcome]) -> str:
    lines = [line for line in (outcomes[-1].tail if outcomes else "").splitlines() if line.strip()]
    return lines[-1].strip()[:200] if lines else "(no output)"


def _record(name: str, sha: str, status: str | None, outcomes: list[runner.Outcome]) -> dict[str, object]:
    return {
        "sha": sha,
        "status": status or "flaky",
        "runs": [o.status for o in outcomes],
        "tail": outcomes[-1].tail if outcomes else "",
    }


def first_bad_commit(bisect_log: str, run_output: str) -> re.Match[str] | None:
    """The commit `git bisect` settled on, from its log or its run output."""
    return _BISECT_LOG_RE.search(bisect_log) or _FIRST_BAD_RE.search(run_output)


def find_culprit(
    repo: Path | str,
    good: str,
    bad: str,
    test_cmd: str,
    confirm_runs: int = 3,
    timeout: int = 600,
) -> BisectResult:
    repo = gitutil.repo_root(repo)
    good_sha, bad_sha = gitutil.resolve(repo, good), gitutil.resolve(repo, bad)
    result = BisectResult("unsure", "", good_sha, bad_sha)

    if not gitutil.is_ancestor(repo, good_sha, bad_sha):
        result.reason = "good is not an ancestor of bad; pick a good commit on the same history"
        return result

    with gitutil.worktree(repo, bad_sha) as wt:
        good_status, good_runs = _probe(wt, good_sha, test_cmd, confirm_runs, timeout)
        result.checks["good"] = _record("good", good_sha, good_status, good_runs)
        bad_status, bad_runs = _probe(wt, bad_sha, test_cmd, confirm_runs, timeout)
        result.checks["bad"] = _record("bad", bad_sha, bad_status, bad_runs)

        if bad_status is None or good_status is None:
            result.reason = "repro test is flaky at an endpoint; make it deterministic first"
            return result
        if bad_status != runner.FAIL:
            result.reason = f"repro test does not fail on bad (got {bad_status}); the bug is not reproduced"
            return result
        if good_status != runner.PASS:
            result.reason = (
                f"repro test does not pass on good (got {good_status}); pick an older good commit, "
                f"or check the test runs outside your checkout. Last output: {_last_line(good_runs)}"
            )
            return result

        gitutil.git(wt, "bisect", "start", bad_sha, good_sha)
        try:
            proc = gitutil.run(
                ["git", "bisect", "run", "sh", "-c", runner.render(test_cmd, wt)],
                cwd=wt,
                check=False,
                env=runner.test_env(),
            )
            log = proc.stdout + proc.stderr
            result.steps = log.count("running ")
            bisect_log = gitutil.run(["git", "bisect", "log"], cwd=wt, check=False).stdout
            if "first" in log and not first_bad_commit(bisect_log, log):
                # Last resort for unfamiliar wording: bisect leaves its answer in refs/bisect/bad.
                bad_ref = gitutil.run(["git", "rev-parse", "refs/bisect/bad"], cwd=wt, check=False).stdout.strip()
                if re.fullmatch(r"[0-9a-f]{40}", bad_ref) and re.search(r"first .?bad.? commit", log):
                    bisect_log += f"\n# first bad commit: [{bad_ref}]\n"
        finally:
            gitutil.run(["git", "bisect", "reset", "--quiet"], cwd=wt, check=False)

        match = first_bad_commit(bisect_log, log)
        if not match:
            if _SKIPPED_RE.search(log):
                result.candidates = re.findall(r"^([0-9a-f]{40})$", log, re.M)
                result.reason = "bisect ended among skipped commits; the culprit is one of the candidates"
            else:
                tail = " | ".join(line for line in log.strip().splitlines()[-3:] if line.strip())
                result.reason = f"git bisect did not name a first bad commit. Last output: {tail or '(none)'}"
            return result

        culprit = match["sha"]
        result.culprit = culprit
        result.culprit_subject = gitutil.git(repo, "log", "-1", "--format=%s", culprit)

        parent = gitutil.git(repo, "rev-parse", f"{culprit}^1")
        p_status, p_runs = _probe(wt, parent, test_cmd, confirm_runs, timeout)
        result.checks["culprit_parent"] = _record("culprit_parent", parent, p_status, p_runs)
        c_status, c_runs = _probe(wt, culprit, test_cmd, confirm_runs, timeout)
        result.checks["culprit"] = _record("culprit", culprit, c_status, c_runs)

        if p_status == runner.PASS and c_status == runner.FAIL:
            result.status = "confirmed"
            result.reason = f"passes on parent and fails on culprit in {confirm_runs}/{confirm_runs} runs each"
        else:
            result.reason = f"confirmation failed: parent={p_status or 'flaky'}, culprit={c_status or 'flaky'}"
    return result
