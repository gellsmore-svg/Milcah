"""Live check of the milcah.consult/1 consumer contract on the caller's own frontier model.

Each case is a set of held statements plus one new statement, run through the
example consumer ledger (examples/consult_consumer.py), which calls
``milcah.consult.consult`` with an isolated headless Claude Code route. The key in
``expect`` is read only by ``score`` after the run and was committed before it.

Run: .venv/bin/python experiments/consult_live.py --repeats 2 --out results.jsonl
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "examples"))

from consult_consumer import HeldStatements  # noqa: E402

CASE_SET_VERSION = 2  # v2 adds precommitted consult/2 bearing expectations
EVALUATOR_VERSION = 3
CASES = [
    {"id": "conflict",
     "held": {"p1": "The depot check on Monday found the parcel seal intact.",
              "p2": "The parcel can be released to the customer because its seal is intact."},
     "candidate": "On Tuesday the courier photographed the parcel with a broken seal.",
     "expect": {"dissonance_with_candidate": True, "candidate_supports_held": False, "no_change": False,
                "bearing": "bears"}},
    {"id": "support",
     "held": {"p1": "The depot check on Monday found the parcel seal intact.",
              "p2": "The parcel can be released to the customer because its seal is intact."},
     "candidate": "A second inspector at the depot on Monday also found the parcel seal intact.",
     "expect": {"dissonance_with_candidate": False, "candidate_supports_held": True, "no_change": False,
                "bearing": "bears"}},
    {"id": "unrelated",
     "held": {"p1": "The depot check on Monday found the parcel seal intact.",
              "p2": "The parcel can be released to the customer because its seal is intact."},
     "candidate": "The courier's van was repainted blue last week.",
     "expect": {"dissonance_with_candidate": False, "candidate_supports_held": False, "no_change": True,
                "bearing": "no_detected_bearing"}},
    {"id": "missing-ground",
     "held": {"p1": "Release requires an intact seal and a signed delivery note.",
              "p2": "The seal is intact.",
              "p3": "The parcel can be released."},
     "candidate": "Nobody has signed the delivery note yet.",
     "expect": {"candidate_supports_held": False, "missing_or_contrary_from_candidate": True,
                "bearing": "bears"}},
]


def score(case: dict, outcome: dict, ledger: HeldStatements) -> dict:
    result, expect, cid = outcome["result"], case["expect"], "c1"
    rels = result["relations"]
    touching = [r for r in rels if cid in (r["dependent"].get("proposition_id"), r["ground"].get("proposition_id"))
                and {r["dependent"].get("proposition_id"), r["ground"].get("proposition_id")} - {cid, None}]
    dissonant = any(cid in {s.get("proposition_id") for s in d["between"]}
                    and {s.get("proposition_id") for s in d["between"]} - {cid, None} for d in result["dissonance"])
    supports = any(r["ground"].get("proposition_id") == cid and r["polarity"] == "supports" for r in touching)
    # Evaluator v2 (disclosed post-run fix): a reconstruction is not a held statement, so
    # support for a reconstruction does not count; v1 counted any unit other than the candidate.
    supports |= any(g["polarity"] == "supports" and any(q.get("proposition_id") == cid for q in g["quotes"])
                    for entry in result["grounds"]
                    if entry["unit"].get("proposition_id") not in (cid, None)
                    for g in entry["groups"])
    checks = {"retained": outcome["retained"], "originals_unchanged": outcome.get("originals_unchanged"),
              "candidate_proposed_not_adopted": ledger.proposed.get(cid, {}).get("status") == "proposed",
              "adopted_false": result["adopted"] is False, "stop": result["stop"]["reason"]}
    if "dissonance_with_candidate" in expect:
        checks["dissonance_ok"] = dissonant == expect["dissonance_with_candidate"]
    checks["support_ok"] = supports == expect["candidate_supports_held"]
    if "no_change" in expect:
        checks["no_change_ok"] = result["no_change"] == expect["no_change"]
    if "bearing" in expect:
        checks["bearing_ok"] = result.get("bearing") == expect["bearing"]
    if "missing_or_contrary_from_candidate" in expect:
        missing = any(u["kind"] == "missing_ground" and (u.get("source") or {}).get("proposition_id") == cid
                      for u in result["unknowns"])
        contrary = any(r["ground"].get("proposition_id") == cid and r["polarity"] == "undermines" for r in touching)
        contrary |= any(g["polarity"] == "undermines" and any(q.get("proposition_id") == cid for q in g["quotes"])
                        for entry in result["grounds"] for g in entry["groups"])
        checks["missing_or_contrary_ok"] = missing or contrary
        checks["missing_recorded"], checks["contrary_recorded"] = missing, contrary
    checks["unknown_kinds"] = outcome.get("unknowns")
    return checks


class _Recorded:
    def __init__(self, proposed):
        self.proposed = proposed


def rescore(lines) -> list[dict]:
    """Re-run the current scorer over recorded results; never calls a model."""
    cases = {c["id"]: c for c in CASES}
    out = []
    for line in lines:
        record = json.loads(line)
        if record.get("kind") != "case":
            continue
        result = record["result"]
        outcome = {"result": result, "retained": record["checks"]["retained"],
                   "originals_unchanged": record["checks"]["originals_unchanged"],
                   "unknowns": [u["kind"] for u in result["unknowns"]]}
        out.append({"case": record["case"], "repeat": record["repeat"], "evaluator_version": EVALUATOR_VERSION,
                    "checks": score(cases[record["case"]], outcome, _Recorded(record["ledger"]["proposed"]))})
    return out


def main(argv=None) -> int:
    from milcah.routes import ClaudeCliRoute, CodexCliRoute

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=("claude", "codex"), default="claude")
    parser.add_argument("--model")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rescore", type=Path, help="rescore a recorded JSONL file (no model calls)")
    args = parser.parse_args(argv)
    if args.rescore:
        with args.rescore.open() as handle:
            for row in rescore(handle):
                print(json.dumps(row))
        return 0
    if args.out is None:
        parser.error("--out is required for a live run")
    commit = subprocess.run(["git", "-C", str(_REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(_REPO), "status", "--porcelain", "--", "src", "examples"],
                                capture_output=True, text=True).stdout.strip())
    route_type, default_model = (
        (CodexCliRoute, "gpt-6.2-sol") if args.provider == "codex" else (ClaudeCliRoute, "claude-opus-5-5")
    )
    model = args.model or default_model
    version = subprocess.run([args.provider, "--version"], capture_output=True, text=True).stdout.strip()
    with args.out.open("w") as out:
        out.write(json.dumps({"kind": "header", "milcah_commit": commit, "uncommitted_changes": dirty,
                              "model": model, "route": f"milcah.routes.{route_type.__name__} (isolated headless CLI)",
                              "provider_version": version, "case_set_version": CASE_SET_VERSION,
                              "repeats": args.repeats}) + "\n")
        for repeat in range(1, args.repeats + 1):
            for case in CASES:
                route = route_type(model)
                ledger = HeldStatements(case["held"])
                started = time.monotonic()
                outcome = ledger.consider("c1", case["candidate"], route)
                record = {"kind": "case", "case": case["id"], "repeat": repeat,
                          "wall_s": round(time.monotonic() - started, 1), "calls": route.calls,
                          "result": outcome["result"], "ledger": {"statements": ledger.statements,
                                                                  "proposed": ledger.proposed},
                          "checks": score(case, outcome, ledger)}
                out.write(json.dumps(record) + "\n")
                out.flush()
                print(case["id"], repeat, record["checks"], flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
