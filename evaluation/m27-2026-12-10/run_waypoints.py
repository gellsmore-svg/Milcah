"""Capture Milcah's exact prompts, then replay raw frontier replies through consult and inspect_transitions.

    python run_waypoints.py capture OUT_DIR          # writes prompt-<id>.txt
    python run_waypoints.py replay  OUT_DIR          # reads reply-<id>.txt, writes results.json
"""
import json
import sys
from pathlib import Path

from milcah.consult import consult
from milcah.substantiation import inspect_transitions

HERE = Path(__file__).resolve().parent
mode, out = sys.argv[1], Path(sys.argv[2])
cases = json.loads((HERE / "waypoint-cases.json").read_text())["cases"]
out.mkdir(parents=True, exist_ok=True)
results = {}
for case in cases:
    if mode == "capture":
        def submit(prompt, case=case):
            (out / f"prompt-{case['id']}.txt").write_text(prompt)
            raise RuntimeError("captured")
        consult(case["request"], submit)
    else:
        reply = (out / f"reply-{case['id']}.txt").read_text()
        result = consult(case["request"], lambda prompt: reply)
        entry = {"stop": result["stop"], "coverage": result["coverage"]}
        try:
            entry["scrutiny"] = inspect_transitions(result, case["request"], case["transitions"])
        except ValueError as exc:
            entry["scrutiny_error"] = str(exc)
        results[case["id"]] = entry
if mode == "replay":
    (out / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    print({k: v["stop"]["reason"] for k, v in results.items()})
