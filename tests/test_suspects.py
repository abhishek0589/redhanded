from redhanded import suspects
from redhanded.trace import map_to_repo, parse_python_traceback

TRACE = """Traceback (most recent call last):
  File "/srv/shop/app/pricing.py", line 4, in order_total
    return round(subtotal * (1 - discount), 2)
TypeError: unsupported operand type(s) for -: 'int' and 'NoneType'
"""


def test_commit_that_edits_the_failing_function_ranks_first(regression_repo):
    repo, shas = regression_repo["repo"], regression_repo["shas"]
    err = map_to_repo(parse_python_traceback(TRACE), ["app/pricing.py", "app/shipping.py"])
    ranked = suspects.rank(repo.path, err, shas["c1"], shas["c6"])
    assert ranked[0].commit.sha == shas["c4"]
    assert any("order_total" in r for r in ranked[0].reasons)
    assert all(s.commit.sha != shas["c3"] for s in ranked)  # docs-only commit is not a suspect
