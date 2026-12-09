"""Summarise a scrutiny_trial JSONL file: per-case check pass counts, symmetry, errors, cost."""

from __future__ import annotations

import json
import sys
from collections import defaultdict


def summarise(lines) -> dict:
    records = [json.loads(line) for line in lines if line.strip()]
    header = next((r for r in records if r.get("kind") == "header"), {})
    checks: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    symmetry: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    basis: dict[str, str] = {}
    errors, trials, cost, tokens_in, tokens_out, wall = [], 0, 0.0, 0, 0, 0.0
    for r in records:
        if r.get("kind") in ("argument", "semantic"):
            trials += 1
            cost += r.get("cost_usd") or 0
            tokens_in += r.get("input_tokens") or 0
            tokens_out += r.get("output_tokens") or 0
            wall += r.get("wall_s") or 0
            basis[r["case"]] = r.get("rubric_basis", "a-priori")
            label = r["case"] + (" (swapped)" if r.get("swapped") else "")
            for key in ("provider_error", "evaluation_error"):
                if key in r:
                    errors.append({"case": label, "repeat": r.get("repeat"), key: r[key][:200]})
            for name, passed in (r.get("checks") or {}).items():
                tally = checks[r["case"]][name]
                tally[0] += bool(passed)
                tally[1] += 1
        elif r.get("kind") == "symmetry" and r.get("result") is not None:
            symmetry[r["case"]][0] += r["result"]["consistent"]
            symmetry[r["case"]][1] += 1
    return {
        "model": header.get("model"), "provider": header.get("provider"), "trials": trials,
        "cost_usd": round(cost, 4), "input_tokens": tokens_in, "output_tokens": tokens_out,
        "wall_s": round(wall, 1), "errors": errors,
        "checks": {case: {name: f"{p}/{n}" for name, (p, n) in names.items()} for case, names in checks.items()},
        "rubric_basis": {case: b for case, b in basis.items() if b != "a-priori"},
        "symmetry_consistent": {case: f"{p}/{n}" for case, (p, n) in symmetry.items()},
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as handle:
        print(json.dumps(summarise(handle), indent=2))
