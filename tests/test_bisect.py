from pathlib import Path

from conftest import REPRO_TEST

from redhanded.bisect import find_culprit, first_bad_commit


def _repro(tmp_path: Path, body: str = REPRO_TEST) -> Path:
    path = tmp_path / "repro" / "test_repro.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return path


def test_finds_and_confirms_the_culprit(regression_repo, tmp_path, py):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    cmd = f"{py} -m pytest -q -p no:cacheprovider {_repro(tmp_path)}"
    result = find_culprit(repo.path, shas["c1"], shas["c6"], cmd, confirm_runs=2)
    assert result.status == "confirmed", result.reason
    assert result.culprit == shas["c4"]
    assert result.checks["culprit_parent"]["status"] == "pass"
    assert result.checks["culprit"]["status"] == "fail"


def test_user_checkout_is_untouched(regression_repo, tmp_path, py):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    cmd = f"{py} -m pytest -q -p no:cacheprovider {_repro(tmp_path)}"
    find_culprit(repo.path, shas["c1"], shas["c6"], cmd, confirm_runs=1)
    import subprocess

    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo.path, capture_output=True, text=True).stdout.strip()
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repo.path, capture_output=True, text=True).stdout
    assert head == shas["c6"] and status == ""


def test_unsure_when_bug_is_not_reproduced(regression_repo, tmp_path, py):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    passing = _repro(tmp_path, "def test_ok():\n    assert True\n")
    result = find_culprit(repo.path, shas["c1"], shas["c6"], f"{py} -m pytest -q {passing}", confirm_runs=1)
    assert result.status == "unsure"
    assert "not reproduced" in result.reason
    assert result.culprit is None


def test_unsure_when_good_also_fails(regression_repo, tmp_path, py):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    failing = _repro(tmp_path, "def test_bad():\n    assert False\n")
    result = find_culprit(repo.path, shas["c1"], shas["c6"], f"{py} -m pytest -q {failing}", confirm_runs=1)
    assert result.status == "unsure"
    assert "does not pass on good" in result.reason


def test_unsure_when_test_is_flaky(regression_repo, tmp_path, py):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    counter = tmp_path / "count"
    flaky = _repro(
        tmp_path,
        (
            "import pathlib\n"
            f"p = pathlib.Path({str(counter)!r})\n"
            "def test_flaky():\n"
            "    n = int(p.read_text()) if p.exists() else 0\n"
            "    p.write_text(str(n + 1))\n"
            "    assert n % 2 == 0\n"
        ),
    )
    result = find_culprit(
        repo.path, shas["c1"], shas["c6"], f"{py} -m pytest -q -p no:cacheprovider {flaky}", confirm_runs=2
    )
    assert result.status == "unsure"
    assert "flaky" in result.reason


def test_same_size_edit_is_not_hidden_by_stale_bytecode(tmp_path, py):
    """A one-character change keeps the file size identical; a stale .pyc from
    another commit must not mask it."""
    from conftest import Repo

    repo = Repo(tmp_path / "svc")
    good = repo.commit("v1", {"app/limits.py": "MAX_ITEMS = 5\n"})
    repo.commit("noise", {"README.md": "x\n"})
    culprit = repo.commit("lower limit", {"app/limits.py": "MAX_ITEMS = 3\n"})
    bad = repo.commit("noise 2", {"README.md": "y\n"})
    test = _repro(
        tmp_path,
        (
            "import os, sys\n"
            "sys.path.insert(0, os.path.join(os.getcwd(), 'app'))\n"
            "import limits\n"
            "def test_limit():\n"
            "    assert limits.MAX_ITEMS == 5\n"
        ),
    )
    result = find_culprit(repo.path, good, bad, f"{py} -m pytest -q -p no:cacheprovider {test}", confirm_runs=2)
    assert result.status == "confirmed", result.reason
    assert result.culprit == culprit


def test_unsure_reason_shows_the_last_output_line(regression_repo, tmp_path, py):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    result = find_culprit(repo.path, shas["c1"], shas["c6"], f"{py} -m pytest -q ../missing/test_x.py", confirm_runs=1)
    assert result.status == "unsure"
    assert "not reproduced" in result.reason or "Last output" in result.reason


def test_reads_the_culprit_in_old_and_new_git_wording():
    sha = "a" * 40
    old = f"{sha} is the first bad commit\n"
    new = f"{sha} is the first 'bad' commit\n"
    log_new = f"# first 'bad' commit: [{sha}] Simplify order_total\n"
    assert first_bad_commit("", old)["sha"] == sha
    assert first_bad_commit("", new)["sha"] == sha
    assert first_bad_commit(log_new, "")["sha"] == sha
    assert first_bad_commit("", "bisect found nothing") is None
