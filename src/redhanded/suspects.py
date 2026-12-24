"""Rank candidate commits by how much they touch the code in the stack trace.

This is a cheap prior, not proof. ``bisect`` is the proof; the ranking is
used to (a) give the agent a head start on reading code and (b) corroborate
the bisect result. A culprit that bisect finds *and* that touches the stack
earns higher confidence than one that does not.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import gitutil
from .trace import ParsedError

_HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,(?P<len>\d+))? @@(?P<ctx>.*)$")


@dataclass
class Suspect:
    commit: gitutil.Commit
    score: float
    reasons: list[str]

    def to_dict(self) -> dict[str, object]:
        return {
            "sha": self.commit.sha,
            "date": self.commit.date,
            "subject": self.commit.subject,
            "score": round(self.score, 3),
            "reasons": self.reasons,
        }


def _frame_weights(error: ParsedError) -> dict[str, float]:
    """Innermost frames matter most: weight 1.0 for the innermost in-repo frame,
    halving for each frame further out."""
    weights: dict[str, float] = {}
    w = 1.0
    for frame in reversed(error.frames):
        if not frame.repo_path:
            continue
        weights[frame.repo_path] = max(weights.get(frame.repo_path, 0.0), w)
        w /= 2
    return weights


def _touches_function(diff: str, functions: set[str]) -> set[str]:
    hit: set[str] = set()
    for line in diff.splitlines():
        m = _HUNK_RE.match(line)
        text = m["ctx"] if m else (line[1:] if line[:1] in "+-" and not line.startswith(("+++", "---")) else "")
        for fn in functions:
            if fn and re.search(rf"\b{re.escape(fn)}\b", text):
                hit.add(fn)
    return hit


def rank(repo: Path | str, error: ParsedError, good: str, bad: str, limit: int = 10) -> list[Suspect]:
    weights = _frame_weights(error)
    funcs_by_file: dict[str, set[str]] = {}
    for frame in error.frames:
        if frame.repo_path and frame.function and frame.function != "<module>":
            funcs_by_file.setdefault(frame.repo_path, set()).add(frame.function)

    commits = gitutil.commits_between(repo, good, bad)
    suspects: list[Suspect] = []
    for idx, commit in enumerate(commits):
        score, reasons = 0.0, []
        for path in commit.files:
            if path in weights:
                score += weights[path]
                reasons.append(f"changes {path} (in stack, weight {weights[path]:.2f})")
                fns = funcs_by_file.get(path, set())
                if fns:
                    hit = _touches_function(gitutil.diff_text(repo, commit.sha, path), fns)
                    for fn in sorted(hit):
                        score += 0.5 * weights[path]
                        reasons.append(f"edits {fn}() from the stack")
        if score == 0:
            continue
        # Mild recency tie-breaker: newer commits are likelier culprits.
        score += 0.01 * (len(commits) - idx) / max(len(commits), 1)
        suspects.append(Suspect(commit, score, reasons))
    suspects.sort(key=lambda s: s.score, reverse=True)
    return suspects[:limit]
