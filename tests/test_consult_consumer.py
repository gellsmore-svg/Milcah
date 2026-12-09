"""The example consumer retains Milcah evidence without overwriting (no model)."""

import importlib.util
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "examples"))

from consult_consumer import HeldStatements  # noqa: E402

_spec = importlib.util.spec_from_file_location("consult_live", _ROOT / "experiments" / "consult_live.py")
live = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(live)
CASES = {c["id"]: c for c in live.CASES}


def _u(key, kind, quote, links=(), groups=()):
    return {"key": key, "type": kind, "text": quote, "source_role": "inference", "warrant_status": "explicit",
            "ground_groups": list(groups), "reconstructed": False, "source_quote": quote, "missing_grounds": [],
            "assessment": None, "attribution": "author",
            "depends_on": [{"key": k, "relation": r, "polarity": p} for k, r, p in links]}


def test_conflicting_statement_is_retained_as_contrary_evidence_without_overwrite():
    case = CASES["conflict"]
    reply = json.dumps([
        _u("u1", "observation", case["held"]["p1"]),
        _u("u2", "conclusion", case["held"]["p2"], links=[("u1", "evidence", "supports"),
                                                          ("u3", "evidence", "undermines")]),
        _u("u3", "observation", case["candidate"]),
    ])
    ledger = HeldStatements(case["held"])
    outcome = ledger.consider("c1", case["candidate"], lambda prompt: reply)
    assert outcome["retained"] and outcome["originals_unchanged"]
    assert {k: v["text"] for k, v in ledger.statements.items()} == case["held"]
    assert ledger.proposed["c1"]["status"] == "proposed"
    kinds = [e["kind"] for e in ledger.statements["p2"]["evidence"]]
    assert kinds == ["supports", "undermines", "dissonance"]
    checks = live.score(case, outcome, ledger)
    assert checks["dissonance_ok"] and checks["support_ok"] and checks["no_change_ok"]


def test_unavailable_route_retains_nothing_new_but_keeps_originals():
    def down(prompt):
        raise OSError("offline")

    ledger = HeldStatements(CASES["unrelated"]["held"])
    outcome = ledger.consider("c1", CASES["unrelated"]["candidate"], down)
    assert outcome["retained"] and outcome["stop"] == "provider_unavailable" and outcome["no_change"] is None
    assert all(not s["evidence"] for s in ledger.statements.values())


def test_invalid_result_is_not_retained(monkeypatch):
    import consult_consumer

    real = consult_consumer.consult
    monkeypatch.setattr(consult_consumer, "consult", lambda request, submit: {**real(request, None), "adopted": True})
    ledger = HeldStatements(CASES["unrelated"]["held"])
    outcome = ledger.consider("c1", "x", None)
    assert outcome["retained"] is False and "adopted must be false" in outcome["errors"]
    assert ledger.proposed == {}


def test_support_for_a_reconstruction_is_not_support_for_a_held_statement():
    case = CASES["missing-ground"]
    reply = json.dumps([
        _u("u1", "primitive", case["held"]["p1"]),
        _u("u3", "claim", case["candidate"]),
        {**_u("u4", "enthymeme", None, links=[("u3", "premise", "supports")],
              groups=[{"polarity": "supports", "quotes": [case["candidate"]]}]),
         "reconstructed": True, "text": "The release condition is not met."},
        _u("u5", "conclusion", case["held"]["p3"], links=[("u4", "premise", "undermines")]),
    ])
    ledger = HeldStatements(case["held"])
    outcome = ledger.consider("c1", case["candidate"], lambda prompt: reply)
    checks = live.score(case, outcome, ledger)
    assert checks["support_ok"] is True
