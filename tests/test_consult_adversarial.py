"""consult/2 hardening: malformed requests, adversarial result mutations, bearing (no model)."""

import copy
import json

import pytest

from milcah.consult import (
    CONTRACT, MAX_DETAIL_CHARS, consult, request_digest, validate_consult_result, validate_request,
)

REQUEST = {
    "request_id": "r1", "scope": {"mind": "m", "grant": "read"},
    "propositions": [
        {"id": "p1", "text": "The depot check found the seal intact.", "source": {"ref": "n:1", "revision": "a"}},
        {"id": "p2", "text": "The parcel can be released because the seal is intact.", "source": {"ref": "n:2"}},
    ],
    "candidate": {"id": "c1", "text": "The courier photographed a broken seal at the door.", "source": {"ref": "m:9"}},
}


def _unit(key, kind, quote, links=(), groups=(), missing=(), reconstructed=False, text=None, assessment=None):
    return {"key": key, "type": kind, "text": text or quote, "source_role": "inference", "warrant_status": "explicit",
            "ground_groups": list(groups), "reconstructed": reconstructed, "source_quote": quote,
            "missing_grounds": list(missing), "assessment": assessment, "attribution": "author",
            "depends_on": [{"key": k, "relation": r, "polarity": p} for k, r, p in links]}


P1, P2, C1 = (REQUEST["propositions"][0]["text"], REQUEST["propositions"][1]["text"], REQUEST["candidate"]["text"])
CONFLICT = json.dumps([
    _unit("u1", "observation", P1), _unit("u3", "observation", C1, links=[("u1", "conflicts", "undermines")]),
    _unit("u2", "conclusion", P2, links=[("u1", "evidence", "supports"), ("u3", "evidence", "undermines")],
          assessment="Contested."),
])


def _ok():
    result = consult(copy.deepcopy(REQUEST), lambda prompt: CONFLICT)
    assert validate_consult_result(result, REQUEST) == []
    return result


@pytest.mark.parametrize("bad", [
    None, 5, "x", [], {"request_id": "r"}, {"request_id": "r", "propositions": 5, "candidate": {"id": "c", "text": "B"}},
    {"request_id": "r", "propositions": [{"id": ["x"], "text": "A"}], "candidate": {"id": "c", "text": "B"}},
    {"request_id": "r", "propositions": [{"id": {"a": 1}, "text": "A"}], "candidate": {"id": "c", "text": "B"}},
    {"request_id": "r", "propositions": [{"id": "c", "text": "A"}], "candidate": {"id": "c", "text": "B"}},
    {"request_id": "r", "propositions": [], "candidate": {"id": "c", "text": "B"}, "max_model_calls": True},
    {"request_id": "r", "propositions": [], "candidate": {"id": "c", "text": "B"}, "max_model_calls": 2},
    {"request_id": "r", "propositions": [], "candidate": {"id": "c", "text": "B"}, "max_model_calls": -1},
    {"request_id": "r", "propositions": [], "candidate": {"id": "c", "text": "x" * 20_001}},
    {"request_id": "r", "propositions": [], "candidate": {"id": "c", "text": "B"}, "scope": float("nan")},
    {"request_id": "r", "propositions": [], "candidate": {"id": "c", "text": "B"}, "scope": {1, 2}},
])
def test_malformed_requests_stop_cleanly_and_validate(bad):
    calls = []
    result = consult(bad, lambda prompt: calls.append(prompt) or CONFLICT)
    assert calls == [] and result["stop"]["reason"] == "invalid_request"
    assert result["originals"] == [] and result["request_digest"] is None and result["adopted"] is False
    assert len(result["stop"]["detail"]) <= MAX_DETAIL_CHARS
    assert validate_request(bad) != []
    assert validate_consult_result(result, bad) == []


@pytest.mark.parametrize("result", [None, 5, "x", [], {}, {"stop": "done"}, {"stop": {"reason": "completed"}},
                                    {"stop": {"reason": "completed", "model_calls": 1}, "relations": [5]}])
def test_validator_never_raises_on_malformed_results(result):
    assert validate_consult_result(result, REQUEST) != []
    assert validate_consult_result(result, None) != []


MUTATIONS = {
    "missing original": lambda r: r["originals"].pop(),
    "duplicate original": lambda r: r["originals"].append(r["originals"][0]),
    "swapped original source": lambda r: r["originals"][0].update(source={"ref": "evil"}),
    "extra original metadata": lambda r: r["originals"][0].update(trusted=True),
    "swapped scope": lambda r: r.update(scope={"mind": "other"}),
    "swapped request id": lambda r: r.update(request_id="r2"),
    "swapped candidate id": lambda r: r.update(candidate_id="p1"),
    "replayed digest": lambda r: r.update(request_digest="sha256:" + "0" * 64),
    "false adopted": lambda r: r.update(adopted=True),
    "bool calls": lambda r: r["stop"].update(model_calls=True),
    "negative calls": lambda r: r["stop"].update(model_calls=-1),
    "over budget": lambda r: r["stop"].update(model_calls=2),
    "bad stop": lambda r: r["stop"].update(reason="done"),
    "long detail": lambda r: r["stop"].update(detail="x" * 1000),
    "bad relation": lambda r: r["relations"][0].update(relation="causes"),
    "supporting conflict": lambda r: [x.update(polarity="supports") for x in r["relations"] if x["relation"] == "conflicts"],
    "relation not object": lambda r: r["relations"].append("x"),
    "bad offsets": lambda r: r["relations"][0]["ground"].update(start=-1),
    "extra ref field": lambda r: r["relations"][0]["ground"].update(note="x"),
    "bad unknown unit": lambda r: r["unknowns"].append({"kind": "missing_ground", "needed": "x", "unit": {
        "proposition_id": "p1", "quote": "zz", "start": 0, "end": 2, "text_sha256": "x"}}),
    "bad unknown kind": lambda r: r["unknowns"].append({"kind": "vibes"}),
    "bad assessment unit": lambda r: r["assessments"][0]["unit"].update(proposition_id="p9"),
    "dissonance arity": lambda r: r["dissonance"].append({"between": [], "basis": "conflict"}),
    "dissonance basis": lambda r: r["dissonance"][0].update(basis="vibes"),
    "bearing invented": lambda r: r.update(bearing="certain"),
    "no_change contradicts bearing": lambda r: r.update(no_change=True),
    "contract downgrade": lambda r: r.update(contract="milcah.consult/1"),
    "relations not list": lambda r: r.update(relations={}),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_adversarial_mutations_are_rejected(name):
    tampered = copy.deepcopy(_ok())
    MUTATIONS[name](tampered)
    assert validate_consult_result(tampered, REQUEST) != [], name


def test_result_cannot_be_replayed_against_another_request():
    other = copy.deepcopy(REQUEST)
    other["propositions"][0]["source"]["revision"] = "b"
    assert any("request_digest" in e for e in validate_consult_result(_ok(), other))
    assert request_digest(REQUEST) != request_digest(other)


def test_provider_error_detail_is_sanitised():
    def leak(prompt):
        raise OSError("token=SECRET " + prompt)

    result = consult(REQUEST, leak)
    assert result["stop"] == {"reason": "provider_unavailable", "detail": "route raised OSError", "model_calls": 1}
    assert validate_consult_result(result, REQUEST) == []


def test_non_text_reply_and_parser_failure_are_controlled(monkeypatch):
    assert consult(REQUEST, lambda p: {"not": "text"})["stop"]["reason"] == "malformed_output"
    import milcah.consult as module

    monkeypatch.setattr(module, "parse_extraction_response", lambda *a, **k: 1 / 0)
    result = consult(REQUEST, lambda p: CONFLICT)
    assert result["stop"] == {"reason": "malformed_output", "detail": "parser raised ZeroDivisionError",
                              "model_calls": 1}
    assert validate_consult_result(result, REQUEST) == []


# --- bearing (B) --------------------------------------------------------------------

def _bearing(*units):
    result = consult(REQUEST, lambda p: json.dumps(list(units)))
    assert validate_consult_result(result, REQUEST) == []
    return result


def test_supporting_ground_group_only_bears():
    result = _bearing(_unit("u2", "conclusion", P2, groups=[{"polarity": "supports", "quotes": [C1]}]),
                      _unit("u3", "observation", C1))
    assert result["relations"] == [] and result["bearing"] == "bears" and result["no_change"] is False
    assert result["coverage"]["direct_held"] == ["p2"]


def test_indirect_path_through_a_reconstruction_bears():
    result = _bearing(_unit("u3", "observation", C1),
                      _unit("r1", "enthymeme", None, reconstructed=True, text="A broken seal means tampering",
                            links=[("u3", "premise", "supports")]),
                      _unit("u2", "conclusion", P2, links=[("r1", "premise", "undermines")]))
    assert result["bearing"] == "bears" and result["coverage"]["via_reconstruction_held"] == ["p2"]
    assert result["coverage"]["direct_held"] == []


def test_unknown_or_unresolved_candidate_is_incomplete_not_no_change():
    unknown = _bearing(_unit("u1", "observation", P1),
                       _unit("u3", "observation", C1, links=[("u9", "evidence", "supports")]))
    assert unknown["bearing"] == "incomplete" and unknown["no_change"] is None
    unplaced = _bearing(_unit("u1", "observation", P1), _unit("u2", "conclusion", P2))
    assert unplaced["coverage"]["candidate_located"] is False and unplaced["bearing"] == "incomplete"


def test_mixed_contrary_and_missing_bears():
    result = _bearing(_unit("u3", "observation", C1),
                      _unit("u2", "conclusion", P2, links=[("u3", "evidence", "undermines")],
                            missing=[{"needed": "who broke the seal", "source_quote": None}]))
    assert result["bearing"] == "bears" and result["stop"]["reason"] == "unresolved_dissonance"
    assert [u["kind"] for u in result["unknowns"]] == ["missing_ground"]


def test_unrelated_candidate_is_no_detected_bearing_with_stated_scope():
    result = _bearing(_unit("u1", "observation", P1), _unit("u2", "conclusion", P2, links=[("u1", "evidence", "supports")]),
                      _unit("u3", "observation", C1))
    assert result["bearing"] == "no_detected_bearing" and result["no_change"] is True
    assert "may exist" in result["coverage"]["scope"]


def test_contract_is_versioned():
    assert CONTRACT == "milcah.consult/2"
