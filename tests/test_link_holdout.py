"""Offline checks on the grounded-extraction holdout scorer (no model calls)."""

import importlib.util
import json
from pathlib import Path

from milcah.extraction import parse_extraction_response
from milcah.ingestion import ingest_text

_PATH = Path(__file__).resolve().parents[1] / "experiments" / "link_holdout.py"
_spec = importlib.util.spec_from_file_location("link_holdout", _PATH)
holdout = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(holdout)
CASES = {c["id"]: c for c in holdout.CASES}


def _units(case_id, items):
    """Run hand-written model output through the real grounded parser."""
    framework = ingest_text(CASES[case_id]["text"], title="Holdout")
    units = parse_extraction_response(json.dumps(items), framework, segment_index=0, grounded=True)
    return [{"id": u.id, "type": u.type.value, "text": u.text, "depends_on": u.depends_on,
             "metadata": u.metadata} for u in units]


def _u(key, kind, quote, links=(), groups=(), reconstructed=False, text=None):
    return {"key": key, "type": kind, "text": text or quote, "source_role": "inference",
            "warrant_status": "explicit", "ground_groups": list(groups), "reconstructed": reconstructed,
            "source_quote": None if reconstructed else quote,
            "depends_on": [{"key": k, "relation": r} for k, r in links]}


def test_every_anchor_occurs_in_its_text():
    for case in holdout.CASES:
        text = case["text"].lower()
        expect = case["expect"]
        anchors = {a for link in expect.get("links", []) for a in link[:2]} | {expect["conclusion"]}
        anchors |= set(expect.get("shortcut", ()))
        for key in ("forbidden_ground", "forbidden_from"):
            if key in expect:
                anchors.add(expect[key])
        for anchor in anchors:
            assert anchor.startswith("~") or anchor in text, (case["id"], anchor)
        if "ground_offset" in expect:
            quote, start = expect["ground_offset"]
            assert case["text"][start:start + len(quote)] == quote


def test_ideal_joint_extraction_scores_fully():
    units = _units("joint", [
        _u("u1", "bridge", "Release needs both a signed receipt and a matching digest."),
        _u("u2", "observation", "The receipt is signed."),
        _u("u3", "observation", "The digest matches."),
        _u("u4", "conclusion", "So the release can proceed.",
           links=[("u1", "warrant"), ("u2", "premise"), ("u3", "evidence")],
           groups=[["The receipt is signed.", "The digest matches."]]),
    ])
    checks = holdout.score_case(CASES["joint"], units)
    assert checks["links_found"] == checks["links_relation_correct"] == checks["expected_links"] == 3
    assert checks["false_links"] == 0 and checks["grounds_structure"]
    assert checks["anchors_found"] == checks["anchors_total"]


def test_joint_grounds_split_into_alternatives_fail_structure_and_reverse_link_is_false():
    units = _units("joint", [
        _u("u1", "bridge", "Release needs both a signed receipt and a matching digest."),
        _u("u2", "observation", "The receipt is signed.", links=[("u4", "premise")]),
        _u("u3", "observation", "The digest matches."),
        _u("u4", "conclusion", "So the release can proceed.", links=[("u1", "warrant")],
           groups=[["The receipt is signed."], ["The digest matches."]]),
    ])
    checks = holdout.score_case(CASES["joint"], units)
    assert not checks["grounds_structure"]
    assert checks["links_found"] == 1 and checks["false_links"] == 1


def test_alternative_grounds_score_as_alternative():
    units = _units("alternative-only", [
        _u("u1", "conclusion", "The release can proceed.",
           groups=[["The receipt is signed."], ["The digest matches."]]),
    ])
    assert holdout.score_case(CASES["alternative-only"], units)["grounds_structure"]


def test_transitive_shortcut_is_reported_not_counted_false():
    units = _units("transitive-chain", [
        _u("u1", "observation", "The drill restored every file."),
        _u("u2", "claim", "So the backup is usable.", links=[("u1", "evidence")]),
        _u("u3", "conclusion", "Therefore the service can be recovered.",
           links=[("u2", "premise"), ("u1", "evidence")]),
    ])
    checks = holdout.score_case(CASES["transitive-chain"], units)
    assert checks["transitive_shortcuts"] == 1 and checks["false_links"] == 0
    assert checks["links_found"] == 2


def test_homonym_link_and_wrong_occurrence_are_caught():
    units = _units("homonym", [
        _u("u1", "observation", "The courier's identity was verified at the door."),
        _u("u2", "conclusion", "So the parcel may be released.", links=[("u1", "premise")]),
    ])
    assert not holdout.score_case(CASES["homonym"], units)["homonym_unlinked"]
    first = _units("repeated-quote", [
        _u("u1", "conclusion", "So the delivered bytes passed a test.",
           groups=[[{"quote": "The test passed.", "occurrence": 1}]])])
    second = _units("repeated-quote", [
        _u("u1", "conclusion", "So the delivered bytes passed a test.",
           groups=[[{"quote": "The test passed.", "occurrence": 2}]])])
    bare = _units("repeated-quote", [
        _u("u1", "conclusion", "So the delivered bytes passed a test.", groups=[["The test passed."]])])
    assert not holdout.score_case(CASES["repeated-quote"], first)["repeated_quote_offset"]
    assert holdout.score_case(CASES["repeated-quote"], second)["repeated_quote_offset"]
    checks = holdout.score_case(CASES["repeated-quote"], bare)
    assert checks["repeated_quote_ambiguous"] and not checks["repeated_quote_offset"]


def test_reconstruction_must_be_marked_and_unquoted():
    units = _units("implicit-warrant", [
        _u("u1", "observation", "The receipt is signed."),
        _u("u2", "enthymeme", None, reconstructed=True, text="A signed receipt is enough for release"),
        _u("u3", "conclusion", "So the release can proceed.", links=[("u1", "premise"), ("u2", "warrant")]),
    ])
    checks = holdout.score_case(CASES["implicit-warrant"], units)
    assert checks["reconstruction_present"] and checks["reconstruction_has_no_quote"]
    assert checks["links_relation_correct"] == 2 and checks["false_links"] == 0


def test_missing_ground_must_not_be_offered_as_support():
    units = _units("missing-ground", [
        _u("u1", "conclusion", "So the release can proceed.",
           groups=[["The receipt is signed.", "The digest has not been checked."]]),
    ])
    assert not holdout.score_case(CASES["missing-ground"], units)["forbidden_ground_absent"]


def test_summary_computes_recall_precision_and_flags():
    lines = [json.dumps(r) for r in (
        {"kind": "header", "milcah_src_commit": "abc", "model": "m"},
        {"kind": "case", "case": "joint", "repeat": 1, "calls": [{"cost_usd": 0.5}],
         "checks": {"expected_links": 3, "links_found": 2, "links_relation_correct": 1, "false_links": 2,
                    "unanchored_links": 0, "grounds_structure": True}},
        {"kind": "case", "case": "joint", "repeat": 2, "calls": [], "error": "OSError: x"},
    )]
    summary = holdout.summarise(lines)
    assert summary["link_recall"] == round(2 / 3, 3)
    assert summary["anchored_link_precision"] == 0.5 and summary["relation_accuracy"] == 0.5
    assert summary["errors"] == 1 and summary["cost_usd"] == 0.5
    assert summary["per_case"]["joint"]["grounds_structure"] == 1
