import json

from conftest import REPRO_TEST

from redhanded.cli import main

TRACE = """Traceback (most recent call last):
  File "/srv/shop/app/pricing.py", line 4, in order_total
    return round(subtotal * (1 - discount), 2)
TypeError: unsupported operand type(s) for -: 'int' and 'NoneType'
"""


def test_end_to_end_suspects_bisect_report(regression_repo, tmp_path, capsys, py):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    trace = tmp_path / "trace.txt"
    trace.write_text(TRACE)
    repro = tmp_path / "r" / "test_repro.py"
    repro.parent.mkdir()
    repro.write_text(REPRO_TEST)

    assert main(["suspects", "--repo", str(repo.path), "--trace", str(trace), "--good", shas["c1"], "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["suspects"][0]["sha"] == shas["c4"]

    test = f"{py} -m pytest -q -p no:cacheprovider {repro}"
    assert main(["bisect", "--repo", str(repo.path), "--good", shas["c1"], "--test", test, "--runs", "1"]) == 0
    assert shas["c4"][:12] in capsys.readouterr().out

    assert main(["report", "--repo", str(repo.path)]) == 0
    md = capsys.readouterr().out
    assert "Confidence: medium" in md and "fix gate not run" in md


def test_errors_are_reported_cleanly(tmp_path, capsys):
    assert main(["bisect", "--repo", str(tmp_path), "--good", "x", "--test", "true"]) == 1
    assert "redhanded: error" in capsys.readouterr().err
