# redhanded scorecard

Bugs fixed after the model cutoff (2026-06-30): **11**
Right culprit: **10** · Said unsure: **0** · Wrong culprit: **1**

Saying unsure is a feature: a wrong culprit costs a reviewer far more time than an honest "unsure".

| Case | Fixed | Result | Found | Expected | Time | Culprit source |
|---|---|---|---|---|---|---|
| tomlkit-655 | 2026-10-27 | right | `8cd44f58b4` | `8cd44f58b4` | 4.8s | The issue names PR #551. |
| tomlkit-725 | 2026-12-04 | right | `73078ea2b8` | `73078ea2b8` | 4.9s | The fix PR names the 0.15.3 single-pass escaping rewrite (#709). |
| platformdirs-675 | 2026-10-30 | right | `790ff1834c` | `790ff1834c` | 4.3s | The issue names the added `from os import geteuid`; its commit located with git log -S. |
| tqdm-1828 | 2026-09-11 | right | `a61850121b` | `a61850121b` | 4.8s | Diff review: first commit that drops unknown lengths before calling min(). Not named by maintainers. |
| aiohttp-13274 | 2026-08-02 | wrong | `ea2b4aea7c` | `01e583bc31` | 13.7s | The issue names PR #12988. |
| pytest-15284 | 2026-10-30 | right | `b7c1834d81` | `86c6c354e1` | 20.2s | The issue names PR #15006 (merge commit). |
| pytest-14717 | 2026-12-22 | right | `9db664649a` | `9db664649a` | 9.5s | The fix PR names commit 9db664649 (#14576). |
| pytest-15436 | 2026-11-24 | right | `c08782b1d7` | `2c69f05ca0` | 8.1s | The issue names merge 2c69f05ca (#15224). |
| black-5710 | 2026-11-20 | right | `b10cbe43b8` | `b10cbe43b8` | 8.1s | The fix PR names PR #5627. |
| black-5626 | 2026-10-30 | right | `f80efd49a6` | `f80efd49a6` | 7.5s | The fix PR names PR #5610. |
| black-5681 | 2026-11-12 | right | `b677a643c5` | `b677a643c5` | 9.4s | The fix PR names PR #4343. |
| click-3449 | 2026-05-29 | right (smoke, not scored) | `c69643b60c` | `c69643b60c` | 5.8s | The fix's own commit message; bisect result cross-checked with the maintainers' fix. |

## Notes on this run (Dec 24, 2026)

- **Setup:** each repro test was written by an AI coding agent from the public issue or fix PR text. The culprit column comes from the maintainers' own words in 10 of 11 cases; tqdm-1828 was set by reviewing the diffs, because nobody named a commit. Cutoff 2026-06-30 is the training cutoff of the model that wrote the repros.
- **aiohttp-13274 (counted wrong):** redhanded named `ea2b4aea7c`, the 3.14-branch backport of the same change (#13138 backports #12988). That branch is merged into master, so the range holds two commits that each introduce the bug, and bisect returned the backport. The proof still holds for that commit: the test passes on its parent and fails on it. It is counted as wrong because it is not the commit the issue names.
- **tomlkit-655:** the first run said unsure, because the repro test also failed on the known-good release for an unrelated reason (`dumps()` of a bare string item). The test was rewritten to check only the reported symptom, and the case now passes. That check working is the point of the "unsure" rule.
- **Merge commits:** for pytest-15284 and pytest-15436 the named culprit is a merge, and redhanded named a commit inside that merged PR, which is more precise.
- **Speed:** each case took 4 to 20 seconds of bisecting on one machine, with 2 confirmation runs per check.
