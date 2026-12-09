from milcah.extraction import (
    RuleBasedExtractor,
    build_extraction_prompt,
    classify_sentence,
    extract,
    parse_extraction_response,
    split_sentences,
)
from milcah.ingestion import ingest_text
from milcah.models import ReasoningUnitType


def test_classify_sentence_by_markers() -> None:
    assert classify_sentence("We assume space is continuous.")[0] == ReasoningUnitType.ASSUMPTION
    assert classify_sentence("Therefore identity is stable.")[0] == ReasoningUnitType.BRIDGE
    assert classify_sentence("We observe that the value drifts.")[0] == ReasoningUnitType.OBSERVATION
    assert classify_sentence("This must hold for the model.")[0] == ReasoningUnitType.COMMITMENT
    assert classify_sentence("In conclusion, the framework coheres.")[0] == ReasoningUnitType.CONCLUSION
    assert classify_sentence("By definition a vorton is a knot.")[0] == ReasoningUnitType.PRIMITIVE
    assert classify_sentence("Obviously the rest follows.")[0] == ReasoningUnitType.ENTHYMEME
    # a plain assertion with no markers is a claim
    unit_type, markers = classify_sentence("Matter is stable topology.")
    assert unit_type == ReasoningUnitType.CLAIM
    assert markers == []


def test_split_sentences() -> None:
    assert split_sentences("One. Two! Three?") == ["One.", "Two!", "Three?"]


def test_split_sentences_keeps_abbreviations() -> None:
    s = split_sentences("Dr. Smith disagrees. He cites Fig. 3 and p. 12.")
    assert len(s) == 2
    assert s[0].startswith("Dr.")
    s2 = split_sentences("Use e.g. remote work. It works.")
    assert len(s2) == 2


def test_classify_negation_and_collision() -> None:
    # Negation window: not a commitment / not an axiom / never assume
    assert classify_sentence("This does not necessarily follow from the premise.")[0] == ReasoningUnitType.CLAIM
    assert classify_sentence("That is not an axiom, it is a conjecture.")[0] == ReasoningUnitType.CLAIM
    assert classify_sentence("I never assume the reader knows this.")[0] == ReasoningUnitType.CLAIM
    # Earliest marker wins: "assume" before "measured"
    t, markers = classify_sentence(
        "We assume that measured output captures what matters about work."
    )
    assert t == ReasoningUnitType.ASSUMPTION
    assert "assume" in markers
    # Incidental everyday use should not over-type
    assert classify_sentence("The label is clearly printed on the box.")[0] == ReasoningUnitType.CLAIM
    assert classify_sentence("She left because it was raining.")[0] == ReasoningUnitType.CLAIM


def test_rule_based_extract_types_units_and_links_dependencies() -> None:
    text = (
        "We assume space is continuous. Matter is stable topology. "
        "Therefore identity is preserved."
    )
    fw = ingest_text(text, title="t")
    units = extract(fw)
    assert [u.type for u in units] == [
        ReasoningUnitType.ASSUMPTION,
        ReasoningUnitType.CLAIM,
        ReasoningUnitType.BRIDGE,
    ]
    # the bridge depends on the immediately preceding unit (the claim)
    bridge = units[-1]
    assert bridge.depends_on == [units[1].id]
    # markers are recorded as provenance
    assert "therefore" in bridge.markers
    # ids are stable across runs
    assert [u.id for u in extract(fw)] == [u.id for u in units]


def test_extract_default_is_rule_based() -> None:
    fw = ingest_text("A claim.", title="t")
    assert extract(fw) == RuleBasedExtractor().extract(fw)


def test_build_extraction_prompt_lists_types() -> None:
    fw = ingest_text("Matter is topology.", title="Vorton")
    prompt = build_extraction_prompt(fw)
    assert "observation" in prompt and "enthymeme" in prompt
    assert "Vorton" in prompt
    assert "JSON array" in prompt


def test_parse_extraction_response_filters_garbage() -> None:
    fw = ingest_text("x", title="t")
    raw = (
        'noise before ['
        '{"type": "claim", "text": "Matter is topology."},'
        '{"type": "bogus", "text": "dropped"},'
        '{"type": "assumption", "text": ""},'
        '{"type": "observation", "text": "We measured drift."}'
        '] noise after'
    )
    units = parse_extraction_response(raw, fw)
    assert [u.type for u in units] == [ReasoningUnitType.CLAIM, ReasoningUnitType.OBSERVATION]
    assert all(u.framework_id == fw.id and u.markers == ["llm"] for u in units)


def test_parse_extraction_response_handles_non_json() -> None:
    fw = ingest_text("x", title="t")
    assert parse_extraction_response("not json at all", fw) == []


def test_build_extraction_prompt_segment_excerpt() -> None:
    fw = ingest_text("the whole framework body", title="T")
    p = build_extraction_prompt(fw, text="just this excerpt")
    assert "just this excerpt" in p
    assert "EXCERPT" in p
    assert "the whole framework body" not in p  # only the excerpt, not the full text


def test_parse_extraction_response_tags_segment_index() -> None:
    fw = ingest_text("x", title="t")
    units = parse_extraction_response('[{"type":"claim","text":"a"}]', fw, segment_index=3)
    assert units[0].segment_index == 3


def test_grounded_response_preserves_joint_and_alternative_exact_quotes():
    import json

    framework = ingest_text("The log shows a pass. The inventory matches. A separate audit confirms both.", title="t")
    grounds = [["The log shows a pass.", "The inventory matches."], ["A separate audit confirms both."]]
    item = {"type": "conclusion", "text": "Readiness supported", "source_role": "inference",
            "warrant_status": "reconstructed", "ground_groups": grounds}
    unit, = parse_extraction_response(json.dumps([item]), framework, grounded=True)
    assert unit.metadata["ground_groups"] == grounds
    assert unit.metadata["warrant_status"] == "reconstructed"

    unverified, = parse_extraction_response(
        json.dumps([{**item, "ground_groups": [["No witness said this."]]}]), framework, grounded=True,
    )
    assert unverified.metadata == {"grounding_status": "unverified"}
    legacy, = parse_extraction_response(json.dumps([item]), framework)
    assert legacy.metadata == {}


# --- grounded links, offsets and reconstruction (2026-12-09) -----------------

def _grounded(items, text):
    import json

    framework = ingest_text(text, title="t")
    return parse_extraction_response(json.dumps(items), framework, segment_index=0, grounded=True)


def _unit(key, unit_type, text, links=(), groups=(), quote=None, reconstructed=False, role="inference"):
    return {"key": key, "type": unit_type, "text": text, "source_role": role,
            "warrant_status": "explicit", "ground_groups": list(groups),
            "depends_on": [{"key": k, "relation": r} for k, r in links],
            "source_quote": quote, "reconstructed": reconstructed}


def test_grounded_links_become_typed_directed_edges():
    text = "The log shows a pass. A pass justifies release. So release the package."
    premise, warrant, conclusion = _grounded([
        _unit("u1", "observation", "log shows a pass", quote="The log shows a pass."),
        _unit("u2", "bridge", "a pass justifies release", quote="A pass justifies release."),
        _unit("u3", "conclusion", "release", links=[("u1", "premise"), ("u2", "warrant")],
              quote="So release the package."),
    ], text)
    assert conclusion.depends_on == [premise.id, warrant.id]
    assert conclusion.metadata["relations"] == [
        {"target": premise.id, "relation": "premise"}, {"target": warrant.id, "relation": "warrant"}]
    assert premise.depends_on == [] and "relations" not in premise.metadata
    assert conclusion.metadata["source_span"] == {"quote": "So release the package.", "start": 48,
                                                  "end": 71, "status": "exact"}


def test_unresolvable_links_are_kept_not_dropped():
    text = "A. B."
    unit, other = _grounded([
        _unit("u1", "claim", "a", links=[("u9", "premise"), ("u1", "premise"), ("u2", "because")]),
        _unit("u2", "claim", "b"),
    ], text)
    assert unit.depends_on == []
    assert [entry["reason"] for entry in unit.metadata["unresolved_links"]] == [
        "unknown_key", "self_link", "bad_relation"]


def test_repeated_quote_needs_an_occurrence():
    text = "The test passed. The digest matched. The test passed."
    item = _unit("u1", "conclusion", "ready", groups=[["The test passed."]])
    ambiguous, = _grounded([item], text)
    span, = ambiguous.metadata["ground_spans"][0]
    assert span["status"] == "ambiguous" and span["start"] is None and span["occurrences"] == 2
    item["ground_groups"] = [[{"quote": "The test passed.", "occurrence": 2}]]
    exact, = _grounded([item], text)
    span, = exact.metadata["ground_spans"][0]
    assert (span["start"], span["end"], span["status"]) == (37, 53, "exact")
    assert exact.metadata["ground_groups"] == [["The test passed."]]
    item["ground_groups"] = [[{"quote": "The test passed.", "occurrence": 3}]]
    out_of_range, = _grounded([item], text)
    # The quote fails verification, but the unit keeps its key so links to it resolve.
    assert out_of_range.metadata == {"grounding_status": "unverified", "key": "u1"}


def test_alternative_and_joint_groups_get_offsets():
    text = "The receipt is authentic. The digest matches."
    unit, = _grounded([_unit("u1", "conclusion", "deliver",
                             groups=[["The receipt is authentic."], ["The digest matches."]])], text)
    assert [[(s["start"], s["end"]) for s in g] for g in unit.metadata["ground_spans"]] == [[(0, 25)], [(26, 45)]]


def test_reconstruction_stays_separate_from_stated_text():
    text = "The receipt is authentic. Release the package."
    implicit, claimed = _grounded([
        _unit("u1", "enthymeme", "An authentic receipt suffices for release", reconstructed=True),
        _unit("u2", "enthymeme", "Receipts suffice", reconstructed=True, quote="The receipt is authentic."),
    ], text)
    assert implicit.metadata["reconstructed"] is True and "source_span" not in implicit.metadata
    assert "source_status" not in implicit.metadata
    assert claimed.metadata["source_status"] == "reconstruction_claimed_quote"


def test_stated_unit_with_invented_quote_is_flagged():
    unit, = _grounded([_unit("u1", "claim", "x", quote="Nobody wrote this.")], "Something else.")
    assert unit.metadata["source_status"] == "quote_not_found" and unit.metadata["source_span"] is None


def test_grounded_prompt_asks_for_keys_links_and_occurrences():
    from milcah.extraction import build_extraction_prompt

    prompt = build_extraction_prompt(ingest_text("x", title="t"), grounded=True)
    for phrase in ("key (u1, u2", "depends_on", '"premise" | "warrant" | "evidence"', "occurrence",
                   "reconstructed", "source_quote"):
        assert phrase in prompt
    assert "depends_on" not in build_extraction_prompt(ingest_text("x", title="t"))


# --- opt-in rational polarity (M2.2) --------------------------------------------------------- #

def _polar(items, text, **kwargs):
    import json as _json

    framework = ingest_text(text, title="t")
    return parse_extraction_response(_json.dumps(items), framework, grounded=True, polarity=True, **kwargs)


def test_polarity_is_separate_from_direction_and_relation():
    text = "The log shows a pass. The second log shows a failure. So release the package."
    passed, failed, conclusion = _polar([
        _unit("u1", "observation", "log shows a pass", quote="The log shows a pass."),
        _unit("u2", "observation", "second log shows a failure", quote="The second log shows a failure."),
        {**_unit("u3", "conclusion", "So release the package.", quote="So release the package.",
                 groups=[{"polarity": "supports", "quotes": ["The log shows a pass."]},
                         {"polarity": "undermines", "quotes": ["The second log shows a failure."]}]),
         "depends_on": [{"key": "u1", "relation": "evidence", "polarity": "supports"},
                        {"key": "u2", "relation": "evidence", "polarity": "undermines"}]},
    ], text)
    assert conclusion.depends_on == [passed.id, failed.id]
    assert conclusion.metadata["relations"] == [
        {"target": passed.id, "relation": "evidence", "polarity": "supports"},
        {"target": failed.id, "relation": "evidence", "polarity": "undermines"}]
    assert conclusion.metadata["ground_polarities"] == ["supports", "undermines"]
    assert conclusion.metadata["ground_groups"] == [["The log shows a pass."], ["The second log shows a failure."]]


def test_omitted_link_polarity_is_unknown_and_bad_polarity_is_unresolved():
    text = "A. B. C."
    unit, _, _ = _polar([
        {**_unit("u1", "claim", "A.", quote="A."),
         "depends_on": [{"key": "u2", "relation": "premise"},
                        {"key": "u3", "relation": "premise", "polarity": "probably"}]},
        _unit("u2", "claim", "B.", quote="B."), _unit("u3", "claim", "C.", quote="C."),
    ], text)
    assert [r["polarity"] for r in unit.metadata["relations"]] == ["unknown"]
    assert [e["reason"] for e in unit.metadata["unresolved_links"]] == ["bad_polarity"]


def test_missing_ground_is_neither_support_nor_contrary_evidence():
    text = "The tests pass. The digest has not been checked. The release can proceed."
    unit, = _polar([{**_unit("u1", "conclusion", "The release can proceed.", quote="The release can proceed.",
                             groups=[{"polarity": "supports", "quotes": ["The tests pass."]}]),
                     "missing_grounds": [{"needed": "digest verification",
                                          "source_quote": "The digest has not been checked."},
                                         {"needed": "  "}],
                     "assessment": "Not supported while the digest is unchecked.", "attribution": "author"}], text)
    assert unit.metadata["ground_groups"] == [["The tests pass."]]
    assert unit.metadata["missing_grounds"] == [{"needed": "digest verification", "source_span": {
        "quote": "The digest has not been checked.", "start": 16, "end": 48, "status": "exact",
        "segment_index": 0}}]
    assert unit.text == "The release can proceed."
    assert unit.metadata["assessment"] == "Not supported while the digest is unchecked."
    assert unit.metadata["attribution"] == "author"


def test_polarity_group_with_bad_sign_is_unverified_but_keeps_assessment_apart():
    unit, = _polar([{**_unit("u1", "claim", "x", groups=[{"polarity": "maybe", "quotes": ["x"]}]),
                     "attribution": "someone"}], "x")
    assert unit.metadata["grounding_status"] == "unverified"
    assert unit.metadata["attribution"] == "unspecified" and unit.metadata["assessment"] is None


def test_within_disambiguates_a_repeated_quote_and_revision_is_recorded():
    from milcah.extraction import locate_quote, source_revision

    text = "Ana says the test passed. Ben says the test passed."
    assert locate_quote(text, {"quote": "the test passed", "within": "Ben says the test passed"}) == {
        "quote": "the test passed", "start": 35, "end": 50, "status": "exact"}
    assert locate_quote(text, {"quote": "the test passed", "within": "says the test passed"})["status"] == "ambiguous"
    assert locate_quote(text, {"quote": "the test passed", "within": "Cy says the test passed"}) is None
    assert locate_quote(text, {"quote": "failed", "within": "Ben says the test passed"}) is None
    unit, = _polar([_unit("u1", "claim", "x", quote="Ana says the test passed.")], text)
    assert unit.metadata["source_revision"] == source_revision(text)
    assert source_revision(text).startswith("sha256:") and len(source_revision(text)) == 71


def test_whole_document_spans_are_tagged_with_their_segment():
    text = "First paragraph holds A.\n\nSecond paragraph holds B."
    unit, = _polar([_unit("u1", "claim", "B", quote="Second paragraph holds B.",
                          groups=[{"polarity": "supports", "quotes": ["First paragraph holds A."]}])], text)
    assert unit.metadata["source_span"]["segment_index"] == 1
    assert unit.metadata["ground_spans"][0][0]["segment_index"] == 0


def test_polarity_is_opt_in_and_legacy_grounded_output_is_unchanged():
    text = "The log shows a pass. So release."
    items = [_unit("u1", "observation", "pass", quote="The log shows a pass."),
             _unit("u2", "conclusion", "release", links=[("u1", "premise")], quote="So release.")]
    import json as _json

    legacy = parse_extraction_response(_json.dumps(items), ingest_text(text, title="t"), grounded=True)
    assert legacy[1].metadata["relations"] == [{"target": legacy[0].id, "relation": "premise"}]
    for key in ("ground_polarities", "missing_grounds", "assessment", "attribution", "source_revision"):
        assert key not in legacy[1].metadata
    framework = ingest_text(text, title="t")
    assert "polarity" not in build_extraction_prompt(framework, grounded=True)
    assert "polarity" not in build_extraction_prompt(framework, polarity=True)  # needs grounded
    prompt = build_extraction_prompt(framework, grounded=True, polarity=True)
    for phrase in ('"supports"', '"undermines"', "missing_grounds", "assessment", "attribution", '"within"',
                   "MUST disambiguate"):
        assert phrase in prompt


def test_conflict_is_a_direct_undermining_link_only_with_polarity():
    import json as _json

    text = "The migration is safe. The migration is unsafe."
    items = [_unit("u1", "claim", "safe", quote="The migration is safe."),
             {**_unit("u2", "claim", "unsafe", quote="The migration is unsafe."),
              "depends_on": [{"key": "u1", "relation": "conflicts"}]}]
    safe, unsafe = _polar(items, text)
    assert unsafe.metadata["relations"] == [{"target": safe.id, "relation": "conflicts", "polarity": "undermines"}]
    assert unsafe.depends_on == [safe.id]
    items[1]["depends_on"] = [{"key": "u1", "relation": "conflicts", "polarity": "supports"}]
    _, wrong = _polar(items, text)
    assert [e["reason"] for e in wrong.metadata["unresolved_links"]] == ["bad_polarity"]
    legacy = parse_extraction_response(_json.dumps(items), ingest_text(text, title="t"), grounded=True)
    assert [e["reason"] for e in legacy[1].metadata["unresolved_links"]] == ["bad_relation"]
    assert '"conflicts"' in build_extraction_prompt(ingest_text(text, title="t"), grounded=True, polarity=True)
    assert "conflicts" not in build_extraction_prompt(ingest_text(text, title="t"), grounded=True)
