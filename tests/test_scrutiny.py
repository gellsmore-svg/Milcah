"""Every side is examined by the same measures, and what cannot be shown is not claimed."""

import copy
import json

import pytest

from milcah.scrutiny import ABOUT, CONTRACT, VECTOR, check_request, examine, guide

REQUEST = {"matter": "Whether the lake monster can be ruled out.", "depth": 3, "sides": [
    {"id": "keeper", "holder": "The lighthouse keeper", "claims": "Something large lives in the lake. My family has always known it."},
    {"id": "survey", "holder": None, "claims": "Sonar found nothing, so there is nothing there. Only what an instrument records is real."}]}


def premise(name, under, **about):
    return {"id": name, "under": under, "says": f"What {name} says.", "about": "existence", "basis": "inferred", "how_sure": "Likely, since the claim fails without it.",
            "otherwise": "The claim is left without its support.", "end": "rests here", "because": "Nothing further was found under it.", **about}


def standard(side):
    return {"side": side, "standard": "What counts is what was witnessed.", "establishes": "That it was reported.", "cannot": "That there is nothing else.",
            "on_itself": "It was not itself witnessed.", "on_the_others": "They fail it as well."}


def assessment(side):
    return {"side": side, **{name: f"Said of {name} in words." for name in VECTOR}}


@pytest.fixture
def whole():
    return {
        "premises": [premise("k1", "keeper", about="access"), premise("s1", "survey", about="method", basis="stated", quote="Only what an instrument records is real.", end="examined further"),
                     premise("s2", "s1", about="access", says="Whatever is there can be recorded by this instrument.")],
        "standards": [standard("keeper"), standard("survey")],
        "distinctions": [{"between": ["not observed", "not there"], "why": "The sonar has a range.", "run_together_in": "survey"}],
        "assessments": [assessment("keeper"), assessment("survey")],
        "outcome": {"state": "open", "account": "Neither the report nor the survey settles it.", "support": [{"by": "argument", "what": "The survey covers a third of the lake.", "source": "log"}],
                    "remains": "What lies below the range of the sonar.", "would_settle": "A survey of the deep part."}}


def test_an_even_examination_is_accepted_and_says_what_it_is_not(whole):
    found = examine(REQUEST, whole)
    assert found["accepted"] and found["finished"] and found["contract"] == CONTRACT and found["missing"] == []
    assert found["coverage"]["survey"] == {"premises": 2, "deepest": 2, "standard": True, "assessed": True}
    assert "neither truth" in found["standing"]
    json.dumps(found)


@pytest.mark.parametrize("part", ["premises", "standards", "assessments"])
@pytest.mark.parametrize("side", ["keeper", "survey"])
def test_neither_side_may_be_left_out_whichever_it_is(whole, part, side):
    whole[part] = [row for row in whole[part] if side not in (row.get("side"), row.get("under")) and row.get("under") != "s1"]
    whole["outcome"]["state"] = "one side better supported"
    found = examine(REQUEST, whole)
    assert not found["finished"] and any(text.startswith(side) for text in found["missing"])
    assert any("cannot be concluded" in text for text in found["problems"])


def test_a_premise_is_not_put_into_anybodys_mouth(whole):
    for about, said in (({"basis": "stated", "quote": "I believe in monsters."}, "exact words"), ({"basis": "stated"}, "exact words"),
                        ({"held_by": "The lighthouse keeper"}, "never put down to anybody"), ({"how_sure": None}, "how_sure"), ({"how_sure": "90%"}, "how_sure")):
        judgement = copy.deepcopy(whole)
        judgement["premises"][0] |= about
        found = examine(REQUEST, judgement)
        assert not found["accepted"] and any(said in text for text in found["problems"]), about


def test_numbers_do_not_stand_in_for_reasons(whole):
    for part, name, value in (("assessments", "confidence", "0.85"), ("assessments", "confidence", "I would say 85% sure."), ("assessments", "logic", "8/10"), ("assessments", "confidence", "Confidence of about 0.8, given the log."), ("standards", "cannot", "3")):
        judgement = copy.deepcopy(whole)
        judgement[part][1][name] = value
        assert any("without scores" in text for text in examine(REQUEST, judgement)["problems"]), value


    whole["assessments"][1]["assumptions"] = "The survey covered 30% of the lake, 3 days in 2019, which it did not say."  # a measured quantity
    assert examine(REQUEST, whole)["accepted"]


def test_reasoning_in_a_circle_has_to_be_owned(whole):
    whole["premises"][1]["under"] = "s2"
    assert any("supports itself" in text for text in examine(REQUEST, whole)["problems"])
    whole["premises"][1]["under"] = "survey"
    whole["premises"][2] |= {"end": "repeats", "repeats": "s1", "because": "It says the same in other words."}
    assert examine(REQUEST, whole)["accepted"]


def test_consensus_and_preference_settle_nothing_by_themselves(whole):
    whole["outcome"] |= {"state": "one side better supported", "support": [{"by": "consensus", "what": "Most surveyors agree."}, {"by": "preference", "what": "They would rather it were so."}]}
    assert any("other than how many" in text for text in examine(REQUEST, whole)["problems"])
    whole["outcome"]["support"].append({"by": "observation", "what": "The deep part was dredged."})
    assert examine(REQUEST, whole)["accepted"]


def test_what_is_deferred_stays_in_view_and_forbids_a_claim_that_nothing_remains(whole):
    whole["premises"][2] |= {"end": "deferred", "reopen_when": "The range of the instrument is known."}
    del whole["outcome"]["remains"]
    found = examine(REQUEST, whole)
    assert found["deferred"][0]["reopen_when"] == "The range of the instrument is known." and any("remains" in text for text in found["problems"])


def test_it_is_carried_on_in_a_later_round_by_whoever_takes_it_up(whole):
    first = examine(REQUEST, {"premises": whole["premises"][:1], "standards": whole["standards"][:1]})
    assert first["accepted"] and not first["finished"] and "survey: what it takes for granted" in first["missing"]
    first = json.loads(json.dumps(first))  # as when it was kept, and another model reads it
    asked = guide(REQUEST, first)
    assert asked["so_far"]["premises"][0]["id"] == "k1" and asked["still_to_do"] == first["missing"]
    second = examine(REQUEST, {name: rows for name, rows in whole.items() if name != "premises"} | {"premises": whole["premises"][1:]}, first)
    assert second["finished"] and second["rounds"] == 2 and len(second["judgement"]["premises"]) == 3


def test_a_faulty_round_does_not_spoil_what_was_kept(whole):
    first = examine(REQUEST, whole)
    second = examine(REQUEST, {"premises": [premise("k2", "nowhere")]}, first)
    assert not second["accepted"] and second["judgement"] == first["judgement"] and second["rounds"] == 1
    with pytest.raises(ValueError, match="another matter"):
        examine({**REQUEST, "matter": "Something else."}, whole, first)


def test_the_depth_is_bounded_and_uneven_digging_is_remarked(whole):
    whole["premises"] += [premise("s3", "s2")]
    whole["premises"][2]["end"] = "examined further"
    found = examine(REQUEST, whole)
    assert found["accepted"] and "keeper" in found["notes"][0]
    whole["premises"] += [premise("s4", "s3")]
    assert any("deeper than 3" in text for text in examine(REQUEST, whole)["problems"])


def test_a_request_needs_sides_and_the_guide_covers_every_measure():
    assert check_request({"matter": "x", "sides": [REQUEST["sides"][0]]}) and check_request(None) and check_request({**REQUEST, "depth": 9})
    asked = guide(REQUEST)
    assert set(asked["about"]) == set(ABOUT) and set(asked["measures"]) == set(VECTOR)
    for wrong in (None, [], {"premises": "x"}, {"else": 1}, {"premises": [None, 3, {"id": 4}], "standards": ["x"], "distinctions": [1], "outcome": "x"}):
        assert examine(REQUEST, wrong)["accepted"] is False
