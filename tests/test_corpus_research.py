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
