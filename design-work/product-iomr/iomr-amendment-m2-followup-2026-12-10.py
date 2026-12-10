"""Apply the owner's staged position/coherence input, then the M2 follow-up evidence, through SCL.

Step 1 appends POSITION-COHERENCE-AMENDMENT-REQUEST.json's 7 operations unchanged
(after checking no id overlaps the pending proposal). Step 2 cites the consult/2
and v4 evidence on two existing requirements. Both use update_proposal with
exact expected revisions; nothing is approved.

    PYTHONPATH=<SCL checkout at bd79071>/src/tooling .venv/bin/python \\
        design-work/product-iomr/iomr-amendment-m2-followup-2026-12-10.py
"""

from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

from scl.service import ModelService

ROOT = Path(os.environ.get("MILCAH_ROOT") or Path(__file__).resolve().parents[2])
PROPOSAL = "proposal-2fcadc68b8f220ff1975a940"
BASE = "67ab9b579b58ca991bdcec86e04f6467fec5a4e1ea73cbcffb80270ef0f1d610"
STAGED = ROOT / "design-work/product-iomr/POSITION-COHERENCE-AMENDMENT-REQUEST.json"
SOURCE = {"alias": "polarity-evidence-2026-12-10-r4",
          "path": "design-work/product-iomr/rational-polarity-evidence-2026-12-09.md",
          "ref": "fa19f6fbfa0a160bd9262bcdee41868128cb466a"}
DOC = "polarity-evidence-2026-12-10-r4:design-work/product-iomr/rational-polarity-evidence-2026-12-09.md#"
UPDATES = {
    "requirement-consumer-receives-evidence-not-adoption": {
        "evidence": [DOC + "A. `milcah.consult/2` (`9cdea05`)", DOC + "B. Bearing instead of a bare no-change",
                     DOC + "D. Live consumer check on consult/2"],
        "gaps": "consult/2 is hardened and exercised live through an example consumer on Opus and, by a concurrent "
                "session, on GPT-6.2-Sol; Abigail's host adapter does not consume it yet and no host has discovered "
                "the Keturah declaration. Validation proves shape and fidelity to the request, not truth or "
                "authority. Which Abigail intent it informs remains OQ-001."},
    "requirement-typed-rational-relations": {
        "evidence": [DOC + "C. Kinds of negative information (`e8d9d91`)"],
        "gaps": "Opt-in on the grounded path. On the v4 holdout the integrated guidance found 16/21 links with "
                "12/16 polarity correct; uncertain testimony stayed unlinked (0/3 in every arm) and the model "
                "hedges with unknown polarity on permission conclusions. Per-segment extraction cannot link across "
                "segments; placement is not exercised; unanchored links are recorded but not scored."},
}


def _changes(service):
    current = service.execute("get_proposal", proposal_id=PROPOSAL)
    return current["model_revision"], current["data"]["proposal_revision"], current["data"]["proposal"]["changes"]


def _ids(change):
    for key in ("record", "relationship"):
        if key in change:
            return change[key].get("id")
    return change.get("source", {}).get("alias") or change.get("question", {}).get("ID")


def _update(service, changes, expected):
    updated = service.execute("update_proposal", proposal_id=PROPOSAL, changes=changes,
                              expected_revision=BASE, expected_proposal_revision=expected)
    if updated["findings"]:
        raise SystemExit(json.dumps({"update_findings": updated["findings"]}, indent=2))
    return updated["data"]["proposal_revision"]


def main() -> int:
    service = ModelService(ROOT)
    staged = json.loads(STAGED.read_text(encoding="utf-8"))
    base, pending, changes = _changes(service)
    report = {"base": base, "start": pending, "staged_expected": staged["expected_proposal_revision"]}
    if base != BASE or base != staged["base_revision"] or pending != staged["expected_proposal_revision"]:
        print(json.dumps({"error": "staged input is stale; reconcile first", **report}, indent=2))
        return 1
    existing = {_ids(c) for c in changes}
    overlap = sorted({_ids(c) for c in staged["changes"]} & existing)
    if overlap:
        print(json.dumps({"error": "staged ids overlap the pending proposal", "overlap": overlap}, indent=2))
        return 1
    report["after_staged"] = _update(service, changes + staged["changes"], pending)
    report["staged_ops"] = len(staged["changes"])
    _, _, changes = _changes(service)
    changes = copy.deepcopy(changes)
    last_source = max(i for i, c in enumerate(changes) if c["op"] == "declare_source")
    if SOURCE["alias"] not in existing:
        changes.insert(last_source + 1, {"op": "declare_source", "source": SOURCE})
    for change in changes:
        update = UPDATES.get(change.get("record", {}).get("id"))
        if change["op"] == "add_record" and update:
            meta = change["record"]["metadata"]
            meta["evidence"] += [e for e in update["evidence"] if e not in meta["evidence"]]
            meta["gaps"] = update["gaps"]
    report["after_evidence"] = _update(service, changes, report["after_staged"])
    validation = service.execute("validate_proposal", proposal_id=PROPOSAL)
    preview = service.execute("preview_change", proposal_id=PROPOSAL)["data"]
    report.update(changes=len(changes), validation=validation["data"]["validation_status"],
                  validation_findings=validation["findings"],
                  candidate=preview["approval_payload"]["candidate_revision"],
                  destructive=len(preview["destructive_changes"]), state=preview["state"])
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
