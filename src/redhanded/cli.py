"""Command line interface. Each subcommand proves one thing and records it."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import __version__, bench, gitutil, report, sentry, suspects, verify
from .bisect import find_culprit
from .trace import ParsedError, map_to_repo, parse_python_traceback, parse_sentry_event


def _load_error(args: argparse.Namespace, repo: Path) -> ParsedError:
    if args.sentry_url:
        error = parse_sentry_event(sentry.latest_event(args.sentry_url))
    elif args.sentry_event:
        error = parse_sentry_event(json.loads(Path(args.sentry_event).read_text()))
    else:
        text = sys.stdin.read() if args.trace == "-" else Path(args.trace).read_text()
        error = parse_python_traceback(text)
    return map_to_repo(error, gitutil.tracked_files(repo))


def cmd_suspects(args: argparse.Namespace) -> int:
    repo = gitutil.repo_root(args.repo)
    error = _load_error(args, repo)
    ranked = suspects.rank(repo, error, args.good, args.bad, limit=args.limit)
    report.save(repo, "error", error.to_dict())
    report.save(repo, "suspects", [s.to_dict() for s in ranked])
    if args.json:
        print(json.dumps({"error": error.to_dict(), "suspects": [s.to_dict() for s in ranked]}, indent=2))
        return 0
    inner = error.innermost_in_repo
    print(f"{error.exc_type}: {error.message}")
    print(
        f"innermost repo frame: {inner.repo_path}:{inner.line} in {inner.function}"
        if inner
        else "no frame matched this repo"
    )
    if not ranked:
        print("no commit in range touches the stack; bisect is still the proof")
    for i, s in enumerate(ranked, 1):
        print(f"{i}. {s.commit.short} {s.commit.subject}  [score {s.score:.2f}]")
        for reason in s.reasons:
            print(f"     - {reason}")
    return 0


def cmd_bisect(args: argparse.Namespace) -> int:
    repo = gitutil.repo_root(args.repo)
    result = find_culprit(repo, args.good, args.bad, args.test, confirm_runs=args.runs, timeout=args.timeout)
    report.save(repo, "bisect", result.to_dict())
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    elif result.status == "confirmed":
        print(f"culprit: {result.culprit[:12]} {result.culprit_subject}")
        print(f"proof: {result.reason}")
    else:
        print(f"unsure: {result.reason}")
        for c in result.candidates:
            print(f"  candidate {c[:12]}")
    return 0 if result.status == "confirmed" else 2


def cmd_verify(args: argparse.Namespace) -> int:
    repo = gitutil.repo_root(args.repo)
    result = verify.gate(
        repo,
        args.repro_test,
        args.repro,
        args.suite,
        confirm_runs=args.runs,
        allow_test_edits=args.allow_test_edits,
        timeout=args.timeout,
    )
    report.save(repo, "gate", result.to_dict())
    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
    else:
        print(("PASS: " if result.passed else "FAIL: ") + result.reason)
        for t in result.newly_failing:
            print(f"  newly failing: {t}")
    return 0 if result.passed else 3


def cmd_report(args: argparse.Namespace) -> int:
    repo = gitutil.repo_root(args.repo)
    md = report.render_markdown(report.load(repo))
    if args.out:
        Path(args.out).write_text(md)
        print(f"wrote {args.out}")
    else:
        print(md, end="")
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    cutoff = dt.date.fromisoformat(args.cutoff)
    md = bench.run(Path(args.cases), cutoff, Path(args.workdir), args.include_pre_cutoff, args.runs)
    if args.out:
        Path(args.out).write_text(md)
    print(md, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="redhanded", description=__doc__)
    p.add_argument("--version", action="version", version=f"redhanded {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--repo", default=".", help="path inside the git repo (default: .)")
        sp.add_argument("--json", action="store_true", help="machine-readable output for agents")

    s = sub.add_parser("suspects", help="rank commits that touch the code in a stack trace")
    common(s)
    src = s.add_mutually_exclusive_group(required=True)
    src.add_argument("--trace", help="file with a Python traceback, or - for stdin")
    src.add_argument("--sentry-event", help="file with Sentry event JSON")
    src.add_argument("--sentry-url", help="Sentry issue URL (needs SENTRY_AUTH_TOKEN)")
    s.add_argument("--good", required=True, help="last known-good ref, e.g. the previous release tag")
    s.add_argument("--bad", default="HEAD", help="ref where the error happens (default: HEAD)")
    s.add_argument("--limit", type=int, default=10)
    s.set_defaults(func=cmd_suspects)

    b = sub.add_parser("bisect", help="find and confirm the first bad commit with a repro test")
    common(b)
    b.add_argument("--good", required=True)
    b.add_argument("--bad", default="HEAD")
    b.add_argument(
        "--test", required=True, help="shell command; exit 0 = pass, 125 = skip, else fail. {worktree} is substituted"
    )
    b.add_argument("--runs", type=int, default=3, help="runs per endpoint check, to catch flaky tests (default: 3)")
    b.add_argument("--timeout", type=int, default=600)
    b.set_defaults(func=cmd_bisect)

    v = sub.add_parser("verify", help="gate a fix: repro flips, nothing else breaks, no test edits")
    common(v)
    v.add_argument("--repro-test", required=True, help="path of the repro test file, relative to the repo root")
    v.add_argument("--repro", required=True, help="command that runs only the repro test")
    v.add_argument(
        "--suite", required=True, help="command that runs the full suite; add {junit} for test-level comparison"
    )
    v.add_argument("--runs", type=int, default=3)
    v.add_argument(
        "--allow-test-edits", action="store_true", help="allow the fix to edit existing tests (flagged in the report)"
    )
    v.add_argument("--timeout", type=int, default=1800)
    v.set_defaults(func=cmd_verify)

    r = sub.add_parser("report", help="render the evidence as a draft PR description")
    common(r)
    r.add_argument("--out", help="write markdown to this file")
    r.set_defaults(func=cmd_report)

    n = sub.add_parser("bench", help="score redhanded on real fixed regressions")
    n.add_argument("--cases", required=True)
    n.add_argument("--cutoff", required=True, help="model training cutoff, YYYY-MM-DD; only later fixes are scored")
    n.add_argument("--workdir", default=".redhanded-bench")
    n.add_argument("--include-pre-cutoff", action="store_true", help="also run older cases as unscored smoke tests")
    n.add_argument("--runs", type=int, default=2)
    n.add_argument("--out")
    n.set_defaults(func=cmd_bench)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except (gitutil.GitError, ValueError, RuntimeError, FileNotFoundError) as exc:
        print(f"redhanded: error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
