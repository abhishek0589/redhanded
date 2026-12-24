"""Run as a script: the code under test is pytest's own fixture machinery."""

import os
import subprocess
import sys
import tempfile

TEST = '''
import pytest


@pytest.fixture(scope="module", params=["first", "second"])
def parent(request):
    resource = {"name": request.param, "open": True}
    yield resource
    resource["open"] = False


@pytest.fixture
def child(parent):
    yield parent
    assert parent["open"]


@pytest.mark.parametrize("child", [None], indirect=True, scope="module")
def test_current_parent(child, parent):
    assert child is parent
    assert child["open"]
'''

# Run the pytest checkout in the current directory, not an installed one.
env = {**os.environ, "PYTHONPATH": os.path.join(os.getcwd(), "src"), "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}

with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "test_scope.py")
    with open(path, "w") as f:
        f.write(TEST)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", path],
        capture_output=True, text=True, cwd=d, env=env,
    )
out = proc.stdout + proc.stderr
assert proc.returncode == 0 and "2 passed" in out, out[-2000:]
print("ok")
