"""Amend the pending Milcah IOMR proposal with M1/M2.2 evidence, through the SCL service.

Reads the live proposal through ModelService, keeps every existing change,
adds sources, evidence, four owner-stated requirements, their trace links and
OQ-005, and submits the whole list with update_proposal against the exact
base and proposal revisions. It approves nothing.

    PYTHONPATH=<SCL checkout at bd79071>/src/tooling .venv/bin/python \
        design-work/product-iomr/iomr-amendment-m2-2026-12-09.py [--dry-run]
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path

from scl.service import ModelService

ROOT = Path(os.environ.get("MILCAH_ROOT") or Path(__file__).resolve().parents[2])
PROPOSAL = "proposal-2fcadc68b8f220ff1975a940"
BASE = "67ab9b579b58ca991bdcec86e04f6467fec5a4e1ea73cbcffb80270ef0f1d610"
PENDING = "bb70b6c76584343cc9dda332892a2d1917055be301acc908d95693f6a544f05b"

SOURCES = [
    {"alias": "owner-direction-m1-m2-2026-12-09", "path": "BUILD-NEXT.md",
     "ref": "888bb022f53352791396ae3cc1fd26775feaa14b"},
    {"alias": "live-scrutiny-evidence-2026-12-08", "path": "design-work/product-iomr/live-scrutiny-evidence-2026-12-08.md",
     "ref": "c97cab1bb60f828a1b7e58a48738feb66a106f00"},
    {"alias": "grounded-links-evidence-2026-12-09", "path": "design-work/product-iomr/grounded-links-evidence-2026-12-09.md",
     "ref": "2dcafa39c5eacf8c836d5563822e1a8b36c37c7b"},
    {"alias": "polarity-evidence-2026-12-09", "path": "design-work/product-iomr/rational-polarity-evidence-2026-12-09.md",
     "ref": "17f3102ed6f4ec6dd75607b9a6a370e87df1c0e8"},
]
M2 = "owner-direction-m1-m2-2026-12-09:BUILD-NEXT.md#P1 (parallel, cognitive quality critical) — rational coherence, M2.2"
M1 = "owner-direction-m1-m2-2026-12-09:BUILD-NEXT.md#P1 — grounded rational relationships"
POL = "polarity-evidence-2026-12-09:design-work/product-iomr/rational-polarity-evidence-2026-12-09.md#"
LINKS = "grounded-links-evidence-2026-12-09:design-work/product-iomr/grounded-links-evidence-2026-12-09.md#"
LIVE = "live-scrutiny-evidence-2026-12-08:design-work/product-iomr/live-scrutiny-evidence-2026-12-08.md#"

EXTRA_EVIDENCE = {
    "requirement-reasoning-units-stay-distinct": [LINKS + "Results (24 trials each)",
                                                  POL + "Holdout: new extractor vs M1 baseline, same model"],
    "requirement-scrutiny-may-remain-unresolved": [POL + "Consult contract (`milcah.consult/1`)"],
    "requirement-milcah-does-not-own-cognition": [POL + "Consult contract (`milcah.consult/1`)", POL + "Live run"],
    "requirement-no-required-supplier": [POL + "Consult contract (`milcah.consult/1`)"],
    "requirement-excluded-signals-do-not-establish-truth": [
        LIVE + "Run 4 — evidence-type contrasts and the untested cases under prompt v2 (9 December)"],
}

NEW_REQUIREMENTS = [
    ({"id": "requirement-typed-rational-relations", "name": "Typed rational relations with polarity",
      "description": "When requested, Milcah SHALL record typed directed relations between reasoning units, keeping "
                     "relation role (premise, warrant, evidence), direction and polarity (supports, undermines, "
                     "unknown) separate. It SHALL distinguish missing evidence from contrary evidence and from "
                     "joint or alternative grounds, and SHALL NOT force a link or treat confidence as truth.",
      "evidence": [M2, M1, LINKS + "Results (24 trials each)", POL + "Holdout: new extractor vs M1 baseline, same model"],
      "acceptance": "On a precommitted raw-text holdout scored against the same model's baseline, report found, "
                    "missed and false anchored links, unanchored links, role and polarity accuracy, missing grounds "
                    "and support wrongly drawn from absent or contrary evidence.",
      "gaps": "Polarity is opt-in on the grounded path. Opposed conclusions are not yet linked directly (0/3 in the "
              "two-speaker case); per-segment extraction cannot link across segments; placement is not exercised."},
     ["model-inspect-reasoning"]),
    ({"id": "requirement-original-proposition-preserved", "name": "Original proposition kept apart from assessment",
      "description": "Milcah SHALL keep an author's original proposition separate from any assessment, "
                     "reconstruction and attribution, and SHALL NOT rewrite the original text with a judgement.",
      "evidence": [M2, POL + "Holdout: new extractor vs M1 baseline, same model", POL + "Live run"],
      "acceptance": "No verdict appears in proposition text on the holdout; consult results echo every original "
                    "byte-identically with its sha256, and judgements appear only as advisory assessments.",
      "gaps": "Verdict detection in the holdout is a precommitted phrase list, not a full fidelity measure."},
     ["model-inspect-reasoning", "model-report-scrutiny"]),
    ({"id": "requirement-exact-source-occurrence", "name": "Exact source occurrence",
      "description": "Milcah SHALL reference stated units and grounds by exact offsets within an identified source "
                     "revision, and SHALL leave a repeated quotation ambiguous rather than guess its occurrence.",
      "evidence": [M1, M2, LINKS + "Misses and what they show", POL + "Holdout: new extractor vs M1 baseline, same model"],
      "acceptance": "Repeated quotations resolve to the intended occurrence or are reported ambiguous with no offset; "
                    "every reference carries the revision its offsets refer to.",
      "gaps": "Source revision is a content hash of the extracted text, not a caller-supplied repository revision."},
     ["model-inspect-reasoning"]),
    ({"id": "requirement-consumer-receives-evidence-not-adoption", "name": "Consumer receives evidence, not adoption",
      "description": "Milcah SHALL let a consumer scrutinise held propositions with a new statement and SHALL return "
                     "exact grounded relations, dissonance, unknowns, a stop reason and whether anything bears on "
                     "the held propositions, without overwriting or adopting them and without selecting a model "
                     "provider for the consumer.",
      "evidence": [M2, POL + "Consult contract (`milcah.consult/1`)", POL + "Live run", POL + "Exit criterion and gaps"],
      "acceptance": "A live model call through the consumer's own route; deterministic validation of every reference "
                    "against the request text; conflicting, supporting, unrelated and missing-ground controls.",
      "gaps": "Exercised through an example consumer; Abigail's host adapter does not consume it yet and no host "
              "has discovered the Keturah declaration. Which Abigail intent it informs remains OQ-001."},
     ["model-report-scrutiny"]),
]

OQ005 = {
    "ID": "OQ-005",
    "Question": "Does competent examiner testimony count as support conditional on stated reliability assumptions, "
                "or as no support, and how is it kept distinct from bare popularity or consensus?",
    "Context": "The owner direction keeps direct observation, testimony conditional on reliability, popularity and "
               "unknown distinct and states that the policy remains open. Live runs 3 and 4 found the instrument, "
               "not the model, decides the answer. The working recommendation in the evidence is engineering "
               "inference only.",
    "Raised by": "M1/M2 tranche",
    "Date raised": "2026-12-09",
    "Status": "open",
    "Risk Level": "Medium",
    "Owner": "product owner",
    "Blocks": "testimony-evidence-policy",
    "Resolution": "",
    "Evidence": LIVE + "Open question for the owner, with working recommendation",
}


def amended(changes: list[dict]) -> list[dict]:
    changes = copy.deepcopy(changes)
    known = {c["source"]["alias"] for c in changes if c["op"] == "declare_source"}
    insert_at = max(i for i, c in enumerate(changes) if c["op"] == "declare_source") + 1
    changes[insert_at:insert_at] = [{"op": "declare_source", "source": s} for s in SOURCES if s["alias"] not in known]
    for change in changes:
        if change["op"] == "add_record" and change["record"]["id"] in EXTRA_EVIDENCE:
            evidence = change["record"].setdefault("metadata", {}).setdefault("evidence", [])
            evidence.extend(e for e in EXTRA_EVIDENCE[change["record"]["id"]] if e not in evidence)
        if change["op"] == "add_question" and change["question"]["ID"] == "OQ-001":
            note = (" M2.2: milcah.consult/1 is exercised independently through an example consumer; Abigail's "
                    "host adapter does not consume it yet.")
            if note not in change["question"]["Context"]:
                change["question"]["Context"] += note
    records = [i for i, c in enumerate(changes) if c["op"] == "add_record"]
    new_records, new_links = [], []
    for spec, models in NEW_REQUIREMENTS:
        new_records.append({"op": "add_record", "record": {
            "id": spec["id"], "type": "Requirement", "name": spec["name"], "description": spec["description"],
            "status": "proposed", "metadata": {"basis": "stated", "evidence": spec["evidence"],
                                               "acceptance": spec["acceptance"], "gaps": spec["gaps"]}}})
        for model in models:
            new_links.append({"op": "add_relationship", "relationship": {
                "type": "specifies", "from": spec["id"], "to": model,
                "rationale": "This constraint governs that interaction and is the check for its outcome.",
                "id": f"{spec['id']}-specifies-{model}"}})
        new_links.append({"op": "add_relationship", "relationship": {
            "type": "constrains", "from": "decision-scrutiny-boundary", "to": spec["id"],
            "rationale": "The stated boundary constrains this record and does not by itself approve the model.",
            "id": f"decision-scrutiny-boundary-constrains-{spec['id']}"}})
    existing = {c["record"]["id"] for c in changes if c["op"] == "add_record"}
    at = records[-1] + 1
    changes[at:at] = [r for r in new_records if r["record"]["id"] not in existing]
    links = {c["relationship"]["id"] for c in changes if c["op"] == "add_relationship"}
    last_link = max(i for i, c in enumerate(changes) if c["op"] == "add_relationship") + 1
    changes[last_link:last_link] = [r for r in new_links if r["relationship"]["id"] not in links]
    if not any(c["op"] == "add_question" and c["question"]["ID"] == "OQ-005" for c in changes):
        changes.append({"op": "add_question", "question": OQ005})
    return changes


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="validate the current proposal only; submit nothing")
    args = parser.parse_args(argv)
    service = ModelService(ROOT)
    current = service.execute("get_proposal", proposal_id=PROPOSAL)
    report = {"base_revision": current["model_revision"],
              "proposal_revision_before": current["data"]["proposal_revision"]}
    if report["base_revision"] != BASE or report["proposal_revision_before"] != PENDING:
        print(json.dumps({"error": "base or pending revision differs; reconcile first", **report}, indent=2))
        return 1
    changes = amended(current["data"]["proposal"]["changes"])
    report["changes_before"] = len(current["data"]["proposal"]["changes"])
    report["changes_after"] = len(changes)
    if not args.dry_run:
        updated = service.execute("update_proposal", proposal_id=PROPOSAL, changes=changes,
                                  expected_revision=BASE, expected_proposal_revision=PENDING)
        report["update_findings"] = updated["findings"]
        report["proposal_revision_after"] = (updated.get("data") or {}).get("proposal_revision")
    validation = service.execute("validate_proposal", proposal_id=PROPOSAL)
    report["validate_proposal"] = {k: validation.get(k) for k in ("status", "findings")} | {
        k: v for k, v in (validation.get("data") or {}).items() if not isinstance(v, (list, dict))}
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
