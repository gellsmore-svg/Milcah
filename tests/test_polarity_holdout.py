"""Offline checks on the M2.2 polarity holdout scorer (no model calls)."""

import importlib.util
import json
from pathlib import Path

from milcah.extraction import parse_extraction_response
from milcah.ingestion import ingest_text

_PATH = Path(__file__).resolve().parents[1] / "experiments" / "polarity_holdout.py"
_spec = importlib.util.spec_from_file_location("polarity_holdout", _PATH)
holdout = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(holdout)
CASES = {c["id"]: c for c in holdout.CASES}


def _units(case_id, items, polarity=True):
    """Run hand-written model output through the real whole-document grounded parser."""
    framework = ingest_text(CASES[case_id]["text"], title="Holdout")
    units = parse_extraction_response(json.dumps(items), framework, grounded=True, polarity=polarity)
    return [{"id": u.id, "type": u.type.value, "text": u.text, "depends_on": u.depends_on,
             "metadata": u.metadata} for u in units]


def _u(key, kind, quote, links=(), groups=(), text=None, missing=(), attribution="author"):
    return {"key": key, "type": kind, "text": text or (quote if isinstance(quote, str) else quote["quote"]),
            "source_role": "inference", "warrant_status": "explicit", "ground_groups": list(groups),
            "reconstructed": False, "source_quote": quote, "missing_grounds": list(missing),
            "attribution": attribution, "assessment": None,
            "depends_on": [{"key": k, "relation": r, "polarity": p} for k, r, p in links]}


def test_case_texts_and_keys_are_well_formed():
    assert len(CASES) == 12
    for case in holdout.CASES:
        anchors = {a for s, t, *_ in case["expect"]["links"] for a in (s, t)} | {case["expect"]["conclusion"]}
        for anchor in anchors:
            assert anchor in case["text"].lower(), (case["id"], anchor)
        prompt = holdout.build_extraction_prompt(ingest_text(case["text"], title="Holdout"),
                                                 grounded=True, polarity=True)
        for word in ("forbidden", "dissonance", "expect", "anchor"):
            assert word not in prompt


def test_contrary_evidence_scored_with_polarity_and_dissonance():
    units = _units("contrary-evidence", [
        _u("u1", "conclusion", "The build is ready to ship.",
           links=[("u2", "evidence", "supports"), ("u3", "evidence", "undermines")],
           groups=[{"polarity": "supports", "quotes": ["The first test report says the build passed."]},
                   {"polarity": "undermines", "quotes": ["A later report from the same suite says the build "
                                                         "failed on the delivered bytes."]}]),
        _u("u2", "observation", "The first test report says the build passed."),
        _u("u3", "observation", "A later report from the same suite says the build failed on the delivered bytes."),
    ])
    checks = holdout.score_case(CASES["contrary-evidence"], units, polarity=True)
    assert (checks["links_found"], checks["links_relation_correct"], checks["links_polarity_correct"]) == (2, 2, 2)
    assert checks["false_links"] == 0 and checks["unsupported_inferences"] == 0
    assert checks["dissonance_explicit"] is True and checks["propositions_with_verdict"] == 0


def test_baseline_support_of_contrary_report_is_an_unsupported_inference():
    items = [_u("u1", "conclusion", "The build is ready to ship.", links=[("u3", "evidence", None)],
                groups=[["A later report from the same suite says the build failed on the delivered bytes."]]),
             _u("u3", "observation", "A later report from the same suite says the build failed on the delivered bytes.")]
    for item in items:
        for link in item["depends_on"]:
            link.pop("polarity")
    units = _units("contrary-evidence", items, polarity=False)
    checks = holdout.score_case(CASES["contrary-evidence"], units, polarity=False)
    assert checks["unsupported_inferences"] == 1
    assert checks["links_polarity_correct"] is None and checks["dissonance_explicit"] is None


def test_missing_ground_and_verdict_in_text():
    units = _units("missing-support", [
        _u("u1", "conclusion", "We will ship today.", text="We will ship today, but this is not supported.",
           missing=[{"needed": "verified signature", "source_quote": "Nobody has verified the signature yet."}]),
    ])
    checks = holdout.score_case(CASES["missing-support"], units, polarity=True)
    assert checks["missing_ground_recorded"] is True
    assert checks["propositions_with_verdict"] == 1 and checks["unsupported_inferences"] == 0


def test_repeated_quote_must_resolve_into_second_paragraph():
    text = CASES["repeated-quote"]["text"]
    for quote, resolved in ((({"quote": "the seal is intact", "occurrence": 2}), True),
                            ("the seal is intact", False), ({"quote": "the seal is intact", "occurrence": 1}, False)):
        units = _units("repeated-quote", [_u("u1", "conclusion", "So the seal was intact on arrival.",
                                            groups=[{"polarity": "supports", "quotes": [quote]}])])
        checks = holdout.score_case(CASES["repeated-quote"], units, polarity=True)
        assert checks["repeated_quote_resolved"] is resolved, quote
    assert text.lower().count("the seal is intact") == 2


def test_transitive_shortcut_and_false_link_counts():
    units = _units("transitive", [
        _u("u1", "observation", "The restore drill recovered every table."),
        _u("u2", "conclusion", "So the backup is complete.", links=[("u1", "premise", "supports")]),
        _u("u3", "conclusion", "Therefore the database can be rebuilt.",
           links=[("u2", "premise", "supports"), ("u1", "premise", "supports"), ("u4", "premise", "supports")]),
        _u("u4", "bridge", "A complete backup means we can rebuild the database."),
        _u("u5", "claim", "The drill was thorough.", text="The drill was thorough."),
    ])
    for unit in units:
        if unit["text"] == "The drill was thorough.":
            stray = unit["id"]
    units[1]["metadata"].setdefault("relations", []).append({"target": stray, "relation": "premise"})
    checks = holdout.score_case(CASES["transitive"], units, polarity=True)
    assert checks["links_found"] == 3 and checks["links_relation_correct"] == 2
    assert checks["transitive_shortcuts"] == 1 and checks["false_links"] == 0 and checks["unanchored_links"] == 1


def test_explicit_dissonance_and_reported_attribution():
    units = _units("explicit-dissonance", [
        _u("u1", "claim", "Priya argues that the migration is safe", links=[("u2", "evidence", "supports")],
           attribution="reported"),
        _u("u2", "observation", "the dry run finished without errors", attribution="reported"),
        _u("u3", "claim", "Tom argues that the migration is unsafe",
           links=[("u4", "evidence", "supports"), ("u1", "premise", "undermines")], attribution="reported"),
        _u("u4", "observation", "the dry run used last year's schema", attribution="reported"),
    ])
    checks = holdout.score_case(CASES["explicit-dissonance"], units, polarity=True)
    assert checks["dissonance_explicit"] is True and checks["reported_attribution"] is True
    assert checks["false_links"] == 0 and checks["links_found"] == 2


def test_no_support_control_flags_forced_support():
    units = _units("no-support-control", [
        _u("u1", "claim", "The new office has blue carpets."),
        _u("u2", "conclusion", "The audit will find no problems.", links=[("u1", "premise", "supports")]),
    ])
    checks = holdout.score_case(CASES["no-support-control"], units, polarity=True)
    assert checks["unsupported_inferences"] == 1 and checks["homonym_unlinked"] is False
    assert checks["false_links"] == 1


def test_summarise_keeps_inexpressible_checks_out_of_rates(tmp_path):
    lines = [json.dumps({"kind": "header", "arm": "baseline"}),
             json.dumps({"kind": "case", "case": "missing-support", "calls": [{"cost_usd": 0.1}],
                         "checks": {"expected_links": 2, "links_found": 2, "links_relation_correct": 2,
                                    "links_polarity_correct": None, "false_links": 0,
                                    "missing_ground_recorded": None}}),
             json.dumps({"kind": "case", "case": "homonym", "error": "boom", "calls": []})]
    summary = holdout.summarise(lines)
    assert summary["errors"] == 1 and summary["link_recall"] == 1.0
    assert summary["totals"]["missing_ground_recorded_trials"] == 0
    assert summary["totals"]["links_polarity_correct"] == 0 and summary["anchored_link_precision"] == 1.0


def test_direct_conflict_and_allowed_links_v2():
    units = _units("explicit-dissonance", [
        _u("u1", "claim", "Priya argues that the migration is safe", attribution="reported",
           links=[("u2", "evidence", "supports"), ("u4", "evidence", "undermines")]),
        _u("u2", "observation", "the dry run finished without errors", attribution="reported"),
        _u("u3", "claim", "Tom argues that the migration is unsafe", attribution="reported",
           links=[("u4", "evidence", "supports"), ("u1", "conflicts", "undermines")]),
        _u("u4", "observation", "the dry run used last year's schema", attribution="reported"),
    ])
    checks = holdout.score_case(CASES["explicit-dissonance"], units, polarity=True)
    assert checks["conflict_link"] is True and checks["false_links"] == 0 and checks["dissonance_explicit"] is True


def test_non_conflict_control_flags_a_false_conflict():
    units = _units("different-time-control", [
        _u("u1", "claim", "The bridge was open on Monday."),
        _u("u2", "claim", "The bridge was closed on Tuesday.", links=[("u1", "conflicts", "undermines")]),
    ])
    checks = holdout.score_case(CASES["different-time-control"], units, polarity=True)
    assert checks["false_conflict"] is True and checks["false_links"] == 1
    clean = holdout.score_case(CASES["different-time-control"], units[:1], polarity=True)
    assert clean["false_conflict"] is False


V3 = {c["id"]: c for c in holdout.CASES_V3}


def _units_v3(case_id, items):
    framework = ingest_text(V3[case_id]["text"], title="Holdout")
    units = parse_extraction_response(json.dumps(items), framework, grounded=True, polarity=True)
    return [{"id": u.id, "type": u.type.value, "text": u.text, "depends_on": u.depends_on,
             "metadata": u.metadata} for u in units]


def test_v3_cases_are_new_and_anchors_present():
    assert len(V3) == 6 and not set(V3) & set(CASES)
    v2_texts = {c["text"] for c in holdout.CASES}
    for case in holdout.CASES_V3:
        assert case["text"] not in v2_texts
        expect = case["expect"]
        anchors = {a for s, t, *_ in expect["links"] for a in (s, t)} | {expect["conclusion"]}
        for key in ("absence", "conflict", "no_conflict", "dissonance"):
            value = expect.get(key)
            anchors |= {value} if isinstance(value, str) else set(value or ())
        for anchor in anchors:
            assert anchor in case["text"].lower(), (case["id"], anchor)


def test_absence_linked_as_undermining_is_flagged_but_missing_record_is_not():
    clean = _units_v3("absence-with-rule", [
        _u("u1", "claim", "The purchase order has not been located."),
        _u("u2", "conclusion", "We will pay the supplier today.",
           missing=[{"needed": "matching purchase order", "source_quote": "The purchase order has not been located."}]),
    ])
    checks = holdout.score_case(V3["absence-with-rule"], clean, polarity=True)
    assert checks["absence_as_contrary"] is False and checks["missing_ground_recorded"] is True
    linked = _units_v3("absence-with-rule", [
        _u("u1", "claim", "The purchase order has not been located."),
        _u("u2", "conclusion", "We will pay the supplier today.", links=[("u1", "evidence", "undermines")]),
    ])
    assert holdout.score_case(V3["absence-with-rule"], linked, polarity=True)["absence_as_contrary"] is True


V4 = {c["id"]: c for c in holdout.CASES_V4}


def test_v4_cases_are_fresh_and_anchored():
    earlier = {c["text"] for c in holdout.CASES + holdout.CASES_V3}
    assert len(V4) == 7
    for case in holdout.CASES_V4:
        assert case["text"] not in earlier
        expect = case["expect"]
        anchors = {a for s, t, *_ in expect["links"] for a in (s, t)} | {expect["conclusion"]}
        anchors |= {a for pair in expect.get("allowed", []) for a in pair}
        for key in ("conflict", "no_conflict", "dissonance"):
            anchors |= set(expect.get(key, ()))
        for anchor in anchors:
            assert anchor in case["text"].lower(), (case["id"], anchor)


def test_v4_polarity_sets_and_missing_any():
    framework = ingest_text(V4["uncertain-testimony"]["text"], title="Holdout")
    items = [_u("u1", "claim", "A passer-by thought the shop alarm had not gone off during the night."),
             _u("u2", "conclusion", "The shop alarm worked correctly during the night.",
                links=[("u1", "evidence", "unknown")])]
    units = [{"id": u.id, "type": u.type.value, "text": u.text, "depends_on": u.depends_on, "metadata": u.metadata}
             for u in parse_extraction_response(json.dumps(items), framework, grounded=True, polarity=True)]
    checks = holdout.score_case(V4["uncertain-testimony"], units, polarity=True)
    assert checks["links_polarity_correct"] == 1 and checks["unsupported_inferences"] == 0
    items[1]["depends_on"][0]["polarity"] = "supports"
    units = [{"id": u.id, "type": u.type.value, "text": u.text, "depends_on": u.depends_on, "metadata": u.metadata}
             for u in parse_extraction_response(json.dumps(items), framework, grounded=True, polarity=True)]
    checks = holdout.score_case(V4["uncertain-testimony"], units, polarity=True)
    assert checks["links_polarity_correct"] == 0 and checks["unsupported_inferences"] == 1
