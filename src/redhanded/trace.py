"""Parse production errors into frames that can be matched against a repo.

Supported inputs:
* Python tracebacks pasted as text (chained exceptions included).
* Sentry event JSON, both the ``exception.values`` shape and the
  ``entries`` shape returned by the Sentry web API.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

_FRAME_RE = re.compile(r'^\s*File "(?P<file>[^"]+)", line (?P<line>\d+)(?:, in (?P<func>.+))?\s*$')
_EXC_RE = re.compile(
    r"^(?P<type>[A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt|Warning|[A-Z]\w*))(?::\s?(?P<msg>.*))?$"
)


@dataclass
class Frame:
    file: str
    line: int
    function: str = ""
    in_app: bool | None = None
    repo_path: str | None = None  # filled in by ``map_to_repo``


@dataclass
class ParsedError:
    exc_type: str
    message: str
    frames: list[Frame] = field(default_factory=list)
    source: str = "python-traceback"

    @property
    def innermost_in_repo(self) -> Frame | None:
        for frame in reversed(self.frames):
            if frame.repo_path:
                return frame
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "exc_type": self.exc_type,
            "message": self.message,
            "source": self.source,
            "frames": [frame.__dict__ for frame in self.frames],
        }


def parse_python_traceback(text: str) -> ParsedError:
    """Parse the last traceback block in ``text``.

    With chained exceptions ("During handling of ..." / "The above exception
    was the direct cause ..."), the final block is the one that surfaced in
    production, so that is the one returned.
    """
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip().startswith("Traceback (most recent call last)")]
    if not starts:
        raise ValueError("no 'Traceback (most recent call last):' header found")
    block = lines[starts[-1] + 1 :]

    frames: list[Frame] = []
    exc_type, message = "", ""
    for line in block:
        match = _FRAME_RE.match(line)
        if match:
            frames.append(Frame(match["file"], int(match["line"]), (match["func"] or "").strip()))
            continue
        if line.startswith((" ", "\t")) or not line.strip():
            continue  # source line, caret markers, blank
        exc = _EXC_RE.match(line.strip())
        if exc:
            exc_type, message = exc["type"], (exc["msg"] or "").strip()
            break
    if not frames:
        raise ValueError("traceback has no frames")
    return ParsedError(exc_type or "UnknownError", message, frames)


def _exception_values(event: dict[str, Any]) -> list[dict[str, Any]]:
    if isinstance(event.get("exception"), dict):
        return list(event["exception"].get("values") or [])
    for entry in event.get("entries") or []:
        if entry.get("type") == "exception":
            return list((entry.get("data") or {}).get("values") or [])
    return []


def parse_sentry_event(event: dict[str, Any]) -> ParsedError:
    values = _exception_values(event)
    if not values:
        raise ValueError("Sentry event has no exception data")
    exc = values[-1]  # Sentry lists chained exceptions oldest first
    raw_frames = ((exc.get("stacktrace") or {}).get("frames")) or []
    frames = [
        Frame(
            file=f.get("filename") or f.get("absPath") or f.get("abs_path") or "",
            line=int(f.get("lineNo") or f.get("lineno") or 0),
            function=f.get("function") or "",
            in_app=f.get("inApp", f.get("in_app")),
        )
        for f in raw_frames
    ]
    if not frames:
        raise ValueError("Sentry exception has no stack frames")
    return ParsedError(exc.get("type") or "UnknownError", exc.get("value") or "", frames, source="sentry")


def map_to_repo(error: ParsedError, repo_files: list[str]) -> ParsedError:
    """Match each frame's file to a tracked repo path by longest path suffix.

    Production paths rarely match the repo layout (``/app/src/...``,
    ``site-packages/...``), so we compare path components from the end and
    keep the tracked file that shares the longest suffix (at least the
    filename plus one directory when the filename is ambiguous).
    """
    by_name: dict[str, list[PurePosixPath]] = {}
    for f in repo_files:
        p = PurePosixPath(f)
        by_name.setdefault(p.name, []).append(p)

    for frame in error.frames:
        parts = PurePosixPath(frame.file.replace("\\", "/")).parts
        if not parts:
            continue
        candidates = by_name.get(parts[-1], [])
        best, best_len = None, 0
        for cand in candidates:
            n = 0
            for a, b in zip(reversed(cand.parts), reversed(parts), strict=False):
                if a != b:
                    break
                n += 1
            if n > best_len:
                best, best_len = cand, n
        required = 1 if len(candidates) == 1 else 2
        if best is not None and best_len >= required:
            frame.repo_path = str(best)
    return error
