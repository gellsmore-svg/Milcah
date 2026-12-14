"""Evidence-grounded research records.

An examiner returns a structured result. This module stores that result and
compares examiners. Agreement is reported and is not treated as truth.
Coverage figures in the packet are not probabilities. No vote selects a winner.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

Examiner = Callable[[Mapping[str, Any]], Mapping[str, Any]]


class ResearchError(ValueError):
    """The packet or an examiner result broke the research contract."""


def _strings(value: Any, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, Sequence) or isinstance(value, str):
        raise ResearchError(f"{field} must be a list of strings")
    cleaned = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ResearchError(f"{field} must contain non-empty strings")
        cleaned.append(item.strip())
    return tuple(cleaned)


def validate_packet(packet: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(packet, Mapping):
        raise ResearchError("packet must be an object")
    question = packet.get("question")
    if not isinstance(question, str) or not question.strip():
        raise ResearchError("packet.question must be a non-empty string")
    total = packet.get("evidence_total")
    if not isinstance(total, int) or total < 0:
        raise ResearchError("packet.evidence_total must be zero or greater")
    evidence_ids = _strings(packet.get("evidence_ids"), "evidence_ids")
    if total and not evidence_ids:
        raise ResearchError("a packet with evidence must name evidence ids")
    complete = packet.get("evidence_ids_complete")
    if not isinstance(complete, bool):
        raise ResearchError("packet.evidence_ids_complete must be a boolean")
    if complete and len(evidence_ids) != total:
        raise ResearchError("complete evidence ids must match evidence_total")
    if not complete and len(evidence_ids) > total:
        raise ResearchError("evidence ids exceed evidence_total")
    coverage = packet.get("coverage")
    if coverage is not None and not isinstance(coverage, Mapping):
        raise ResearchError("packet.coverage must be an object when set")
    return {
        "question": question.strip(),
        "evidence_total": total,
        "evidence_ids": evidence_ids,
        "evidence_ids_complete": complete,
        "coverage": dict(coverage or {}),
        "constraints": _strings(packet.get("constraints"), "constraints"),
    }


def _examiner_result(raw: Mapping[str, Any], packet: Mapping[str, Any], identity: str) -> dict[str, Any]:
    if not isinstance(raw, Mapping):
        raise ResearchError(f"examiner {identity} returned a non-object")
    if raw.get("declares_truth") is True:
        raise ResearchError(f"examiner {identity} cannot declare truth")
    codified = raw.get("codified")
    if codified is not None and (not isinstance(codified, str) or not codified.strip()):
        raise ResearchError(f"examiner {identity} codified text must be a non-empty string")
    cited = _strings(raw.get("evidence_ids_cited"), "evidence_ids_cited")
    known = set(packet["evidence_ids"])
    unknown = [item for item in cited if item not in known]
    if unknown:
        raise ResearchError(f"examiner {identity} cited evidence that is not in the packet")
    if codified and packet["evidence_total"] and not cited:
        raise ResearchError(f"examiner {identity} stated a meaning without citing evidence")
    return {
        "identity": identity,
        "codified": None if codified is None else codified.strip(),
        "rationale": "" if raw.get("rationale") is None else str(raw.get("rationale")).strip(),
        "evidence_ids_cited": cited,
        "counterexamples": _strings(raw.get("counterexamples"), "counterexamples"),
        "unresolved": _strings(raw.get("unresolved"), "unresolved"),
        "assumptions": _strings(raw.get("assumptions"), "assumptions"),
        "declares_truth": False,
    }


def examine(
    packet: Mapping[str, Any],
    examiners: Sequence[Examiner],
    identities: Sequence[str],
) -> dict[str, Any]:
    """Run examiners independently and preserve disagreement.

    The same function object passed twice is repetition, not independent
    convergence. Callers choose distinct identities when the examiners differ.
    """
    checked = validate_packet(packet)
    if not examiners:
        raise ResearchError("at least one examiner is required")
    if len(examiners) != len(identities):
        raise ResearchError("each examiner needs an identity")
    if len(set(identities)) != len(identities):
        raise ResearchError("examiner identities must be unique")
    results = []
    for examiner, identity in zip(examiners, identities, strict=True):
        if not isinstance(identity, str) or not identity.strip():
            raise ResearchError("examiner identity must be a non-empty string")
        results.append(_examiner_result(examiner(checked), checked, identity.strip()))
    codified = [row["codified"] for row in results if row["codified"]]
    distinct = sorted(set(codified))
    disagree = len(distinct) > 1
    repeated_callable = len(examiners) != len(set(map(id, examiners)))
    return {
        "question": checked["question"],
        "evidence_total": checked["evidence_total"],
        "evidence_ids_complete": checked["evidence_ids_complete"],
        "coverage": checked["coverage"],
        "coverage_is_not_probability": True,
        "examiners": results,
        "distinct_codified": distinct,
        "disagreement": disagree,
        "agreement_is_not_truth": True,
        "resolved": False,
        "resolution_by_vote": False,
        "repeated_examiner": repeated_callable,
        "dissonance": (
            "examiners stated different codified meanings; both are retained"
            if disagree
            else None
        ),
    }


def record_decision(
    packet: Mapping[str, Any],
    *,
    authority: str,
    rationale: str,
    codified: str | None,
    evidence_ids_cited: Sequence[str],
    unresolved: Sequence[str] = (),
    rejected: Sequence[str] = (),
    counterexamples: Sequence[str] = (),
) -> dict[str, Any]:
    """Record an explicit decision. The caller supplies the rationale."""
    checked = validate_packet(packet)
    if not isinstance(authority, str) or not authority.strip():
        raise ResearchError("authority must be a non-empty string")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ResearchError("a decision requires a rationale")
    if codified is not None and (not isinstance(codified, str) or not codified.strip()):
        raise ResearchError("codified text must be a non-empty string when set")
    cited = _strings(evidence_ids_cited, "evidence_ids_cited")
    if codified and checked["evidence_total"] and not cited:
        raise ResearchError("a codified decision must cite evidence")
    unknown = [item for item in cited if item not in set(checked["evidence_ids"])]
    if unknown:
        raise ResearchError("decision cited evidence that is not in the packet")
    return {
        "question": checked["question"],
        "authority": authority.strip(),
        "rationale": rationale.strip(),
        "codified": None if codified is None else codified.strip(),
        "evidence_ids_cited": cited,
        "unresolved": _strings(unresolved, "unresolved"),
        "rejected": _strings(rejected, "rejected"),
        "counterexamples": _strings(counterexamples, "counterexamples"),
        "coverage": checked["coverage"],
        "coverage_is_not_probability": True,
        "resolution_by_vote": False,
        "established_truth": False,
    }
