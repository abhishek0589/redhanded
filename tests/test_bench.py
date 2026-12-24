import datetime as dt
import json

import pytest

from redhanded import bench

CASE = {
    "id": "x",
    "repo": "r",
    "fixed_at": "2026-05-29",
    "good": "a",
    "bad": "b",
    "culprit": "c",
    "test_file": "t.py",
    "test": "pytest {test_file}",
}


def test_only_post_cutoff_cases_are_scored():
    late = {**CASE, "id": "late", "fixed_at": "2026-09-01"}
    after, before = bench.split_by_cutoff([CASE, late], dt.date(2026, 6, 30))
    assert [c["id"] for c in after] == ["late"]
    assert [c["id"] for c in before] == ["x"]


def test_case_on_the_cutoff_day_is_excluded():
    after, _ = bench.split_by_cutoff([{**CASE, "fixed_at": "2026-06-30"}], dt.date(2026, 6, 30))
    assert after == []


def test_missing_fields_are_rejected(tmp_path):
    p = tmp_path / "cases.json"
    p.write_text(json.dumps([{"id": "broken"}]))
    with pytest.raises(ValueError, match="broken"):
        bench.load_cases(p)


def test_scorecard_counts_right_unsure_wrong():
    rs = [
        bench.CaseResult("a", "2026-08-01", True, True, "confirmed", "1" * 40, "1" * 40, 3.0),
        bench.CaseResult("b", "2026-08-02", True, False, "unsure", None, "2" * 40, 4.0),
        bench.CaseResult("c", "2026-08-03", True, False, "confirmed", "9" * 40, "3" * 40, 5.0),
    ]
    md = bench.scorecard(rs, dt.date(2026, 6, 30), [CASE])
    assert "Right culprit: **1** · Said unsure: **1** · Wrong culprit: **1**" in md
    assert "Excluded as fixed on or before the cutoff: x" in md


def test_commit_inside_a_merged_pr_counts_as_the_merge(tmp_path):
    from conftest import Repo, sh

    repo = Repo(tmp_path / "r")
    repo.commit("base", {"a.txt": "1\n"})
    sh(repo.path, "git", "checkout", "-q", "-b", "feature")
    inside = repo.commit("feature work", {"b.txt": "2\n"})
    sh(repo.path, "git", "checkout", "-q", "main")
    outside = repo.commit("main work", {"c.txt": "3\n"})
    sh(repo.path, "git", "merge", "-q", "--no-ff", "-m", "Merge feature", "feature")
    merge = sh(repo.path, "git", "rev-parse", "HEAD")
    assert bench.matches(repo.path, merge, merge)
    assert bench.matches(repo.path, inside, merge)
    assert not bench.matches(repo.path, outside, merge)
    assert not bench.matches(repo.path, inside, outside)
