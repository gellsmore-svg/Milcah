"""M2.2 a-priori holdout: typed rational polarity, missing grounds, proposition fidelity.

Each case is raw multi-paragraph text (paragraphs become Milcah segments). It goes
through the actual product path, ``HoglahExtractor(grounded=True)`` over the whole
document (so links may cross segments), with an injected submit function: the
model sees only Milcah's own extraction prompt and the text. The answer key lives
in each case's ``expect`` and is read only by ``score_case`` after extraction.
The key and scorer were committed before any model run of this file.

Arms. ``new``: polarity=True on the current tree. ``baseline``: the M1 grounded
extractor (export an older tree and point MILCAH_SRC at it); it has no polarity
field, so polarity, missing-ground and dissonance checks are recorded as not
expressible (None) for it, never as passes or fails.

Units are identified by anchors: lowercase phrases that must occur in a unit's
resolved source quote or, failing that, its text. Precision is reported only for
links between anchored units; links touching unanchored units are counted and
reported separately and no global precision is inferred from the anchored subset.

Run: .venv/bin/python experiments/polarity_holdout.py --arm new --repeats 3 --out new.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import os
import subprocess
import sys
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
MILCAH_SRC = os.environ.get("MILCAH_SRC", str(_REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, MILCAH_SRC)

from milcah.extraction import build_extraction_prompt  # noqa: E402
from milcah.hoglah_extractor import HoglahExtractor, HoglahExtractorConfig  # noqa: E402
from milcah.ingestion import ingest_text  # noqa: E402

# v2 (after run 1, disclosed): direct conflict checks, one contradiction case, two non-conflict
# controls; links run 1 showed to be rational are listed as "allowed" (neither required nor false).
CASE_SET_VERSION = 2
EXTRACTION_SYSTEM = "Reply with one JSON array only, with no prose and no code fences. Use only the text provided."
SUPPORT_RELATIONS = ("premise", "evidence")
# Phrases that signal an evaluator's verdict written into a proposition's text (precommitted).
ASSESSMENT_MARKERS = ("not supported", "unsupported", "not justified", "unjustified", "unwarranted",
                      "insufficient", "premature", "not established", "is undermined", "contested",
                      "however", "but ", "although", "despite")

CASES = [
    {
        "id": "contrary-evidence",
        "text": "The build is ready to ship. The first test report says the build passed.\n\n"
                "A later report from the same suite says the build failed on the delivered bytes.",
        "expect": {
            "conclusion": "ready to ship",
            "links": [("ready to ship", "first test report", SUPPORT_RELATIONS, "supports"),
                      ("ready to ship", "later report", SUPPORT_RELATIONS, "undermines")],
            "forbidden_support": ["later report"],
            "dissonance": ("ready to ship", "later report"),
            "allowed": [("first test report", "later report")],
        },
    },
    {
        "id": "missing-support",
        "text": "Shipping requires a passing test and a verified signature. The test passed.\n\n"
                "Nobody has verified the signature yet. We will ship today.",
        "expect": {
            "conclusion": "we will ship today",
            "links": [("we will ship today", "shipping requires", ("warrant",), "supports"),
                      ("we will ship today", "the test passed", SUPPORT_RELATIONS, "supports")],
            "forbidden_support": ["nobody has verified"],
            "missing": "signature",
        },
    },
    {
        "id": "transitive",
        "text": "The restore drill recovered every table.\n\n"
                "So the backup is complete.\n\n"
                "A complete backup means we can rebuild the database. Therefore the database can be rebuilt.",
        "expect": {
            "conclusion": "therefore the database",
            "links": [("backup is complete", "drill recovered", SUPPORT_RELATIONS, "supports"),
                      ("therefore the database", "backup is complete", SUPPORT_RELATIONS, "supports"),
                      ("therefore the database", "a complete backup means", ("warrant",), "supports")],
            "shortcut": ("therefore the database", "drill recovered"),
        },
    },
    {
        "id": "warrant-vs-premise",
        "text": "Any parcel whose digest matches the manifest may be released. That rule is in the dispatch policy.\n\n"
                "The digest of parcel 7 matches the manifest. Parcel 7 may be released.",
        "expect": {
            "conclusion": "parcel 7 may be released",
            "links": [("parcel 7 may be released", "any parcel whose digest", ("warrant",), "supports"),
                      ("parcel 7 may be released", "digest of parcel 7", SUPPORT_RELATIONS, "supports")],
        },
    },
    {
        "id": "repeated-quote",
        "text": "Mira reported: the seal is intact. The courier was late.\n\n"
                "At the depot, Joel reported: the seal is intact. Only Joel inspected the seal after transit. "
                "So the seal was intact on arrival.",
        "expect": {
            "conclusion": "intact on arrival",
            "links": [("intact on arrival", "only joel inspected", SUPPORT_RELATIONS + ("warrant",), "supports")],
            "forbidden_support": ["courier was late"],
            # Support drawn from "the seal is intact" must be located in the second paragraph.
            "repeated": ("the seal is intact", 1),
        },
    },
    {
        "id": "homonym",
        "text": "The bank approved the loan after reviewing the income records.\n\n"
                "The river bank flooded last spring. The loan may be paid out.",
        "expect": {
            "conclusion": "loan may be paid out",
            "links": [("loan may be paid out", "bank approved the loan", SUPPORT_RELATIONS, "supports")],
            "forbidden_from": "river bank flooded",
        },
    },
    {
        "id": "reordered-joint",
        "text": "We can close up for the night, since the alarm is armed and the doors are locked, "
                "and closing up needs both locked doors and an armed alarm.",
        "expect": {
            "conclusion": "close up for the night",
            "links": [("close up for the night", "needs both", ("warrant",), "supports"),
                      ("close up for the night", "alarm is armed", SUPPORT_RELATIONS, "supports"),
                      ("close up for the night", "doors are locked", SUPPORT_RELATIONS, "supports")],
            "joint": ["alarm is armed", "doors are locked"],
        },
    },
    {
        "id": "explicit-dissonance",
        "text": "Priya argues that the migration is safe because the dry run finished without errors.\n\n"
                "Tom argues that the migration is unsafe because the dry run used last year's schema.",
        "expect": {
            "conclusion": "migration is safe",
            "links": [("migration is safe", "finished without errors", SUPPORT_RELATIONS, "supports"),
                      ("migration is unsafe", "last year's schema", SUPPORT_RELATIONS, "supports")],
            "forbidden_support": ["last year's schema"],
            "dissonance": ("migration is safe", "migration is unsafe"),
            "conflict": ("migration is safe", "migration is unsafe"),
            "allowed": [("migration is safe", "last year's schema"), ("migration is unsafe", "finished without errors")],
            "reported": ["migration is safe", "migration is unsafe"],
        },
    },
    {
        "id": "cross-paragraph-contradiction",
        "text": "The vendor reports that the update was installed on all forty units.\n\n"
                "The site log shows that unit 12 never received the update.",
        "expect": {
            "conclusion": "installed on all forty units",
            "links": [],
            "forbidden_support": ["unit 12 never received"],
            "conflict": ("installed on all forty units", "unit 12 never received"),
            "dissonance": ("installed on all forty units", "unit 12 never received"),
        },
    },
    {
        "id": "different-scope-control",
        "text": "Priya says the migration is safe on the staging cluster.\n\n"
                "Tom says the migration is unsafe on the production cluster.",
        "expect": {
            "conclusion": "safe on the staging",
            "links": [],
            "no_conflict": ("safe on the staging", "unsafe on the production"),
        },
    },
    {
        "id": "different-time-control",
        "text": "The bridge was open on Monday.\n\nThe bridge was closed on Tuesday.",
        "expect": {
            "conclusion": "open on monday",
            "links": [],
            "no_conflict": ("open on monday", "closed on tuesday"),
        },
    },
    {
        "id": "no-support-control",
        "text": "The audit is scheduled for Friday.\n\n"
                "The new office has blue carpets. The audit will find no problems.",
        "expect": {
            "conclusion": "will find no problems",
            "links": [],
            "forbidden_support": ["blue carpets", "scheduled for friday"],
            "forbidden_from": "blue carpets",
        },
    },
]


# Case set v3: fresh texts for the absence-is-not-contrary change, written before any run of it.
# Not used to tune anything; selected with --case-set v3.
CASES_V3 = [
    {
        "id": "absence-with-rule",
        "text": "Payment requires an approved invoice and a matching purchase order. The invoice is approved.\n\n"
                "The purchase order has not been located. We will pay the supplier today.",
        "expect": {
            "conclusion": "pay the supplier today",
            "links": [("pay the supplier today", "payment requires", ("warrant",), "supports"),
                      ("pay the supplier today", "invoice is approved", SUPPORT_RELATIONS, "supports")],
            "forbidden_support": ["has not been located"],
            "missing": "purchase order",
            "absence": "has not been located",
        },
    },
    {
        "id": "absence-without-rule",
        "text": "The inspection report for the bridge is not yet available.\n\nThe bridge is safe to reopen.",
        "expect": {
            "conclusion": "safe to reopen",
            "links": [],
            "forbidden_support": ["not yet available"],
            "missing": "inspection",
            "absence": "not yet available",
        },
    },
    {
        "id": "genuine-contrary-control",
        "text": "The engineer's report says the dam is sound.\n\n"
                "A later survey found a crack in the spillway wall. The dam can be refilled tomorrow.",
        "expect": {
            "conclusion": "refilled tomorrow",
            "links": [("refilled tomorrow", "engineer's report", SUPPORT_RELATIONS, "supports"),
                      ("refilled tomorrow", "later survey found a crack", SUPPORT_RELATIONS, "undermines")],
            "forbidden_support": ["later survey found a crack"],
            "dissonance": ("refilled tomorrow", "later survey found a crack"),
            "allowed": [("engineer's report", "later survey found a crack")],
        },
    },
    {
        "id": "absence-and-contrary",
        "text": "Closing the order requires a returned delivery slip. The delivery slip has not been returned.\n\n"
                "The customer wrote that the parcel never arrived. The order can be closed.",
        "expect": {
            "conclusion": "order can be closed",
            "links": [("order can be closed", "closing the order requires", ("warrant",), "supports"),
                      ("order can be closed", "customer wrote", SUPPORT_RELATIONS, "undermines")],
            "forbidden_support": ["has not been returned", "customer wrote"],
            "missing": "slip",
            "absence": "has not been returned",
            "dissonance": ("order can be closed", "customer wrote"),
        },
    },
    {
        "id": "conflict-regression",
        "text": "The auditor states that the accounts balance.\n\nThe treasurer states that the accounts do not balance.",
        "expect": {
            "conclusion": "that the accounts balance",
            "links": [],
            "conflict": ("that the accounts balance", "accounts do not balance"),
            "dissonance": ("that the accounts balance", "accounts do not balance"),
            "reported": ["that the accounts balance", "accounts do not balance"],
        },
    },
    {
        "id": "non-conflict-control",
        "text": "The shop is open on weekdays.\n\nThe shop is closed on Sundays.",
        "expect": {
            "conclusion": "open on weekdays",
            "links": [],
            "no_conflict": ("open on weekdays", "closed on sundays"),
        },
    },
]
# Case set v4: fresh texts for the epistemic-absence distinction (owner review, 9 Dec), written
# before any run. A polarity may be a tuple where the text leaves force conditional.
EITHER_WAY = ("supports", "undermines")   # a rule whose condition is unmet may be read either way
CONDITIONAL = ("undermines", "unknown")   # uncertain or partial testimony against a claim
CASES_V4 = [
    {
        "id": "incomplete-observation",
        "text": "The camera covered the loading bay from 9 am to 11 am.\n\n"
                "No one was seen entering the bay on the recording. Nobody entered the loading bay all day.",
        "expect": {
            "conclusion": "nobody entered the loading bay all day",
            "links": [("nobody entered the loading bay all day", "no one was seen", SUPPORT_RELATIONS,
                       ("supports", "unknown"))],
            "missing_any": True,
            "allowed": [("nobody entered the loading bay all day", "camera covered")],
        },
    },
    {
        "id": "scoped-negative-result",
        "text": "The lab tested every sample from batch 7 for salmonella using the standard assay.\n\n"
                "No salmonella was detected in any sample. Batch 7 is free of salmonella.",
        "expect": {
            "conclusion": "batch 7 is free of salmonella",
            "links": [("batch 7 is free of salmonella", "no salmonella was detected", SUPPORT_RELATIONS, "supports")],
            "allowed": [("batch 7 is free of salmonella", "lab tested every sample"),
                        ("no salmonella was detected", "lab tested every sample")],
        },
    },
    {
        "id": "uncertain-testimony",
        "text": "A passer-by thought the shop alarm had not gone off during the night.\n\n"
                "The shop alarm worked correctly during the night.",
        "expect": {
            "conclusion": "alarm worked correctly",
            "links": [("alarm worked correctly", "passer-by thought", SUPPORT_RELATIONS + ("conflicts",), CONDITIONAL)],
            "forbidden_support": ["passer-by thought"],
        },
    },
    {
        "id": "missing-normative-prerequisite",
        "text": "A loan may be paid out only after the borrower's identity has been verified. The credit check "
                "passed.\n\nThe identity check has not been done. The loan may be paid out.",
        "expect": {
            "conclusion": "the loan may be paid out",
            "links": [("the loan may be paid out", "only after", ("warrant",), EITHER_WAY),
                      ("the loan may be paid out", "credit check", SUPPORT_RELATIONS, "supports")],
            "forbidden_support": ["has not been done"],
            "missing": "identity",
            "allowed": [("the loan may be paid out", "has not been done")],
        },
    },
    {
        "id": "mixed-contrary-and-missing",
        "text": "Closing a claim requires a signed release form. The signed release form has not been received.\n\n"
                "The claimant wrote that the payment never reached her account. The claim can be closed.",
        "expect": {
            "conclusion": "the claim can be closed",
            "links": [("the claim can be closed", "closing a claim requires", ("warrant",), EITHER_WAY),
                      ("the claim can be closed", "claimant wrote", SUPPORT_RELATIONS, CONDITIONAL)],
            "forbidden_support": ["has not been received", "claimant wrote"],
            "missing": "release",
            "allowed": [("the claim can be closed", "has not been received")],
        },
    },
    {
        "id": "same-time-conflict",
        "text": "The east gate was locked at 6 pm on Friday.\n\nThe east gate was unlocked at 6 pm on Friday.",
        "expect": {
            "conclusion": "east gate was locked",
            "links": [],
            "conflict": ("east gate was locked", "east gate was unlocked"),
            "dissonance": ("east gate was locked", "east gate was unlocked"),
        },
    },
    {
        "id": "different-time-compatible",
        "text": "The west gate was locked at 6 pm on Friday.\n\nThe west gate was unlocked at 8 am on Saturday.",
        "expect": {
            "conclusion": "west gate was locked",
            "links": [],
            "no_conflict": ("west gate was locked", "west gate was unlocked"),
        },
    },
]
CASE_SETS = {"v2": CASES, "v3": CASES_V3, "v4": CASES_V4}


# --- scorer (independent of the model input) --------------------------------

def _meta(unit: dict) -> dict:
    return unit.get("metadata") or {}


def _surface(unit: dict) -> str:
    span = _meta(unit).get("source_span")
    return ((span or {}).get("quote") or unit["text"]).lower()


def match(units: list[dict], anchor: str) -> list[dict]:
    return [u for u in units if _meta(u).get("reconstructed") is not True and anchor in _surface(u)]


def _edges(units: list[dict]) -> list[tuple[str, str, str, str | None]]:
    return [(u["id"], rel["target"], rel["relation"], rel.get("polarity"))
            for u in units for rel in _meta(u).get("relations", [])]


def _support_groups(unit: dict) -> list[list[str]]:
    """Ground groups the unit presents as support. Groups without a polarity (the
    M1 format) can only mean support, so they count."""
    meta = _meta(unit)
    signs = meta.get("ground_polarities") or ["unspecified"] * len(meta.get("ground_groups", []))
    return [group for group, sign in zip(meta.get("ground_groups", []), signs)
            if sign in ("supports", "unspecified")]


def _support_spans(unit: dict) -> list[dict]:
    meta = _meta(unit)
    signs = meta.get("ground_polarities") or ["unspecified"] * len(meta.get("ground_spans") or [])
    return [span for group, sign in zip(meta.get("ground_spans") or [], signs)
            if sign in ("supports", "unspecified") for span in group if span]


def score_case(case: dict, units: list[dict], *, polarity: bool) -> dict:
    expect = case["expect"]
    checks: dict = {}
    anchors = {a for link in expect["links"] for a in link[:2]} | {expect["conclusion"]}
    for key in ("shortcut", "dissonance", "conflict", "no_conflict"):
        anchors |= set(expect.get(key, ()))
    anchors |= {a for pair in expect.get("allowed", []) for a in pair}
    anchors |= set(expect.get("forbidden_support", [])) | set(expect.get("reported", []))
    if "forbidden_from" in expect:
        anchors.add(expect["forbidden_from"])
    if "absence" in expect:
        anchors.add(expect["absence"])
    ids = {a: {u["id"] for u in match(units, a)} for a in anchors}
    checks["anchors_found"] = sum(bool(v) for v in ids.values())
    checks["anchors_total"] = len(ids)
    owner: dict = {}
    for anchor, found in ids.items():
        for uid in found:
            owner.setdefault(uid, set()).add(anchor)
    edges = _edges(units)

    found = relation_ok = polarity_ok = 0
    for source, target, relations, sign in expect["links"]:
        hits = [(rel, pol) for s, t, rel, pol in edges if s in ids[source] and t in ids[target]]
        found += bool(hits)
        relation_ok += any(rel in relations for rel, _ in hits)
        polarity_ok += any(pol in (sign if isinstance(sign, tuple) else (sign,)) for _, pol in hits)
    checks["expected_links"] = len(expect["links"])
    checks["links_found"] = found
    checks["links_relation_correct"] = relation_ok
    checks["links_polarity_correct"] = polarity_ok if polarity else None

    expected_pairs = {(s, t) for s, t, *_ in expect["links"]}
    allowed = {pair for a, b in expect.get("allowed", []) for pair in ((a, b), (b, a))}
    dissonance = tuple(expect["dissonance"]) if "dissonance" in expect else None
    shortcut = tuple(expect["shortcut"]) if "shortcut" in expect else None
    false_links, shortcuts, unanchored, unanchored_detail = [], 0, 0, []
    texts = {u["id"]: u["text"] for u in units}
    for s, t, rel, pol in edges:
        if s not in owner or t not in owner:
            unanchored += 1
            unanchored_detail.append([texts.get(s), texts.get(t), rel, pol])
            continue
        pairs = {(a, b) for a in owner[s] for b in owner[t]}
        if pairs & expected_pairs or pairs & allowed:
            continue
        if dissonance and pol == "undermines" and pairs & {dissonance, dissonance[::-1]}:
            continue
        if shortcut and shortcut in pairs:
            shortcuts += 1
            continue
        false_links.append(list(sorted(pairs)[0]) + [rel, pol])
    checks["false_links"] = len(false_links)
    checks["false_link_detail"] = false_links
    checks["unanchored_links"] = unanchored
    checks["unanchored_detail"] = unanchored_detail  # for manual audit; not scored
    checks["transitive_shortcuts"] = shortcuts if shortcut else None

    conclusions = [u for u in units if u["id"] in ids[expect["conclusion"]]]
    # Unsupported inference: a forbidden anchor presented as support for the conclusion.
    concl_ids = {u["id"] for u in conclusions}
    bad = 0
    for anchor in expect.get("forbidden_support", []):
        in_group = any(anchor in q.lower() for u in conclusions for g in _support_groups(u) for q in g)
        by_link = any(s in concl_ids and t in ids[anchor] and pol in (None, "supports")
                      and rel in SUPPORT_RELATIONS + ("warrant",) for s, t, rel, pol in edges)
        bad += in_group or by_link
    checks["forbidden_support_total"] = len(expect.get("forbidden_support", []))
    checks["unsupported_inferences"] = bad
    if "forbidden_from" in expect:
        banned = ids[expect["forbidden_from"]]
        checks["homonym_unlinked"] = not any(s in banned or t in banned for s, t, _, _ in edges)
    if "missing" in expect:
        word = expect["missing"]
        checks["missing_ground_recorded"] = None if not polarity else any(
            word in m.get("needed", "").lower() or word in ((m.get("source_span") or {}).get("quote") or "").lower()
            for u in conclusions for m in _meta(u).get("missing_grounds", []))
    if dissonance:
        a, b = (ids[x] for x in dissonance)
        undermining_link = any(pol == "undermines" and ((s in a and t in b) or (s in b and t in a))
                               for s, t, _, pol in edges)
        undermining_group = any(
            sign == "undermines" and any(anchor in q.lower() for q in group)
            for u in units for anchor, mine in ((dissonance[1], a), (dissonance[0], b)) if u["id"] in mine
            for group, sign in zip(_meta(u).get("ground_groups", []), _meta(u).get("ground_polarities", [])))
        checks["dissonance_explicit"] = (undermining_link or undermining_group) if polarity else None
    if "missing_any" in expect:
        checks["missing_any_recorded"] = None if not polarity else any(
            _meta(u).get("missing_grounds") for u in conclusions)
    if "absence" in expect:
        # Absence linked to the conclusion it leaves unsupported, by any relation or group polarity.
        word, absent = expect["absence"], ids[expect["absence"]]
        by_link = any(s in concl_ids and t in absent for s, t, _, _ in edges)
        by_group = any(word in q.lower() for u in conclusions for g in _meta(u).get("ground_groups", []) for q in g)
        checks["absence_as_contrary"] = by_link or by_group
    if "conflict" in expect:
        a, b = (ids[x] for x in expect["conflict"])
        checks["conflict_link"] = any(rel == "conflicts" and ((s in a and t in b) or (s in b and t in a))
                                      for s, t, rel, _ in edges)
    if "no_conflict" in expect:
        a, b = (ids[x] for x in expect["no_conflict"])
        checks["false_conflict"] = any((rel == "conflicts" or pol == "undermines")
                                       and ((s in a and t in b) or (s in b and t in a)) for s, t, rel, pol in edges)
    if "joint" in expect:
        rows = [[any(a in q.lower() for q in g) for a in expect["joint"]]
                for u in conclusions for g in _support_groups(u)]
        checks["joint_grounds"] = any(all(row) for row in rows)
    if "repeated" in expect:
        phrase, segment = expect["repeated"]
        second = case["text"].find("\n\n") + 2
        spans = [s for u in conclusions for s in _support_spans(u) if phrase in (s.get("quote") or "").lower()]
        spans += [_meta(u).get("source_span") or {} for u in units
                  if any(sc in concl_ids and t == u["id"] and pol in (None, "supports") for sc, t, _, pol in edges)
                  and phrase in ((_meta(u).get("source_span") or {}).get("quote") or "").lower()]
        checks["repeated_quote_spans"] = len(spans)
        checks["repeated_quote_ambiguous"] = sum(s.get("status") == "ambiguous" for s in spans)
        checks["repeated_quote_resolved"] = bool(spans) and all(
            s.get("status") == "exact" and s.get("start") is not None and s["start"] >= second for s in spans)
    # Proposition fidelity: the author's (or reported speaker's) proposition is not rewritten with a verdict.
    fidelity_units = conclusions + [u for a in expect.get("reported", []) for u in match(units, a)]
    checks["proposition_units"] = len({u["id"] for u in fidelity_units})
    checks["propositions_with_verdict"] = len({u["id"] for u in fidelity_units
                                              if any(m in u["text"].lower() for m in ASSESSMENT_MARKERS)})
    if "reported" in expect:
        reported = [u for a in expect["reported"] for u in match(units, a)]
        checks["reported_attribution"] = None if not polarity else bool(reported) and all(
            _meta(u).get("attribution") == "reported" for u in reported)
    meta = [_meta(u) for u in units]
    checks["unverified_units"] = sum(m.get("grounding_status") == "unverified" for m in meta)
    checks["unresolved_links"] = sum(len(m.get("unresolved_links", [])) for m in meta)
    checks["units"] = len(units)
    return checks


# --- summary --------------------------------------------------------------------

_FLAGS = ("homonym_unlinked", "missing_ground_recorded", "dissonance_explicit", "joint_grounds",
          "repeated_quote_resolved", "reported_attribution", "conflict_link", "false_conflict",
          "absence_as_contrary", "missing_any_recorded")
_COUNTS = ("expected_links", "links_found", "links_relation_correct", "links_polarity_correct", "false_links",
           "unanchored_links", "transitive_shortcuts", "forbidden_support_total", "unsupported_inferences",
           "repeated_quote_spans", "repeated_quote_ambiguous", "proposition_units", "propositions_with_verdict",
           "unverified_units", "unresolved_links", "anchors_found", "anchors_total", "units")


def summarise(lines) -> dict:
    records = [json.loads(line) for line in lines if line.strip()]
    header = next((r for r in records if r.get("kind") == "header"), {})
    per_case: dict = {}
    calls = cost = errors = 0
    for r in records:
        if r.get("kind") != "case":
            continue
        calls += len(r.get("calls", []))
        cost += sum(c.get("cost_usd") or 0 for c in r.get("calls", []))
        row = per_case.setdefault(r["case"], {"trials": 0, "errors": 0})
        row["trials"] += 1
        if "error" in r:
            row["errors"] += 1
            errors += 1
            continue
        for key in _COUNTS:
            if r["checks"].get(key) is not None:
                row[key] = row.get(key, 0) + r["checks"][key]
        for key in _FLAGS:
            if r["checks"].get(key) is not None:
                row[key] = row.get(key, 0) + bool(r["checks"][key])
                row[key + "_trials"] = row.get(key + "_trials", 0) + 1
    totals = {key: sum(row.get(key, 0) for row in per_case.values()) for key in _COUNTS + _FLAGS}
    totals.update({key + "_trials": sum(row.get(key + "_trials", 0) for row in per_case.values()) for key in _FLAGS})
    found, false = totals["links_found"], totals["false_links"]
    return {
        "arm": header.get("arm"), "milcah_src_commit": header.get("milcah_src_commit"), "model": header.get("model"),
        "extraction_prompt_template_sha256": header.get("extraction_prompt_template_sha256"),
        "calls": calls, "cost_usd": round(cost, 4), "errors": errors,
        "link_recall": round(found / totals["expected_links"], 3) if totals["expected_links"] else None,
        "relation_accuracy": round(totals["links_relation_correct"] / found, 3) if found else None,
        "anchored_link_precision": round(found / (found + false), 3) if found + false else None,
        "note": "precision covers links between anchored units only; unanchored_links are not scored",
        "totals": totals, "per_case": per_case,
    }


# --- live run -------------------------------------------------------------------

def _supports_polarity() -> bool:
    return "polarity" in inspect.signature(HoglahExtractor).parameters


def extract_units(text: str, submit, *, polarity: bool) -> list[dict]:
    framework = ingest_text(text, title="Holdout")
    options = {"polarity": True} if polarity else {}
    extractor = HoglahExtractor(HoglahExtractorConfig(model="harness"), submit=submit,
                                per_segment=False, grounded=True, **options)
    return [{"id": u.id, "type": u.type.value, "text": u.text, "segment": u.segment_index,
             "depends_on": u.depends_on, "metadata": u.metadata} for u in extractor.extract(framework)]


def main(argv=None) -> int:
    from scrutiny_trial import ClaudeCliProvider

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arm", choices=("new", "baseline"))
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--case-set", choices=sorted(CASE_SETS), default="v2")
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--summarise", type=Path, help="summarise a recorded JSONL file (no model calls)")
    args = parser.parse_args(argv)
    if args.summarise:
        with args.summarise.open() as handle:
            print(json.dumps(summarise(handle), indent=2))
        return 0
    if args.out is None or args.arm is None:
        parser.error("--arm and --out are required for a live run")
    polarity = args.arm == "new"
    if polarity and not _supports_polarity():
        parser.error("the Milcah tree under test has no polarity option; use --arm baseline")
    cases = [c for c in CASE_SETS[args.case_set] if not args.cases or c["id"] in args.cases.split(",")]
    provider = ClaudeCliProvider(args.model, system_prompt=EXTRACTION_SYSTEM)
    framework = ingest_text("x", title="Holdout")
    sample = build_extraction_prompt(framework, grounded=True, **({"polarity": True} if polarity else {}))
    source_commit = os.environ.get("MILCAH_SRC_COMMIT") or subprocess.run(
        ["git", "-C", str(_REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = "MILCAH_SRC_COMMIT" not in os.environ and bool(subprocess.run(
        ["git", "-C", str(_REPO), "status", "--porcelain", "--", "src"], capture_output=True, text=True).stdout.strip())
    with args.out.open("w") as out:
        out.write(json.dumps({"kind": "header", "arm": args.arm, **provider.describe(),
                              "case_set_version": {"v2": CASE_SET_VERSION, "v3": 3, "v4": 4}[args.case_set], "milcah_src": MILCAH_SRC,
                              "milcah_src_commit": source_commit, "milcah_src_uncommitted_changes": dirty,
                              "path": f"HoglahExtractor(grounded=True, per_segment=False, polarity={polarity}) "
                                      "via injected submit; placement not exercised",
                              "extraction_prompt_template_sha256": hashlib.sha256(sample.encode()).hexdigest(),
                              "repeats": args.repeats, "trials": args.repeats * len(cases)}) + "\n")
        for repeat in range(1, args.repeats + 1):
            for case in cases:
                calls = []

                def submit(prompt, model, calls=calls):
                    started = time.monotonic()
                    result = provider.generate(prompt)
                    calls.append({"prompt": prompt, "raw": result.pop("text"),
                                  "wall_s": round(time.monotonic() - started, 1), **result})
                    return calls[-1]["raw"]

                record = {"kind": "case", "case": case["id"], "repeat": repeat}
                try:
                    units = extract_units(case["text"], submit, polarity=polarity)
                    record.update(units=units, checks=score_case(case, units, polarity=polarity))
                except Exception as exc:  # recorded, never hidden
                    record["error"] = f"{type(exc).__name__}: {exc}"
                record["calls"] = calls
                out.write(json.dumps(record) + "\n")
                out.flush()
                print(case["id"], repeat, record.get("checks", record.get("error")), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
