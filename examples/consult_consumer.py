"""A minimal consumer of milcah.consult/1, shaped like Abigail's intended use.

This is NOT Abigail's host adapter (that does not consume Milcah yet); it
exercises the actual library contract the way Abigail's M2.2 step describes:
consult Milcah on a conflicting new statement and retain the support and
contrary evidence without overwriting the original or adopting a conclusion.

    ledger = HeldStatements({"p1": "...", "p2": "..."})
    outcome = ledger.consider("c1", "new statement", submit)

Run live (one model call through the already-authorised Claude Code CLI):

    .venv/bin/python examples/consult_consumer.py --claude-model claude-opus-5-5
"""

from __future__ import annotations

import argparse
import copy
import json
import sys

from milcah.consult import consult, text_sha256, validate_consult_result


class HeldStatements:
    """The consumer's own record. Milcah output is attached as evidence; nothing
    held is rewritten and the candidate is kept as proposed, never adopted."""

    def __init__(self, statements: dict[str, str], *, scope: dict | None = None) -> None:
        self.statements = {sid: {"id": sid, "text": text, "status": "held", "evidence": []}
                           for sid, text in statements.items()}
        self.scope = scope or {"mind": "synthetic", "grant": "read"}
        self.proposed: dict[str, dict] = {}

    def consider(self, candidate_id: str, text: str, submit) -> dict:
        request = {"request_id": f"consider:{candidate_id}", "scope": self.scope,
                   "propositions": [{"id": s["id"], "text": s["text"]} for s in self.statements.values()],
                   "candidate": {"id": candidate_id, "text": text}, "max_model_calls": 1}
        before = copy.deepcopy(self.statements)
        result = consult(request, submit)
        errors = validate_consult_result(result, request)
        if errors:  # a result that fails deterministic validation is not retained
            return {"retained": False, "errors": errors, "result": result}
        self.proposed[candidate_id] = {"id": candidate_id, "text": text, "status": "proposed",
                                       "text_sha256": text_sha256(text), "evidence": []}
        records = self.statements | self.proposed
        for relation in result["relations"]:
            target = records.get(relation["dependent"].get("proposition_id"))
            if target is not None:
                target["evidence"].append({"kind": relation["polarity"], "relation": relation["relation"],
                                           "ground": relation["ground"], "from": result["request_id"]})
        for entry in result["dissonance"]:
            for side in entry["between"]:
                target = records.get(side.get("proposition_id"))
                if target is not None:
                    target["evidence"].append({"kind": "dissonance", "basis": entry["basis"],
                                               "with": [s for s in entry["between"] if s is not side],
                                               "from": result["request_id"]})
        unchanged = all(self.statements[k]["text"] == before[k]["text"] and self.statements[k]["status"] == "held"
                        for k in before)
        return {"retained": True, "originals_unchanged": unchanged, "stop": result["stop"]["reason"],
                "bearing": result["bearing"], "no_change": result["no_change"], "unknowns": [u["kind"] for u in result["unknowns"]],
                "result": result}


DEMO = {
    "held": {"p1": "The depot check on Monday found the parcel seal intact.",
             "p2": "The parcel can be released to the customer because its seal is intact."},
    "candidate": ("c1", "On Tuesday the courier photographed the parcel with a broken seal."),
}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--claude-model", required=True)
    args = parser.parse_args(argv)
    from milcah.routes import ClaudeCliRoute

    route = ClaudeCliRoute(args.claude_model)
    ledger = HeldStatements(DEMO["held"])
    outcome = ledger.consider(*DEMO["candidate"], route)
    print(json.dumps({"outcome": {k: v for k, v in outcome.items() if k != "result"},
                      "statements": ledger.statements, "proposed": ledger.proposed,
                      "model_calls": [{k: v for k, v in c.items() if k != "prompt"} for c in route.calls]}, indent=2))
    return 0 if outcome["retained"] else 1


if __name__ == "__main__":
    sys.exit(main())
