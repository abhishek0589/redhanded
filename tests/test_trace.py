from redhanded.trace import map_to_repo, parse_python_traceback, parse_sentry_event

PLAIN = """Traceback (most recent call last):
  File "/srv/app/api/views.py", line 41, in checkout
    total = order_total(cart.items)
  File "/srv/app/app/pricing.py", line 4, in order_total
    return round(subtotal * (1 - discount), 2)
                             ~~^~~~~~~~~~
TypeError: unsupported operand type(s) for -: 'int' and 'NoneType'
"""

CHAINED = """Traceback (most recent call last):
  File "/x/a.py", line 1, in f
KeyError: 'sku'

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "/x/b.py", line 9, in g
    raise LookupFailed("sku missing")
app.errors.LookupFailed: sku missing
"""


def test_parses_frames_and_exception():
    err = parse_python_traceback(PLAIN)
    assert err.exc_type == "TypeError"
    assert "NoneType" in err.message
    assert [f.function for f in err.frames] == ["checkout", "order_total"]
    assert err.frames[-1].line == 4


def test_uses_last_block_of_chained_exception():
    err = parse_python_traceback(CHAINED)
    assert err.exc_type == "app.errors.LookupFailed"
    assert err.message == "sku missing"
    assert err.frames[0].file == "/x/b.py"


def test_maps_production_paths_to_repo_files():
    err = map_to_repo(parse_python_traceback(PLAIN), ["app/pricing.py", "api/views.py", "README.md"])
    assert [f.repo_path for f in err.frames] == ["api/views.py", "app/pricing.py"]
    assert err.innermost_in_repo.repo_path == "app/pricing.py"


def test_ambiguous_filename_needs_a_matching_directory():
    err = map_to_repo(parse_python_traceback(PLAIN), ["lib/pricing.py", "other/pricing.py"])
    assert err.frames[-1].repo_path is None


def test_sentry_event_exception_shape():
    event = {
        "exception": {
            "values": [
                {"type": "KeyError", "value": "'a'", "stacktrace": {"frames": []}},
                {
                    "type": "ValueError",
                    "value": "bad",
                    "stacktrace": {
                        "frames": [
                            {"filename": "app/pricing.py", "lineno": 4, "function": "order_total", "in_app": True}
                        ]
                    },
                },
            ]
        }
    }
    err = parse_sentry_event(event)
    assert (err.exc_type, err.message, err.source) == ("ValueError", "bad", "sentry")
    assert err.frames[0].line == 4 and err.frames[0].in_app is True


def test_sentry_event_entries_shape():
    event = {
        "entries": [
            {
                "type": "exception",
                "data": {
                    "values": [
                        {
                            "type": "TypeError",
                            "value": "x",
                            "stacktrace": {
                                "frames": [
                                    {"filename": "pricing.py", "lineNo": 7, "function": "order_total", "inApp": True}
                                ]
                            },
                        }
                    ]
                },
            }
        ]
    }
    err = parse_sentry_event(event)
    assert err.frames[0].line == 7 and err.frames[0].in_app is True
