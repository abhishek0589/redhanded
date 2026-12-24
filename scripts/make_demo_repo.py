"""Build a small demo service with a seeded regression, for trying redhanded
or recording the README demo.

    python scripts/make_demo_repo.py /tmp/demo-shop

Creates a git repo with 12 commits. Commit 8 refactors ``order_total`` and
drops the guard for orders without a discount. ``prod-error.txt`` holds the
traceback production would have logged.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

PRICING_V1 = '''\
def order_total(items, discount=None):
    """Sum line items and apply an optional fractional discount."""
    subtotal = sum(price * qty for price, qty in items)
    if discount is None:
        return round(subtotal, 2)
    return round(subtotal * (1 - discount), 2)
'''

PRICING_V2 = '''\
def order_total(items, discount=None):
    """Sum line items and apply an optional fractional discount."""
    subtotal = sum(price * qty for price, qty in items)
    rate = 1 - discount  # simplified: one code path for every order
    return round(subtotal * rate, 2)
'''

API = """\
from shop.pricing import order_total


def checkout(cart):
    total = order_total(cart["items"], cart.get("discount"))
    return {"status": "ok", "total": total}
"""

TESTS = """\
from shop.pricing import order_total


def test_discounted_order():
    assert order_total([(10.0, 2)], discount=0.1) == 18.0
"""

INVENTORY_V1 = "STOCK = {}\n\n\ndef available(sku):\n    return STOCK.get(sku, 0)\n"
INVENTORY_V2 = INVENTORY_V1 + "\n\ndef restock(sku, n):\n    STOCK[sku] = available(sku) + n\n"

PROD_ERROR = """\
Traceback (most recent call last):
  File "/srv/app/shop/api.py", line 5, in checkout
    total = order_total(cart["items"], cart.get("discount"))
  File "/srv/app/shop/pricing.py", line 4, in order_total
    rate = 1 - discount  # simplified: one code path for every order
           ~~^~~~~~~~~~
TypeError: unsupported operand type(s) for -: 'int' and 'NoneType'
"""


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def commit(repo: Path, msg: str, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)


def main(dest: str) -> None:
    repo = Path(dest)
    if repo.exists() and any(repo.iterdir()):
        sys.exit(f"{repo} is not empty")
    repo.mkdir(parents=True, exist_ok=True)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "demo@example.com")
    git(repo, "config", "user.name", "Demo")
    git(repo, "config", "commit.gpgsign", "false")

    commit(
        repo,
        "Initial shop service",
        {
            "shop/__init__.py": "",
            "shop/pricing.py": PRICING_V1,
            "README.md": "# shop\n",
            ".gitignore": "prod-error.txt\n__pycache__/\n",
        },
    )
    commit(repo, "Add checkout API", {"shop/api.py": API})
    commit(repo, "Add pricing tests", {"tests/test_pricing.py": TESTS})
    git(repo, "tag", "v1.4.0")
    commit(repo, "Add shipping rates", {"shop/shipping.py": "def rate(kg):\n    return 4.5 + 1.2 * kg\n"})
    commit(repo, "Docs: checkout flow", {"docs/checkout.md": "Checkout calls order_total.\n"})
    commit(repo, "Add inventory lookup", {"shop/inventory.py": INVENTORY_V1})
    commit(repo, "Tune shipping for heavy parcels", {"shop/shipping.py": "def rate(kg):\n    return 4.5 + 1.1 * kg\n"})
    commit(repo, "Refactor order_total to a single code path", {"shop/pricing.py": PRICING_V2})
    commit(repo, "Docs: pricing notes", {"docs/pricing.md": "Discounts are fractions.\n"})
    commit(repo, "Add restock helper", {"shop/inventory.py": INVENTORY_V2})
    commit(repo, "Bump version", {"VERSION": "1.5.0\n"})
    git(repo, "tag", "v1.5.0")
    commit(repo, "Docs: release notes", {"docs/release.md": "1.5.0\n"})

    (repo / "prod-error.txt").write_text(PROD_ERROR)
    print(
        textwrap.dedent(f"""\
        Demo repo ready at {repo}
        The bug shipped in v1.5.0; v1.4.0 was fine. Production logged prod-error.txt.

        Try:
          cd {repo}
          redhanded suspects --trace prod-error.txt --good v1.4.0
        """)
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/make_demo_repo.py <empty-or-new-directory>")
    main(sys.argv[1])
