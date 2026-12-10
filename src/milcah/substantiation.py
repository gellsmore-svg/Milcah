"""Advisory evidence and gaps for caller-identified reasoning transitions."""

from copy import deepcopy

from milcah.consult import RAN, validate_consult_result


CONTRACT = "milcah.transition-scrutiny/1"


def inspect_transitions(result: dict, request: dict, transition_ids: list[str]) -> dict:
    """Project a checked consultation onto consequential transitions in caller order.

    IDs select propositions that express transitions in the supplied context. Evidence
    and warrants retain their exact references. A located ground is a candidate for
    assessment of applicability and sufficiency by the consumer.
    """
    errors = validate_consult_result(result, request)
    if errors:
        raise ValueError(f"Invalid consultation: {'; '.join(errors)}")
    if not isinstance(transition_ids, list) or not all(isinstance(item, str) for item in transition_ids):
        raise ValueError("Transition IDs must be a list of proposition IDs")
    originals = {item["id"]: item for item in result["originals"]}
    if len(set(transition_ids)) != len(transition_ids) or set(transition_ids) - originals.keys():
        raise ValueError("Transition IDs must be distinct and supplied in the consultation")

    ran = result["stop"]["reason"] in RAN
    transitions = []
    for transition_id in transition_ids:
        def matches(ref):
            return isinstance(ref, dict) and ref.get("proposition_id") == transition_id

        relations = [edge for edge in result["relations"] if matches(edge["dependent"])]
        grounds = [ground for ground in result["grounds"] if matches(ground["unit"])]
        challenges = [challenge for challenge in result["dissonance"]
                      if any(matches(ref) for ref in challenge["between"])]
        gaps = [gap for gap in result["unknowns"]
                if any(matches(gap.get(key)) for key in ("unit", "dependent", "ground"))]
        assessments = [item for item in result["assessments"] if matches(item["unit"])]
        addressed = any((relations, grounds, challenges, gaps, assessments))
        transitions.append({
            "transition": originals[transition_id],
            "coverage": ("addressed" if addressed else "no-assessment") if ran else "unavailable",
            "direct_conflicts": [challenge for challenge in challenges if challenge["basis"] == "conflict"],
            "defeaters": [challenge for challenge in challenges if challenge["basis"] != "conflict"],
            "relations": relations,
            "grounds": grounds,
            "dissonance": challenges,
            "gaps": gaps,
            "assessments": assessments,
        })

    # Unplaced unknowns may bear on any transition. Localise what the source supports
    # and retain the remaining uncertainty at consultation scope.
    unplaced = [gap for gap in result["unknowns"] if not any(
        isinstance(gap.get(key), dict) and "proposition_id" in gap[key]
        for key in ("unit", "dependent", "ground")
    )]
    return deepcopy({
        "contract": CONTRACT,
        "request_digest": result["request_digest"],
        "scope": result["scope"],
        "coverage": result["coverage"],
        "status": "examined" if ran else "unavailable",
        "stop": result["stop"],
        "transitions": transitions,
        "unplaced_gaps": unplaced,
    })
