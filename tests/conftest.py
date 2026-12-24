from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

PY = sys.executable


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(list(args), cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class Repo:
    """A tiny git repo builder for tests."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True, exist_ok=True)
        sh(path, "git", "init", "-q", "-b", "main")
        sh(path, "git", "config", "user.email", "test@example.com")
        sh(path, "git", "config", "user.name", "redhanded tests")
        sh(path, "git", "config", "commit.gpgsign", "false")

    def write(self, rel: str, text: str) -> None:
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg: str, files: dict[str, str]) -> str:
        for rel, text in files.items():
            self.write(rel, text)
        sh(self.path, "git", "add", "-A")
        sh(self.path, "git", "commit", "-q", "-m", msg)
        return sh(self.path, "git", "rev-parse", "HEAD")


GOOD_PRICING = """
def order_total(items, discount=None):
    subtotal = sum(price * qty for price, qty in items)
    if discount is None:
        return subtotal
    return round(subtotal * (1 - discount), 2)
"""

BAD_PRICING = """
def order_total(items, discount=None):
    subtotal = sum(price * qty for price, qty in items)
    return round(subtotal * (1 - discount), 2)
"""

REPRO_TEST = """
import os, sys
sys.path.insert(0, os.path.join(os.getcwd(), "app"))
from pricing import order_total

def test_order_without_discount():
    assert order_total([(10.0, 2)]) == 20.0
"""


@pytest.fixture
def regression_repo(tmp_path: Path) -> dict[str, object]:
    """Six commits; commit 4 drops the ``discount is None`` guard."""
    repo = Repo(tmp_path / "shop")
    shas = {}
    shas["c1"] = repo.commit("Add pricing", {"app/pricing.py": GOOD_PRICING, "README.md": "shop\n"})
    shas["c2"] = repo.commit("Add shipping", {"app/shipping.py": "def ship(w):\n    return 5 + w\n"})
    shas["c3"] = repo.commit("Docs", {"docs/notes.md": "notes\n"})
    shas["c4"] = repo.commit("Simplify order_total", {"app/pricing.py": BAD_PRICING})
    shas["c5"] = repo.commit("Tweak shipping", {"app/shipping.py": "def ship(w):\n    return 6 + w\n"})
    shas["c6"] = repo.commit("More docs", {"docs/notes.md": "more notes\n"})
    return {"repo": repo, "shas": shas}


@pytest.fixture
def py() -> str:
    return PY
