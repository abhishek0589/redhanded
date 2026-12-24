"""Run a user-supplied test command and classify the outcome.

Exit codes follow ``git bisect run`` conventions:
0 = pass, 125 = cannot test (skip), anything else 1..127 = fail.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

PASS, FAIL, SKIP, ERROR = "pass", "fail", "skip", "error"


@dataclass
class Outcome:
    status: str
    returncode: int
    tail: str

    def to_dict(self) -> dict[str, object]:
        return {"status": self.status, "returncode": self.returncode, "tail": self.tail}


def test_env() -> dict[str, str]:
    """Environment for test commands.

    Bytecode caches are disabled: the same worktree is checked out at many
    commits within seconds, and Python validates .pyc files by source mtime
    (one-second resolution) and size, so a same-size edit can silently run
    stale code from another commit.
    """
    return {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}


def render(cmd: str, worktree: Path) -> str:
    return cmd.replace("{worktree}", str(worktree))


def run_test(cmd: str, cwd: Path, timeout: int = 600) -> Outcome:
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=test_env(),
        )
    except subprocess.TimeoutExpired:
        return Outcome(ERROR, -1, f"timed out after {timeout}s")
    out = (proc.stdout + proc.stderr).strip().splitlines()
    tail = "\n".join(out[-15:])
    rc = proc.returncode
    if rc == 0:
        status = PASS
    elif rc == 125:
        status = SKIP
    elif 0 < rc < 128:
        status = FAIL
    else:
        status = ERROR
    return Outcome(status, rc, tail)


def run_repeated(cmd: str, cwd: Path, times: int, timeout: int = 600) -> list[Outcome]:
    return [run_test(cmd, cwd, timeout) for _ in range(max(times, 1))]


def stable_status(outcomes: list[Outcome]) -> str | None:
    """The single status shared by every run, or None if runs disagree (flaky)."""
    statuses = {o.status for o in outcomes}
    return statuses.pop() if len(statuses) == 1 else None
