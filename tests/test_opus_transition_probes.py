"""Independent probes of milcah.substantiation (Opus review of PR #23); no model."""
import json
from pathlib import Path

from milcah.consult import consult
from milcah.substantiation import inspect_transitions
from test_consult import _reply, _unit

CASES = json.loads((Path(__file__).resolve().parents[1] / "evaluation/opus-2026-12-10/waypoint-cases.json").read_text())
M5 = next(case for case in CASES["cases"] if case["id"] == "M5")["request"]
T1, T2 = M5["propositions"][1]["text"], M5["propositions"][2]["text"]


def test_probe_unaddressed_transition_is_indistinguishable_from_clean():
    """A reply that never addresses t2 still yields status 'examined' and an empty, clean-looking t2."""
    reply = _reply(
        _unit("u1", "observation", M5["propositions"][0]["text"]),
        _unit("u2", "conclusion", T1, links=[("u1", "evidence", "supports")],
              groups=[{"polarity": "supports", "quotes": [M5["propositions"][0]["text"]]}]),
    )
    result = consult(M5, lambda _: reply)
    scrutiny = inspect_transitions(result, M5, ["t1", "t2"])
    t1, t2 = scrutiny["transitions"]
    assert scrutiny["status"] == "examined"
    assert t1["relations"]
    empty = {key: t2[key] for key in ("relations", "grounds", "dissonance", "gaps", "assessments")}
    # Finding W1: nothing in the per-transition output says t2 was not examined.
    assert all(value == [] for value in empty.values())
    assert "examined" not in t2 and "coverage" not in t2


def test_probe_gap_and_dissonance_are_reported_together():
    reply = _reply(
        _unit("u1", "observation", M5["propositions"][0]["text"]),
        _unit("u2", "conclusion", T2, links=[("u1", "evidence", "supports"), ("u3", "evidence", "undermines")],
              groups=[{"polarity": "supports", "quotes": [M5["propositions"][0]["text"]]},
                      {"polarity": "undermines", "quotes": [M5["candidate"]["text"]]}],
              missing=[{"needed": "assessment of the other eleven controls", "source_quote": None}]),
        _unit("u3", "observation", M5["candidate"]["text"]),
    )
    result = consult(M5, lambda _: reply)
    t2, = inspect_transitions(result, M5, ["t2"])["transitions"]
    assert {r["polarity"] for r in t2["relations"]} == {"supports", "undermines"}
    assert t2["gaps"] and t2["gaps"][0]["needed"].startswith("assessment of the other")
