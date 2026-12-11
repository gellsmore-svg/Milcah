"""Advisory applicability/sufficiency qualifiers (M2.7; Opus #24 W3). No model."""
from milcah.consult import consult, validate_consult_result
from milcah.substantiation import inspect_transitions
from test_consult import REQUEST, _reply, _unit


def _qualified(unit, **fields):
    return {**unit, **fields}


def test_qualifiers_are_advisory_and_restricted_to_known_values():
    reply = _reply(
        _unit("u1", "observation", REQUEST["propositions"][0]["text"]),
        _qualified(_unit("u2", "conclusion", REQUEST["propositions"][1]["text"], links=[("u1", "evidence", "supports")],
                         groups=[{"polarity": "supports", "quotes": [REQUEST["propositions"][0]["text"]]}],
                         assessment="The depot check predates delivery."),
                   applicability="limited", sufficiency="insufficient", scope="only up to the depot"),
    )
    result = consult(REQUEST, lambda _: reply)
    assert validate_consult_result(result, REQUEST) == []
    entry, = [a for a in result["assessments"] if a["unit"].get("proposition_id") == "p2"]
    assert (entry["applicability"], entry["sufficiency"], entry["scope"], entry["advisory"]) == (
        "limited", "insufficient", "only up to the depot", True)
    transition, = inspect_transitions(result, REQUEST, ["p2"])["transitions"]
    assert transition["assessments"][0]["sufficiency"] == "insufficient"


def test_unknown_when_not_assessed_or_not_an_allowed_value():
    reply = _reply(
        _unit("u1", "observation", REQUEST["propositions"][0]["text"]),
        _qualified(_unit("u2", "conclusion", REQUEST["propositions"][1]["text"], links=[("u1", "evidence", "supports")],
                         assessment="Plausible."), applicability="certainly", sufficiency=0.9),
    )
    result = consult(REQUEST, lambda _: reply)
    entry, = [a for a in result["assessments"] if a["unit"].get("proposition_id") == "p2"]
    # Not assessed (or not an allowed value): no qualifier is attached, which consumers read as unknown.
    assert not {"applicability", "sufficiency", "scope"} & set(entry)


def test_validation_rejects_invented_qualifier_values():
    result = consult(REQUEST, lambda _: _reply(_unit("u1", "observation", REQUEST["propositions"][0]["text"],
                                                    assessment="Fine.")))
    result["assessments"][0]["sufficiency"] = "proven"
    assert any("sufficiency" in error for error in validate_consult_result(result, REQUEST))


def test_scope_only_is_preserved_and_invalid_outer_scope_is_rejected():
    unit = _qualified(_unit("u1", "observation", REQUEST["propositions"][0]["text"]), scope="Depot only")
    result = consult(REQUEST, lambda _: _reply(unit))
    entry, = result["assessments"]
    assert entry["scope"] == "Depot only"
    assert validate_consult_result(result, REQUEST) == []
    entry["scope"] = {"scope": "forged shape"}
    assert any("scope must be text" in error for error in validate_consult_result(result, REQUEST))
