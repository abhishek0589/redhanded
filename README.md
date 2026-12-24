# redhanded

**Catch the commit that broke prod, red-handed.** Paste a production error. Your coding agent writes a test that reproduces it, proves which commit caused it with `git bisect`, and drafts a fix that has to pass a gate before you ever see it.

![redhanded demo: a production traceback goes in, a confirmed culprit commit and a gated fix come out](docs/demo.gif)

```
$ redhanded bisect --good v1.4.0 --test "python -m pytest -q /tmp/repro/test_repro.py"
culprit: 9a08b0d03714 Refactor order_total to a single code path
proof: passes on parent and fails on culprit in 3/3 runs each
```

A skill for Claude Code, Codex and Cursor, plus a zero-dependency CLI that does the proving. It runs in a throwaway git worktree, so your checkout is never touched, and it never commits, merges or pushes.

## Why

AI fixers are good at producing a plausible patch and a plausible story about the cause. Neither is evidence. When the story is wrong, a reviewer pays for it.

redhanded makes the agent earn every claim:

| Claim | How it is proven |
|---|---|
| "This is the bug" | A new test fails on the bad commit the same way production failed |
| "This commit caused it" | The test passes on the culprit's parent and fails on the culprit, every run |
| "This fixes it" | The test flips from fail to pass, no other test starts failing, and no existing test was edited |
| "I'm sure" | Confidence is computed from that evidence. Missing evidence means **unsure**, said out loud |

## Quickstart

```bash
pipx install git+https://github.com/abhishek0589/redhanded   # Python 3.10+, no dependencies (PyPI release coming)

# Try it on a demo service with a seeded regression
python scripts/make_demo_repo.py /tmp/demo-shop && cd /tmp/demo-shop

redhanded suspects --trace prod-error.txt --good v1.4.0
```

Then let your agent run the skill, or drive it yourself:

```bash
# 1. a repro test, kept outside the repo history so bisect can run it at every commit
#    (use an absolute path: commands run inside a throwaway worktree)
mkdir -p /tmp/repro && cat > /tmp/repro/test_repro.py <<'EOF'
from shop.pricing import order_total
def test_order_without_discount():
    assert order_total([(10.0, 2)]) == 20.0
EOF

# 2. prove the culprit
redhanded bisect --good v1.4.0 --test "python -m pytest -q -p no:cacheprovider /tmp/repro/test_repro.py"

# 3. fix the code, copy the test into tests/, then gate the fix
cp /tmp/repro/test_repro.py tests/test_order_without_discount.py
redhanded verify --repro-test tests/test_order_without_discount.py \
  --repro "python -m pytest -q tests/test_order_without_discount.py" \
  --suite "python -m pytest -q tests --junitxml={junit}"

# 4. a draft PR description with the evidence and a confidence level
redhanded report
```

## Use it from your coding agent

The skill lives in [`skills/redhanded/SKILL.md`](skills/redhanded/SKILL.md).

- **Claude Code:** copy `skills/redhanded` into `~/.claude/skills/` (all projects) or `.claude/skills/` (one repo).
- **Codex, Cursor and others:** point the agent at `skills/redhanded/SKILL.md`, or add its steps to `AGENTS.md` or your project rules.

Then hand it the error: *"Here's the Sentry issue for the checkout crash: find out what broke it."*

Inputs it understands: a pasted Python traceback (chained exceptions included), a Sentry issue URL (`SENTRY_AUTH_TOKEN`, self-hosted via `SENTRY_BASE_URL`), or an exported Sentry event JSON.

## How it works

1. **`suspects`** parses the error, maps production paths like `/srv/app/...` to files in your repo, and ranks commits since the last good ref by how much they touch the stack: innermost frames weigh most, and edits to the failing function count extra. This is a head start and a cross-check, not proof.
2. **`bisect`** checks the repro test passes on good and fails on bad, every run (flaky tests are caught here, not blamed on a commit). Then it runs `git bisect run` and re-checks the culprit and its parent.
3. **`verify`** builds your working-tree changes into a patch with a private git index, applies it to a clean worktree and runs four checks: the repro fails on the base, passes with the fix, the suite has no new failures (test by test with `{junit}`), and no existing test was edited.
4. **`report`** turns `.redhanded/evidence.json` into a PR description with a proof table and a confidence level: **high** (all evidence, culprit touches the stack), **medium** (culprit proven, but indirect or gate not run) or **unsure** (with the reason).

## How it differs

| | Takes | Proves the culprit commit | Gates the fix against edits to tests | Runs where |
|---|---|---|---|---|
| **redhanded** | Any traceback, Sentry | Yes, bisect with a repro test | Yes | Inside your coding agent, locally |
| Sentry Seer Autofix | Sentry issues | No public claim | No public claim | Sentry cloud, GitHub or GitLab cloud |
| Datadog Bits Code | Datadog signals | No public claim | No public claim | Datadog |
| SWE-agent, OpenHands, AutoCodeRover, Agentless | GitHub issues | No, they patch the issue | No | Their own agent harness |
| HolmesGPT, OpenSRE | Alerts, infra signals | No, infra root cause | No | Their own service |

Those are strong tools for what they do. redhanded is the narrow piece none of them do: turn "it broke in production" into evidence a reviewer can check in a minute.

## Scorecard

Fixing benchmarks are easy to inflate when a model has seen the fix during training. So the scorecard only counts bugs whose fix landed **after** the model's training cutoff, and the cutoff is a required flag.

**First run (Dec 24, 2026): right culprit on 10 of 11 real regressions** fixed after 2026-06-30, in pytest, black, aiohttp, tomlkit, tqdm and platformdirs. The one miss named the release-branch backport of the right change. Details, including what went wrong, are in [`bench/SCORECARD.md`](bench/SCORECARD.md).

```bash
redhanded bench --cases bench/cases.json --cutoff 2026-06-30
```

Each case is a real, already-fixed regression in an open-source repo. The expected culprit comes from the maintainers' own words wherever they named one, and right answers, honest "unsure" answers and wrong culprits are counted separately. Cases are welcome: see [`bench/README.md`](bench/README.md).

## Limits

- Regressions only: it needs a known-good ref. Bugs that were always there are out of scope for bisect.
- The repro test is the hard part, and the agent writes it. If it can't reproduce the error, the skill says so and stops.
- Python tracebacks and Sentry today. Bisect, verify and report work for any language whose tests run from a shell command.

## Development

```bash
pip install -e '.[dev]'
pytest
ruff check src tests && ruff format --check src tests
```

MIT licensed.
