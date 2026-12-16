"""Research records keep disagreement and do not treat coverage as truth."""

from __future__ import annotations

import pytest

from milcah.corpus_research import ResearchError, examine, record_decision


def _packet():
    return {
        "question": "What does this lexical entity contribute in the cited occurrences?",
        "evidence_total": 2,
        "evidence_ids": ["occ-1", "occ-2"],
        "evidence_ids_complete": True,
        "coverage": {"examined": 2, "total": 2},
        "constraints": ["coverage is not a probability"],
    }


def _examiner(codified):
    def examine_packet(_packet):
        return {
            "codified": codified,
            "rationale": "cited the supplied ids",
            "evidence_ids_cited": ["occ-1"],
            "counterexamples": [],
            "unresolved": [],
            "assumptions": ["one sense unless shown otherwise"],
        }

    return examine_packet


def test_disagreement_is_preserved_and_not_voted_away():
    report = examine(
        _packet(),
        examiners=[_examiner("alpha"), _examiner("beta")],
        identities=["agent-a", "agent-b"],
    )
    assert report["disagreement"] is True
    assert report["resolved"] is False
    assert report["resolution_by_vote"] is False
    assert report["agreement_is_not_truth"] is True
    assert report["coverage_is_not_probability"] is True
    assert report["distinct_codified"] == ["alpha", "beta"]
    assert report["dissonance"]


def test_repeated_callable_is_not_independent_convergence():
    examiner = _examiner("alpha")
    report = examine(_packet(), examiners=[examiner, examiner], identities=["run-1", "run-2"])
    assert report["repeated_examiner"] is True
    assert report["disagreement"] is False
    assert report["resolved"] is False


def test_named_evidence_keeps_its_source_wording():
    packet = _packet()
    packet["occurrences"] = [
        {"occurrence_id": "occ-1", "reference": "Gen.1.1", "surface": "בָּרָ֣א", "morph_raw": "HVqp3ms"},
        {"occurrence_id": "occ-2", "reference": "Gen.1.3", "surface": "בָּרָ֣א"},
    ]
    seen = {}

    def examiner(supplied):
        seen["surfaces"] = [item["surface"] for item in supplied["occurrences"]]
        assert supplied["retrieval_is_not_examination"] is True
        return {"codified": "a fixture reading", "evidence_ids_cited": ["occ-1"]}

    examine(packet, examiners=[examiner], identities=["agent"])
    assert seen["surfaces"] == ["בָּרָ֣א", "בָּרָ֣א"]
    bare = dict(packet)
    bare["occurrences"] = [{"occurrence_id": "occ-1", "reference": "Gen.1.1", "surface": ""}]
    with pytest.raises(ResearchError, match="source surface"):
        examine(bare, examiners=[examiner], identities=["agent"])


def test_verse_context_reaches_the_examiner():
    packet = _packet()
    packet["lexical_id"] = "lex:hbo:1254a"
    packet["semantic_definitions"] = [{"definition_id": "def:fixture", "wording_available": False}]
    packet["dissonant_occurrence_ids"] = []
    packet["occurrences"] = [
        {
            "occurrence_id": "occ-1",
            "reference": "Gen.1.1",
            "surface": "בָּרָ֣א",
            "context": {"available": True, "before": ["בְּרֵאשִׁ֖ית"], "after": ["אֱלֹהִ֑ים"], "position": 1, "verse_length": 3},
        },
        {"occurrence_id": "occ-2", "reference": "Gen.1.3", "surface": "בָּרָ֣א"},
    ]
    seen = {}

    def examiner(supplied):
        seen["lexical_id"] = supplied["lexical_id"]
        seen["before"] = supplied["occurrences"][0]["context"]["before"]
        seen["definitions"] = supplied["semantic_definitions"]
        assert supplied["occurrences"][1].get("context") is None
        assert supplied["dissonant_occurrence_ids"] == []
        return {"codified": None}

    examine(packet, examiners=[examiner], identities=["agent"])
    assert seen["lexical_id"] == "lex:hbo:1254a"
    assert seen["before"] == ["בְּרֵאשִׁ֖ית"]
    assert seen["definitions"][0]["definition_id"] == "def:fixture"


def test_citing_evidence_does_not_count_as_examination():
    packet = _packet()

    def citer(_packet):
        return {"codified": None, "evidence_ids_cited": ["occ-1"], "rationale": "named in the result only"}

    report = examine(packet, examiners=[citer], identities=["citer"])
    assert report["examiners"][0]["evidence_ids_cited"] == ("occ-1",)
    assert report["examiners"][0]["examination_was_stated"] is False
    assert report["examined_occurrence_ids"] == []
    assert report["examination_coverage"]["examined"] == 0
    assert report["examination_coverage"]["unexamined"] == packet["evidence_total"]
    assert report["citation_is_not_examination"] is True

    def reader(_packet):
        return {
            "codified": None,
            "examined_occurrence_ids": ["occ-1"],
            "examination_group": "one occurrence was read; the other stays unexamined",
        }

    read = examine(packet, examiners=[reader], identities=["reader"])
    assert read["examined_occurrence_ids"] == ["occ-1"]
    assert read["unexamined_occurrence_ids"] == ["occ-2"]
    assert read["examination_coverage"]["examined"] == 1
    assert read["examiners"][0]["examination_group"].startswith("one occurrence")

    def missing(_packet):
        return {"codified": None, "examined_occurrence_ids": ["occ-missing"]}

    with pytest.raises(ResearchError, match="not in the packet"):
        examine(packet, examiners=[missing], identities=["missing"])

    def grouped(_packet):
        return {"codified": None, "examination_group": "a label with no occurrences"}

    with pytest.raises(ResearchError, match="without the occurrences"):
        examine(packet, examiners=[grouped], identities=["grouped"])


def test_meaning_without_evidence_is_rejected():
    def empty(_packet):
        return {"codified": "a meaning", "evidence_ids_cited": []}

    with pytest.raises(ResearchError, match="without citing"):
        examine(_packet(), examiners=[empty], identities=["agent"])


def test_truth_claim_is_rejected():
    def claims_truth(_packet):
        return {"codified": "a meaning", "evidence_ids_cited": ["occ-1"], "declares_truth": True}

    with pytest.raises(ResearchError, match="truth"):
        examine(_packet(), examiners=[claims_truth], identities=["agent"])


def test_decision_record_requires_a_rationale_and_does_not_vote():
    with pytest.raises(ResearchError):
        record_decision(_packet(), authority="researcher", rationale="  ", codified=None, evidence_ids_cited=[])
    record = record_decision(
        _packet(),
        authority="researcher",
        rationale="The cited occurrence fits the wording, and occ-2 is still open.",
        codified="a working wording",
        evidence_ids_cited=["occ-1"],
        unresolved=["occ-2"],
    )
    assert record["established_truth"] is False
    assert record["resolution_by_vote"] is False
    assert record["unresolved"] == ("occ-2",)
    assert record["examination_was_stated"] is False
    assert record["examined_occurrence_ids"] == []
    assert record["citation_is_not_examination"] is True
    assert record["coverage"]["examined"] == 2
    assert record["examination_coverage"]["examined"] == 0
    assert record["examination_coverage"]["unexamined"] == 2
    assert record["unexamined_occurrence_ids"] is None


def test_a_stored_decision_examines_only_the_ids_it_lists():
    record = record_decision(
        _packet(),
        authority="researcher",
        rationale="The first occurrence was read. The second was not.",
        codified=None,
        evidence_ids_cited=["occ-1"],
        examined_occurrence_ids=["occ-1"],
        examination_group="the named occurrence was read",
    )
    assert record["examination_was_stated"] is True
    assert record["examined_occurrence_ids"] == ["occ-1"]
    assert record["unexamined_occurrence_ids"] == ["occ-2"]
    assert record["examination_coverage"]["examined"] == 1
    assert record["examination_coverage"]["coverage_is_not_probability"] is True
    assert record["codified"] is None
    assert record["established_truth"] is False

    with pytest.raises(ResearchError, match="not in the packet"):
        record_decision(
            _packet(),
            authority="researcher",
            rationale="an id outside the packet",
            codified=None,
            evidence_ids_cited=[],
            examined_occurrence_ids=["occ-missing"],
        )
    with pytest.raises(ResearchError, match="needs the occurrences"):
        record_decision(
            _packet(),
            authority="researcher",
            rationale="a group without occurrences",
            codified=None,
            evidence_ids_cited=[],
            examined_occurrence_ids=[],
            examination_group="a label with no occurrences",
        )


def _wide_packet():
    ids = [f"occ-{number}" for number in range(1, 6)]
    return {**_packet(), "evidence_total": 5, "evidence_ids": ids}


def _pattern(**changes):
    return {
        "mode": "shared_pattern",
        "occurrence_ids": ["occ-2", "occ-3"],
        "pattern": "the same fixed phrase",
        "rationale": "the phrase is word for word the same",
        "limits": "says nothing about the phrase's own context in each place",
        "read_directly": ["occ-1"],
        "exceptions": ["occ-4"],
        **changes,
    }


def _decide(**changes):
    values = {
        "authority": "examiner-a",
        "rationale": "read and compared",
        "codified": None,
        "evidence_ids_cited": ["occ-1"],
        **changes,
    }
    return record_decision(_wide_packet(), **values)


def test_a_pattern_is_not_counted_as_direct_reading():
    decision = _decide(
        examinations=[{"mode": "direct", "occurrence_ids": ["occ-1"]}, _pattern()]
    )
    assert decision["examination_modes"] == {
        "total": 5,
        "direct": 1,
        "shared_pattern": 2,
        "unexamined": 2,
        "coverage_is_not_probability": True,
    }
    assert decision["unexamined_occurrence_ids"] == ["occ-4", "occ-5"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"limits": ""}, "needs its limits"),
        ({"read_directly": []}, "read directly"),
        ({"read_directly": ["occ-5"]}, "not a direct examination"),
        ({"exceptions": ["occ-2"]}, "also calls an exception"),
        ({"occurrence_ids": ["occ-1"]}, "more than once"),
        ({"occurrence_ids": ["occ-9"]}, "not in the packet"),
    ],
)
def test_a_pattern_without_its_grounds_is_refused(changes, message):
    with pytest.raises(ResearchError, match=message):
        _decide(examinations=[{"mode": "direct", "occurrence_ids": ["occ-1"]}, _pattern(**changes)])


def test_a_finding_keeps_the_evidence_against_it():
    finding = {
        "claim": "the phrase always names the place",
        "kind": "inference",
        "standing": "dissonant",
        "supporting": ["occ-1"],
        "opposing": ["occ-4"],
        "warrant": "occ-1 names it outright",
    }
    decision = _decide(findings=[finding], semantic_revision_ids=["lexicon:one:abc"], methodology="m1")
    assert decision["findings"][0]["opposing"] == ["occ-4"]
    assert decision["semantic_revision_ids"] == ["lexicon:one:abc"]
    with pytest.raises(ResearchError, match="opposing evidence"):
        _decide(findings=[{**finding, "standing": "substantiated"}])
    with pytest.raises(ResearchError, match="needs the evidence against it"):
        _decide(findings=[{**finding, "opposing": []}])
    with pytest.raises(ResearchError, match="warrant"):
        _decide(findings=[{**finding, "standing": "substantiated", "opposing": [], "warrant": ""}])


def test_an_examiner_result_carries_modes_and_findings():
    def examiner(_packet):
        return {
            "codified": None,
            "evidence_ids_cited": [],
            "examinations": [{"mode": "direct", "occurrence_ids": ["occ-1", "occ-5"]}],
            "findings": [{"claim": "unclear", "kind": "perception", "standing": "open"}],
        }

    report = examine(_wide_packet(), [examiner], ["examiner-a"])
    assert report["examined_occurrence_ids"] == ["occ-1", "occ-5"]
    assert report["examiners"][0]["examination_modes"]["unexamined"] == 3
    assert report["examiners"][0]["findings"][0]["standing"] == "open"


def test_an_earlier_decision_shape_is_unchanged():
    decision = _decide(examined_occurrence_ids=["occ-1"])
    assert not {"examinations", "findings", "methodology", "semantic_revision_ids"} & set(decision)
