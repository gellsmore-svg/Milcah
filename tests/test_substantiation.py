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
