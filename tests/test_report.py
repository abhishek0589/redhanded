from redhanded import report

CONFIRMED = {
    "status": "confirmed",
    "culprit": "a" * 40,
    "culprit_subject": "Simplify order_total",
    "good": "g" * 40,
    "bad": "b" * 40,
    "reason": "ok",
    "checks": {
        "good": {"status": "pass", "runs": ["pass"]},
        "bad": {"status": "fail", "runs": ["fail"]},
        "culprit_parent": {"status": "pass", "runs": ["pass"]},
        "culprit": {"status": "fail", "runs": ["fail"]},
    },
}
SUSPECT = {"sha": "a" * 40, "subject": "Simplify order_total", "reasons": ["changes app/pricing.py"], "score": 1.5}
GATE_OK = {"passed": True, "reason": "ok", "test_edits": [], "checks": {}}


def test_high_needs_every_piece_of_evidence():
    assert report.confidence({"bisect": CONFIRMED, "suspects": [SUSPECT], "gate": GATE_OK})[0] == "high"


def test_medium_when_culprit_does_not_touch_the_stack():
    other = {**SUSPECT, "sha": "c" * 40}
    level, missing = report.confidence({"bisect": CONFIRMED, "suspects": [other], "gate": GATE_OK})
    assert level == "medium" and "indirect" in missing[0]


def test_medium_when_gate_not_run():
    assert report.confidence({"bisect": CONFIRMED, "suspects": [SUSPECT]})[0] == "medium"


def test_unsure_without_confirmed_bisect():
    level, missing = report.confidence({"bisect": {"status": "unsure", "reason": "flaky"}})
    assert level == "unsure" and "flaky" in missing[0]


def test_unsure_when_gate_failed():
    level, _ = report.confidence({"bisect": CONFIRMED, "gate": {"passed": False, "reason": "edits tests"}})
    assert level == "unsure"


def test_markdown_shows_proof_table(tmp_path):
    report.save(tmp_path, "bisect", CONFIRMED)
    report.save(tmp_path, "suspects", [SUSPECT])
    report.save(tmp_path, "error", {"exc_type": "TypeError", "message": "bad operand"})
    md = report.render_markdown(report.load(tmp_path))
    assert "Confidence: medium" in md  # gate not run yet
    assert "aaaaaaaaaaaa" in md and "Repro test on culprit's parent" in md
    assert (tmp_path / ".redhanded" / ".gitignore").read_text() == "*\n"
