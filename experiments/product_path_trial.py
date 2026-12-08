"""Run Milcah extraction and placement through an injected frontier harness."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from milcah.extraction import extract
from milcah.hoglah_extractor import HoglahExtractor, HoglahExtractorConfig
from milcah.ingestion import ingest_text
from milcah.ontology import build_ontology
from milcah.ontology_placement import refine_placement

TEXTS = {
    "original": (
        "The inspection log records a successful restoration at 09:00. A supervisor says "
        "the backup also passed yesterday, but did not observe the test. Most staff call it "
        "reliable. Only a successful restoration together with a matching inventory can "
        "justify readiness. A later standalone restoration may justify a retry decision. "
        "The inventory is unavailable. Therefore current readiness remains unestablished."
    ),
    "reordered": (
        "Most staff call the backup reliable. The supervisor reported a pass yesterday "
        "without witnessing it. At 09:00 the inspection log shows a successful restore. "
        "The inventory is unavailable. A restore later on its own can justify trying again, "
        "while readiness requires both a successful restore and an inventory match. "
        "Consequently readiness remains unestablished."
    ),
}


def inspect_product_path(text, submit, model, *, grounded=False):
    framework = ingest_text(text, title="Synthetic audit")
    extractor = HoglahExtractor(HoglahExtractorConfig(model=model), submit=submit, per_segment=True, grounded=grounded)
    units = extract(framework, extractor)
    ontology = refine_placement(build_ontology(framework.id, units), submit=submit, model=model)
    return {
        "framework_id": framework.id,
        "units": [
            {"id": unit.id, "type": unit.type.value, "text": unit.text,
             "segment": unit.segment_index, "depends_on": unit.depends_on, "metadata": unit.metadata,
             "placement": ontology.nodes[unit.id].placement.value,
             "placement_source": ontology.nodes[unit.id].metadata.get("placement_source")}
            for unit in units
        ],
        "stop_reason": "placement_pass_completed" if units else "no_parsed_units",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--grounded", action="store_true")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    journal = []

    def submit(prompt, model):
        with tempfile.TemporaryDirectory() as root:
            response = Path(root) / "response.txt"
            subprocess.run(
                ["codex", "exec", "--ephemeral", "--ignore-user-config", "--ignore-rules",
                 "--skip-git-repo-check", "--sandbox", "read-only", "-m", model,
                 "-c", "model_reasoning_effort=medium", "-o", str(response), "--json", "-"],
                input=prompt, text=True, cwd=root, check=True, capture_output=True, timeout=180,
            )
            raw = response.read_text()
        journal.append({"input": prompt, "output": raw})
        return raw

    tests = {name: inspect_product_path(text, submit, args.model, grounded=args.grounded)
             for name, text in TEXTS.items()}
    args.output.write_text(json.dumps({"model": args.model, "route": "Codex CLI",
                                      "calls": journal, "cases": tests}, indent=2) + "\n")


if __name__ == "__main__":
    main()
