import subprocess

import pytest
from conftest import GOOD_PRICING, REPRO_TEST

from redhanded import verify

SHIPPING_TEST = """
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "app"))
from shipping import ship

def test_ship():
    assert ship(1) == 7
"""


@pytest.fixture
def buggy_head(regression_repo):
    repo = regression_repo["repo"]
    repo.commit("Add shipping test", {"tests/test_shipping.py": SHIPPING_TEST})
    return repo


def _cmds(py):
    repro = f"{py} -m pytest -q -p no:cacheprovider tests/test_repro_pricing.py"
    suite = f"{py} -m pytest -q -p no:cacheprovider tests --junitxml={{junit}}"
    return repro, suite


def test_good_fix_passes_the_gate(buggy_head, py):
    buggy_head.write("app/pricing.py", GOOD_PRICING)
    buggy_head.write("tests/test_repro_pricing.py", REPRO_TEST)
    repro, suite = _cmds(py)
    result = verify.gate(buggy_head.path, "tests/test_repro_pricing.py", repro, suite, confirm_runs=2)
    assert result.passed, result.reason
    assert result.checks["repro_on_base"] == ["fail", "fail"]
    assert result.checks["repro_with_fix"] == ["pass", "pass"]


def test_gate_leaves_user_index_and_tree_alone(buggy_head, py):
    buggy_head.write("app/pricing.py", GOOD_PRICING)
    buggy_head.write("tests/test_repro_pricing.py", REPRO_TEST)
    before = subprocess.run(
        ["git", "status", "--porcelain"], cwd=buggy_head.path, capture_output=True, text=True
    ).stdout
    verify.gate(buggy_head.path, "tests/test_repro_pricing.py", *_cmds(py), confirm_runs=1)
    after = subprocess.run(["git", "status", "--porcelain"], cwd=buggy_head.path, capture_output=True, text=True).stdout
    assert before == after


def test_fix_that_breaks_another_test_is_rejected(buggy_head, py):
    buggy_head.write("app/pricing.py", GOOD_PRICING)
    buggy_head.write("app/shipping.py", "def ship(w):\n    return 0\n")
    buggy_head.write("tests/test_repro_pricing.py", REPRO_TEST)
    result = verify.gate(buggy_head.path, "tests/test_repro_pricing.py", *_cmds(py), confirm_runs=1)
    assert not result.passed
    assert result.newly_failing and "test_ship" in result.newly_failing[0]


def test_fix_that_breaks_suite_is_rejected_without_junit(buggy_head, py):
    buggy_head.write("app/pricing.py", GOOD_PRICING)
    buggy_head.write("app/shipping.py", "def ship(w):\n    return 0\n")
    buggy_head.write("tests/test_repro_pricing.py", REPRO_TEST)
    repro = _cmds(py)[0]
    suite = f"{py} -m pytest -q -p no:cacheprovider tests"
    result = verify.gate(buggy_head.path, "tests/test_repro_pricing.py", repro, suite, confirm_runs=1)
    assert not result.passed
    assert "fails with the fix" in result.reason


def test_fix_that_edits_existing_tests_is_rejected(buggy_head, py):
    buggy_head.write("app/pricing.py", GOOD_PRICING)
    buggy_head.write("tests/test_shipping.py", "def test_ship():\n    assert True\n")
    buggy_head.write("tests/test_repro_pricing.py", REPRO_TEST)
    result = verify.gate(buggy_head.path, "tests/test_repro_pricing.py", *_cmds(py), confirm_runs=1)
    assert not result.passed
    assert result.test_edits == ["tests/test_shipping.py"]


def test_repro_that_passes_on_base_proves_nothing(buggy_head, py):
    buggy_head.write("app/pricing.py", GOOD_PRICING)
    buggy_head.write("tests/test_repro_pricing.py", "def test_nothing():\n    assert True\n")
    result = verify.gate(buggy_head.path, "tests/test_repro_pricing.py", *_cmds(py), confirm_runs=1)
    assert not result.passed
    assert "does not prove the bug" in result.reason


@pytest.mark.parametrize(
    "path,expected",
    [
        ("tests/test_a.py", True),
        ("src/pkg/foo_test.go", True),
        ("web/a.spec.ts", True),
        ("test_x.py", True),
        ("src/testing.py", False),
        ("src/app.py", False),
    ],
)
def test_is_test_path(path, expected):
    assert verify.is_test_path(path) is expected
