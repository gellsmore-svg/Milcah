"""Update the pending Milcah proposal after the direct-conflict holdout, through SCL.

Replaces the stale gap on requirement-typed-rational-relations and cites the
new evidence section. Checks both expected revisions first; approves nothing.

    PYTHONPATH=<SCL checkout at bd79071>/src/tooling .venv/bin/python \\
        design-work/product-iomr/iomr-amendment-conflict-2026-12-09.py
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
PENDING = "f86851ed647c5c1b0a1b651ada5966ff36710ac90c2e7f107e09022e4b848862"
SOURCE = {"alias": "polarity-evidence-2026-12-09-r2",
          "path": "design-work/product-iomr/rational-polarity-evidence-2026-12-09.md",
          "ref": "cd883ffdde2748361ee54846523580b7cd954d51"}
EVIDENCE = ("polarity-evidence-2026-12-09-r2:design-work/product-iomr/rational-polarity-evidence-2026-12-09.md"
            "#Direct conflict link (`562e4a0`)")
GAPS = ("Polarity and conflict links are opt-in on the grounded path. A statement of absence is sometimes also "
        "linked as undermining evidence (2/3 trials with conflict guidance); per-segment extraction cannot link "
        "across segments; placement is not exercised.")


def main() -> int:
    service = ModelService(ROOT)
    current = service.execute("get_proposal", proposal_id=PROPOSAL)
    if current["model_revision"] != BASE or current["data"]["proposal_revision"] != PENDING:
        print(json.dumps({"error": "revision differs; reconcile first", "base": current["model_revision"],
                          "proposal": current["data"]["proposal_revision"]}))
        return 1
    changes = copy.deepcopy(current["data"]["proposal"]["changes"])
    sources = [i for i, c in enumerate(changes) if c["op"] == "declare_source"]
    if not any(c["op"] == "declare_source" and c["source"]["alias"] == SOURCE["alias"] for c in changes):
        changes.insert(sources[-1] + 1, {"op": "declare_source", "source": SOURCE})
    for change in changes:
        if change["op"] == "add_record" and change["record"]["id"] == "requirement-typed-rational-relations":
            meta = change["record"]["metadata"]
            meta["gaps"] = GAPS
            if EVIDENCE not in meta["evidence"]:
                meta["evidence"].append(EVIDENCE)
    updated = service.execute("update_proposal", proposal_id=PROPOSAL, changes=changes,
                              expected_revision=BASE, expected_proposal_revision=PENDING)
    validation = service.execute("validate_proposal", proposal_id=PROPOSAL)
    preview = service.execute("preview_change", proposal_id=PROPOSAL)["data"]
    print(json.dumps({"update_findings": updated["findings"], "changes": len(changes),
                      "proposal_revision": (updated.get("data") or {}).get("proposal_revision"),
                      "validation": (validation.get("data") or {}).get("validation_status"),
                      "validation_findings": validation["findings"],
                      "candidate_revision": preview["approval_payload"]["candidate_revision"],
                      "destructive": len(preview["destructive_changes"]), "state": preview.get("state")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
