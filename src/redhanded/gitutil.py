"""Thin, explicit wrappers around the git CLI.

Everything goes through ``run`` so commands are logged the same way and
failures carry the command that caused them.
"""

from __future__ import annotations

import contextlib
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path


class GitError(RuntimeError):
    pass


def run(
    args: list[str], cwd: Path | str, check: bool = True, env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        env=env,
    )
    if check and proc.returncode != 0:
        raise GitError(f"{' '.join(args)} failed ({proc.returncode}): {proc.stderr.strip()}")
    return proc


def git(repo: Path | str, *args: str, check: bool = True) -> str:
    return run(["git", *args], cwd=repo, check=check).stdout.strip()


def repo_root(path: Path | str) -> Path:
    return Path(git(path, "rev-parse", "--show-toplevel"))


def resolve(repo: Path | str, ref: str) -> str:
    return git(repo, "rev-parse", "--verify", f"{ref}^{{commit}}")


def is_ancestor(repo: Path | str, older: str, newer: str) -> bool:
    return run(["git", "merge-base", "--is-ancestor", older, newer], cwd=repo, check=False).returncode == 0


def tracked_files(repo: Path | str) -> list[str]:
    out = git(repo, "ls-files")
    return [line for line in out.splitlines() if line]


@dataclass
class Commit:
    sha: str
    date: str
    subject: str
    files: list[str] = field(default_factory=list)

    @property
    def short(self) -> str:
        return self.sha[:10]


def commits_between(repo: Path | str, good: str, bad: str) -> list[Commit]:
    """Commits reachable from ``bad`` but not from ``good``, newest first."""
    sep = "\x1f"
    out = git(
        repo,
        "log",
        "--no-merges",
        f"--format=%x1e%H{sep}%cI{sep}%s",
        "--name-only",
        f"{good}..{bad}",
    )
    commits: list[Commit] = []
    for record in out.split("\x1e"):
        record = record.strip()
        if not record:
            continue
        header, *files = record.splitlines()
        sha, date, subject = header.split(sep, 2)
        commits.append(Commit(sha, date, subject, [f for f in files if f.strip()]))
    return commits


def diff_text(repo: Path | str, sha: str, path: str | None = None) -> str:
    args = ["show", "--format=", "-U0", sha]
    if path:
        args += ["--", path]
    return git(repo, *args, check=False)


@contextlib.contextmanager
def worktree(repo: Path | str, ref: str) -> Iterator[Path]:
    """A throwaway detached worktree, so the user's checkout is never touched."""
    tmp = Path(tempfile.mkdtemp(prefix="redhanded-wt-"))
    path = tmp / "wt"
    git(repo, "worktree", "add", "--detach", "--quiet", str(path), ref)
    try:
        yield path
    finally:
        run(["git", "worktree", "remove", "--force", str(path)], cwd=repo, check=False)
        shutil.rmtree(tmp, ignore_errors=True)
        run(["git", "worktree", "prune"], cwd=repo, check=False)
