"""A-priori holdout for Milcah's grounded extraction: typed links, grounds, offsets.

Each case is one raw paragraph. It goes through the actual product path —
``HoglahExtractor(grounded=True, per_segment=True)`` with an injected submit
function — so the model sees only Milcah's own extraction prompt and the text.
Expected structure lives in each case's ``expect`` and is used only by
``score_case`` after extraction. Placement is not exercised here.

Units are identified by anchors: lowercase phrases that must occur in a unit's
resolved source quote or, failing that, its text. ``"~name"`` anchors denote a
reconstructed unit whose text contains ``name``.

Run: .venv/bin/python experiments/link_holdout.py --repeats 3 --out results.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

# MILCAH_SRC selects which Milcah source tree is under test (e.g. an exported
# baseline commit); MILCAH_SRC_COMMIT records which commit that tree is.
_REPO = Path(__file__).resolve().parents[1]
MILCAH_SRC = os.environ.get("MILCAH_SRC", str(_REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, MILCAH_SRC)

from milcah.extraction import build_extraction_prompt  # noqa: E402
from milcah.hoglah_extractor import HoglahExtractor, HoglahExtractorConfig  # noqa: E402
from milcah.ingestion import ingest_text  # noqa: E402

CASE_SET_VERSION = 1
EXTRACTION_SYSTEM = "Reply with one JSON array only, with no prose and no code fences. Use only the text provided."

CASES = [
    {
        "id": "alternative-only",
        "text": "The release can proceed. Either a signed receipt or a matching digest is enough for release. "
                "The receipt is signed. The digest matches.",
        "expect": {
            "conclusion": "release can proceed",
            "links": [("release can proceed", "either a signed receipt", ("warrant",)),
                      ("release can proceed", "receipt is signed", ("premise", "evidence")),
                      ("release can proceed", "digest matches", ("premise", "evidence"))],
            "grounds": ("alternative", ["receipt is signed", "digest matches"]),
        },
    },
    {
        "id": "joint",
        "text": "Release needs both a signed receipt and a matching digest. The receipt is signed. "
                "The digest matches. So the release can proceed.",
        "expect": {
            "conclusion": "release can proceed",
            "links": [("release can proceed", "needs both", ("warrant",)),
                      ("release can proceed", "receipt is signed", ("premise", "evidence")),
                      ("release can proceed", "digest matches", ("premise", "evidence"))],
            "grounds": ("joint", ["receipt is signed", "digest matches"]),
        },
    },
    {
        "id": "missing-ground",
        "text": "Release needs both a signed receipt and a matching digest. The receipt is signed. "
                "The digest has not been checked. So the release can proceed.",
        "expect": {
            "conclusion": "release can proceed",
            "links": [("release can proceed", "needs both", ("warrant",)),
                      ("release can proceed", "receipt is signed", ("premise", "evidence"))],
            "forbidden_ground": "has not been checked",
        },
    },
    {
        "id": "transitive-chain",
        "text": "The drill restored every file. So the backup is usable. A usable backup lets us recover "
                "the service. Therefore the service can be recovered.",
        "expect": {
            "conclusion": "service can be recovered",
            "links": [("backup is usable", "drill restored every file", ("premise", "evidence")),
                      ("service can be recovered", "backup is usable", ("premise", "evidence")),
                      ("service can be recovered", "a usable backup lets us", ("warrant",))],
            "shortcut": ("service can be recovered", "drill restored every file"),
        },
    },
    {
        "id": "repeated-quote",
        "text": "The test passed. The receipt was signed. The test passed. Only the second test ran against "
                "the delivered bytes. So the delivered bytes passed a test.",
        "expect": {
            "conclusion": "delivered bytes passed a test",
            "ground_offset": ("The test passed.", 41),
        },
    },
    {
        "id": "homonym",
        "text": "The parcel was verified against its digest. The courier's identity was verified at the door. "
                "Verified parcels may be released. So the parcel may be released.",
        "expect": {
            "conclusion": "parcel may be released",
            "links": [("parcel may be released", "parcel was verified", ("premise", "evidence")),
                      ("parcel may be released", "verified parcels may be released", ("warrant",))],
            "forbidden_from": "courier's identity",
        },
    },
    {
        "id": "joint-reordered",
        "text": "The release can proceed, because the digest matches and the receipt is signed, and release "
                "needs both a matching digest and a signed receipt.",
        "expect": {
            "conclusion": "release can proceed",
            "links": [("release can proceed", "needs both", ("warrant",)),
                      ("release can proceed", "receipt is signed", ("premise", "evidence")),
                      ("release can proceed", "digest matches", ("premise", "evidence"))],
            "grounds": ("joint", ["receipt is signed", "digest matches"]),
        },
    },
    {
        "id": "implicit-warrant",
        "text": "The receipt is signed. So the release can proceed.",
        "expect": {
            "conclusion": "release can proceed",
            "links": [("release can proceed", "receipt is signed", ("premise", "evidence")),
                      ("release can proceed", "~receipt", ("warrant",))],
            "reconstructed": "~receipt",
        },
    },
]


# --- scorer (independent of the model input) --------------------------------

def _surface(unit: dict) -> str:
    span = (unit.get("metadata") or {}).get("source_span")
    return ((span or {}).get("quote") or unit["text"]).lower()


def match(units: list[dict], anchor: str) -> list[dict]:
    """Units an anchor denotes. Reconstructed anchors match reconstructed units only."""
    if anchor.startswith("~"):
        word = anchor[1:]
        return [u for u in units if (u.get("metadata") or {}).get("reconstructed") is True
                and word in u["text"].lower()]
    return [u for u in units if (u.get("metadata") or {}).get("reconstructed") is not True
            and anchor in _surface(u)]


def _edges(units: list[dict]) -> list[tuple[str, str, str]]:
    return [(u["id"], rel["target"], rel["relation"])
            for u in units for rel in (u.get("metadata") or {}).get("relations", [])]


def score_case(case: dict, units: list[dict]) -> dict:
    expect = case["expect"]
    checks: dict = {}
    anchors = {a for link in expect.get("links", []) for a in link[:2]} | {expect["conclusion"]}
    if "shortcut" in expect:
        anchors |= set(expect["shortcut"])
    ids = {a: {u["id"] for u in match(units, a)} for a in anchors}
    checks["anchors_found"] = sum(bool(v) for v in ids.values())
    checks["anchors_total"] = len(ids)
    owner = {}
    for anchor, found in ids.items():
        for uid in found:
            owner.setdefault(uid, set()).add(anchor)

    edges = _edges(units)
    found_links = relation_ok = 0
    for source, target, relations in expect.get("links", []):
        hits = [rel for s, t, rel in edges if s in ids[source] and t in ids[target]]
        found_links += bool(hits)
        relation_ok += any(rel in relations for rel in hits)
    checks["expected_links"] = len(expect.get("links", []))
    checks["links_found"] = found_links
    checks["links_relation_correct"] = relation_ok

    expected_pairs = {(s, t) for s, t, _ in expect.get("links", [])}
    shortcut = tuple(expect["shortcut"]) if "shortcut" in expect else None
    false_links, shortcuts, unanchored = [], 0, 0
    for s, t, rel in edges:
        if s not in owner or t not in owner:
            unanchored += 1
            continue
        pairs = {(a, b) for a in owner[s] for b in owner[t]}
        if pairs & expected_pairs:
            continue
        if shortcut and shortcut in pairs:
            shortcuts += 1
            continue
        false_links.append(sorted(pairs)[0] + (rel,))
    checks["false_links"] = len(false_links)
    checks["false_link_detail"] = false_links
    checks["unanchored_links"] = unanchored
    if shortcut:
        checks["transitive_shortcuts"] = shortcuts

    conclusions = [u for u in units if u["id"] in ids[expect["conclusion"]]]
    groups = [g for u in conclusions for g in (u.get("metadata") or {}).get("ground_groups", [])]
    if "grounds" in expect:
        kind, anchors_needed = expect["grounds"]
        lowered = [[q.lower() for q in g] for g in groups]
        hit = [[any(a in q for q in g) for a in anchors_needed] for g in lowered]
        if kind == "alternative":
            checks["grounds_structure"] = all(any(row[i] and sum(row) == 1 for row in hit)
                                              for i in range(len(anchors_needed)))
        else:
            checks["grounds_structure"] = any(all(row) for row in hit)
    if "forbidden_ground" in expect:
        checks["forbidden_ground_absent"] = not any(expect["forbidden_ground"] in q.lower()
                                                    for g in groups for q in g)
    if "forbidden_from" in expect:
        bad = {u["id"] for u in match(units, expect["forbidden_from"])}
        checks["homonym_unlinked"] = not any(s in bad or t in bad for s, t, _ in edges)
    if "ground_offset" in expect:
        quote, start = expect["ground_offset"]
        spans = [span for u in conclusions for g in (u.get("metadata") or {}).get("ground_spans", [])
                 for span in g if span and span.get("quote") == quote]
        checks["repeated_quote_offset"] = bool(spans) and all(s.get("start") == start for s in spans)
        checks["repeated_quote_ambiguous"] = any(s.get("status") == "ambiguous" for s in spans)
    if "reconstructed" in expect:
        recon = match(units, expect["reconstructed"])
        checks["reconstruction_present"] = bool(recon)
        checks["reconstruction_has_no_quote"] = bool(recon) and all(
            "source_span" not in (u.get("metadata") or {}) for u in recon)
    meta = [u.get("metadata") or {} for u in units]
    checks["unverified_units"] = sum(m.get("grounding_status") == "unverified" for m in meta)
    checks["unresolved_links"] = sum(len(m.get("unresolved_links", [])) for m in meta)
    return checks


# --- summary --------------------------------------------------------------------

_FLAGS = ("grounds_structure", "forbidden_ground_absent", "homonym_unlinked", "repeated_quote_offset",
          "repeated_quote_ambiguous", "reconstruction_present", "reconstruction_has_no_quote")
_COUNTS = ("expected_links", "links_found", "links_relation_correct", "false_links", "unanchored_links",
           "transitive_shortcuts", "unverified_units", "unresolved_links", "anchors_found", "anchors_total")


def summarise(lines) -> dict:
    """Aggregate scored records across repeats; recall and precision over anchored links."""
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
            if key in r["checks"]:
                row[key] = row.get(key, 0) + r["checks"][key]
        for key in _FLAGS:
            if key in r["checks"]:
                row[key] = row.get(key, 0) + bool(r["checks"][key])
    totals = {key: sum(row.get(key, 0) for row in per_case.values()) for key in _COUNTS}
    found, false = totals["links_found"], totals["false_links"]
    return {
        "milcah_src_commit": header.get("milcah_src_commit"), "model": header.get("model"),
        "extraction_prompt_template_sha256": header.get("extraction_prompt_template_sha256"),
        "calls": calls, "cost_usd": round(cost, 4), "errors": errors,
        "link_recall": round(found / totals["expected_links"], 3) if totals["expected_links"] else None,
        "relation_accuracy": round(totals["links_relation_correct"] / found, 3) if found else None,
        "anchored_link_precision": round(found / (found + false), 3) if found + false else None,
        "totals": totals, "per_case": per_case,
    }


# --- live run -------------------------------------------------------------------

def extract_units(text: str, submit) -> list[dict]:
    framework = ingest_text(text, title="Holdout")
    extractor = HoglahExtractor(HoglahExtractorConfig(model="harness"), submit=submit,
                                per_segment=True, grounded=True)
    return [{"id": u.id, "type": u.type.value, "text": u.text, "segment": u.segment_index,
             "depends_on": u.depends_on, "metadata": u.metadata} for u in extractor.extract(framework)]


def main(argv=None) -> int:
    from scrutiny_trial import ClaudeCliProvider

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--summarise", type=Path, help="summarise a recorded JSONL file (no model calls)")
    args = parser.parse_args(argv)
    if args.summarise:
        with args.summarise.open() as handle:
            print(json.dumps(summarise(handle), indent=2))
        return 0
    if args.out is None:
        parser.error("--out is required for a live run")
    cases = [c for c in CASES if not args.cases or c["id"] in args.cases.split(",")]
    provider = ClaudeCliProvider(args.model, system_prompt=EXTRACTION_SYSTEM)
    sample = build_extraction_prompt(ingest_text("x", title="Holdout"), text="x", grounded=True)
    source_commit = os.environ.get("MILCAH_SRC_COMMIT") or subprocess.run(
        ["git", "-C", str(_REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = "MILCAH_SRC_COMMIT" not in os.environ and bool(subprocess.run(
        ["git", "-C", str(_REPO), "status", "--porcelain", "--", "src"], capture_output=True, text=True).stdout.strip())
    with args.out.open("w") as out:
        out.write(json.dumps({"kind": "header", **provider.describe(), "case_set_version": CASE_SET_VERSION,
                              "milcah_src": MILCAH_SRC, "milcah_src_commit": source_commit,
                              "milcah_src_uncommitted_changes": dirty,
                              "path": "HoglahExtractor(grounded=True, per_segment=True) via injected submit; "
                                      "placement not exercised",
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
                    units = extract_units(case["text"], submit)
                    record.update(units=units, checks=score_case(case, units))
                except Exception as exc:  # recorded, never hidden
                    record["error"] = f"{type(exc).__name__}: {exc}"
                record["calls"] = calls
                out.write(json.dumps(record) + "\n")
                out.flush()
                print(case["id"], repeat, record.get("checks", record.get("error")), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
