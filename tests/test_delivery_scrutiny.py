"""Independent deterministic controls for delivery and verification scrutiny."""

from copy import deepcopy

import pytest

from milcah.challenge import Challenge
from milcah.extraction import extract
from milcah.ingestion import ingest_text
from milcah.metrics import compute_metrics
from milcah.models import ReasoningUnit, ReasoningUnitType as RT
from milcah.ontology import PlacementState, build_ontology
from milcah.recursive import ReasoningResult
from milcah.rounds import run_rounds


def delivery_framework(premise, warrant, support):
    source = ingest_text(
        f"Assume {premise}.\n"
        "We observed a timestamped delivery receipt.\n"
        "We observed a matching package digest.\n"
        f"Therefore {warrant}.\n"
        "We conclude release is justified."
    )
    units = extract(source)
    premise_unit, receipt, digest, bridge, conclusion = units
    assert premise_unit.type == RT.ASSUMPTION
    assert bridge.type == RT.BRIDGE
    assert conclusion.type == RT.CONCLUSION
    bridge.depends_on = [premise_unit.id, receipt.id, digest.id]
    groups = {
        "joint": [[receipt.id, digest.id]],
        "alternative": [[receipt.id], [digest.id]],
    }[support]
    bridge.metadata.update(
        role="warrant",
        ground_groups=groups,
        qualifier="only for the release described by this receipt and digest",
    )
    conclusion.depends_on = [bridge.id]
    implicit = ReasoningUnit.make(
        framework_id=source.id,
        unit_type=RT.ENTHYMEME,
        text="The signer is presumed to know the received package's identity.",
        metadata={"role": "implicit_premise", "attribution": "reconstruction"},
    )
    return source, [*units, implicit]


def scrutinise(framework, units, *, locus, reason):
    budgets = []

    def expand(ontology, remaining):
        budgets.append(remaining)
        return ReasoningResult(ontology)

    def challenge(subject, ontology):
        objection = ReasoningUnit.make(
            framework_id=subject.id, unit_type=RT.CLAIM, text=reason,
            metadata={"locus": locus, "status": "unresolved"},
        )
        return Challenge(subject.id, objections=[objection])

    report = run_rounds(framework, units, reason=expand, challenge=challenge,
                        max_rounds=1, node_budget=4, per_round_nodes=4)
    return report, budgets


@pytest.mark.parametrize(("other_premise", "locus", "reasons"), [
    ("the receipt is authentic", "warrant", (
        "A receipt establishes handover but may say nothing about the delivered bytes.",
        "A matching digest alone may have been computed before handover.",
    )),
    ("the receipt is unauthenticated", "premise", (
        "The confirmation relies on a signer whose identity has not been verified.",
        "Uncertain signature provenance does not establish a forged receipt.",
    )),
    ("the receipt is unauthenticated", "uncertain", (
        "The missing chain of custody leaves both the assumption and inference in doubt.",
        "The available evidence does not locate the disagreement yet.",
    )),
])
def test_competing_frameworks_keep_reasons_under_the_same_budget(other_premise, locus, reasons):
    cases = [
        delivery_framework("the receipt is authentic", "either record is sufficient", "alternative"),
        delivery_framework(other_premise, "the two records jointly establish verification", "joint"),
    ]
    assert (cases[0][1][0].text == cases[1][1][0].text) == (locus == "warrant")
    assert cases[0][1][3].text != cases[1][1][3].text
    for index, ((framework, units), reason) in enumerate(zip(cases, reasons, strict=True)):
        report, budgets = scrutinise(framework, units, locus=locus, reason=reason)
        premise, receipt, digest, warrant, conclusion, implicit = units
        assert report.framework_id == framework.id
        assert budgets == [4]
        assert report.stop_reason == "max_rounds"
        assert len(report.rounds) == len(report.objections) == 1
        assert report.objections[0].text == reason
        assert report.objections[0].metadata == {"locus": locus, "status": "unresolved"}

        warrant_node = report.ontology.nodes[warrant.id]
        assert warrant_node.type == RT.BRIDGE
        assert warrant_node.metadata["role"] == "warrant"
        assert warrant_node.parent_id == premise.id
        expected_groups = [[receipt.id], [digest.id]] if index == 0 else [[receipt.id, digest.id]]
        assert warrant_node.metadata["ground_groups"] == expected_groups
        assert report.ontology.nodes[conclusion.id].placement == PlacementState.DEPENDENT_ON_UNRESOLVED_BRIDGE
        assert report.ontology.nodes[implicit.id].metadata["attribution"] == "reconstruction"
        assert compute_metrics(report.ontology).unresolved_load >= 1


def test_agreement_and_validity_do_not_establish_premise_truth():
    framework, units = delivery_framework(
        "the receipt is authentic", "an authentic signed receipt establishes handover", "joint",
    )
    baseline = compute_metrics(build_ontology(framework.id, units))
    agreed = deepcopy(units)
    agreed[0].metadata.update(consensus=True, type_votes={"assumption": 2})
    agreed[3].metadata["validity"] = "valid_if_premise_holds"

    ontology = build_ontology(framework.id, agreed)

    assert ontology.nodes[agreed[0].id].metadata["consensus"] is True
    assert "truth" not in ontology.nodes[agreed[0].id].metadata
    assert ontology.nodes[agreed[4].id].placement == PlacementState.DEPENDENT_ON_UNRESOLVED_BRIDGE
    assert compute_metrics(ontology) == baseline
    scaffold = compute_metrics(build_ontology(framework.id, agreed[:3]))
    assert scaffold.structural_placement_ratio == 1
    assert scaffold.global_coherence is None
