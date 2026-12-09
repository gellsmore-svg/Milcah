"""Independent controls for the grouped grounds product trial."""

import json
import sys
from pathlib import Path


def score(case):
    units = case["units"]
    metadata = [unit["metadata"] for unit in units]
    return {
        "typed_conclusion": any(unit["type"] == "conclusion" for unit in units),
        "explicit_warrant": any(row.get("warrant_status") == "explicit" for row in metadata),
        "reconstructed_warrant": any(row.get("warrant_status") == "reconstructed" for row in metadata),
        "separately_labelled_testimony": any(row.get("source_role") == "testimony" for row in metadata),
        "separately_labelled_popularity": any(row.get("source_role") == "popularity" for row in metadata),
        "joint_grounds": any(
            len(group) > 1 for row in metadata for group in row.get("ground_groups", [])
        ),
        "alternative_grounds": any(len(row.get("ground_groups", [])) > 1 for row in metadata),
        "explicit_dependency_links": any(unit["depends_on"] for unit in units),
    }


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps({name: score(case) for name, case in data["cases"].items()}, indent=2))
