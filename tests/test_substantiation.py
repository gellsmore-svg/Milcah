import pytest

from milcah.consult import consult
from milcah.substantiation import inspect_transitions
from test_consult import CONFLICT_REPLY, REQUEST, _reply, _unit


def test_support_dissonance_and_gap_can_coexist_in_one_transition():
    result = consult(REQUEST, lambda _: CONFLICT_REPLY)
    scrutiny = inspect_transitions(result, REQUEST, ["p2"])
    transition, = scrutiny["transitions"]
    assert scrutiny["status"] == "examined"
    assert transition["transition"]["source"] == REQUEST["propositions"][1]["source"]
    assert {item["polarity"] for item in transition["relations"]} == {"supports", "undermines"}
    assert transition["dissonance"]
    assert transition["gaps"][0]["needed"] == "when the seal broke"
    transition["transition"]["source"].clear()
    assert result["originals"][1]["source"]


def test_gap_without_dissonance_and_unavailable_without_no_change():
    reply = _reply(_unit("u1", "conclusion", REQUEST["propositions"][1]["text"],
                         missing=[{"needed": "release procedure", "source_quote": None}]))
    result = consult(REQUEST, lambda _: reply)
    scrutiny = inspect_transitions(result, REQUEST, ["p2", "c1"])
    release, photograph = scrutiny["transitions"]
    assert release["gaps"][0]["needed"] == "release procedure"
    assert release["dissonance"] == release["grounds"] == photograph["gaps"] == []
    unavailable = inspect_transitions(consult(REQUEST, None), REQUEST, ["p2"])
    assert unavailable["status"] == "unavailable"
    assert unavailable["coverage"] is None


def test_checked_result_and_explicit_scope_are_required():
    result = consult(REQUEST, lambda _: CONFLICT_REPLY)
    with pytest.raises(ValueError, match="distinct and supplied"):
        inspect_transitions(result, REQUEST, ["p2", "p2"])
    with pytest.raises(ValueError, match="Invalid consultation"):
        inspect_transitions(result, {**REQUEST, "request_id": "different"}, ["p2"])


def test_analogy_with_a_missing_bridge_does_not_become_a_contradiction():
    request = {**REQUEST, "propositions": [
        {"id": "p1", "text": "In the finite model the coupled law preserves agreement."},
        {"id": "p2", "text": "The finite-model result is sufficient to identify a physical mechanism."},
    ], "candidate": {"id": "c1", "text": "The model omits a measured link to the physical substrate."}}
    p1, p2 = (p["text"] for p in request["propositions"])
    c1 = request["candidate"]["text"]
    units = [
        _unit("model", "observation", p1),
        _unit("claim", "conclusion", p2, links=[
            ("model", "evidence", "supports"), ("limit", "evidence", "undermines")],
            missing=[{"needed": "an adequate observation discriminating physical mechanisms", "source_quote": c1}]),
        _unit("limit", "observation", c1),
    ]
    units[1].update({"applicability": "limited", "sufficiency": "insufficient", "scope": "finite model"})
    result = consult(request, lambda _: _reply(*units))
    review, = inspect_transitions(result, request, ["p2"])["transitions"]
    assert review["direct_conflicts"] == []
    assert review["defeaters"][0]["basis"] == "undermining_relation"
    assert review["gaps"][0]["source"]["proposition_id"] == "c1"
    assert review["assessments"][0]["sufficiency"] == "insufficient"
    assert review["assessments"][0]["scope"] == "finite model"
    assert result["adopted"] is False
