"""Run as a script: the code under test is pytest's own assertion explanation."""

import os
import subprocess
import sys
import tempfile

TEST = '''
def test_items():
    x = {"a": [1], "c": [3]}
    y = {"a": [1]}
    assert x.items() <= y.items()
'''

# Run the pytest checkout in the current directory, not an installed one.
env = {**os.environ, "PYTHONPATH": os.path.join(os.getcwd(), "src"), "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}

with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "test_items.py")
    with open(path, "w") as f:
        f.write(TEST)
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", path],
        capture_output=True, text=True, cwd=d, env=env,
    )
out = proc.stdout + proc.stderr
assert "1 failed" in out, out[-2000:]
assert "representation of details failed" not in out, out[-2000:]
print("ok")
