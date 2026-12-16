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
    if packet.get("retrieval_is_not_examination") is False:
        raise ResearchError("retrieving evidence ids is not examination")
    occurrences = _occurrence_records(packet.get("occurrences"), evidence_ids)
    checked = {
        "question": question.strip(),
        "evidence_total": total,
        "evidence_ids": evidence_ids,
        "evidence_ids_complete": complete,
        "coverage": dict(coverage or {}),
        "constraints": _strings(packet.get("constraints"), "constraints"),
        "occurrences": occurrences,
        "retrieval_is_not_examination": True,
    }
    lexical_id = packet.get("lexical_id")
    if lexical_id is not None:
        if not isinstance(lexical_id, str) or not lexical_id.startswith("lex:"):
            raise ResearchError("packet.lexical_id must be a lexical id")
        checked["lexical_id"] = lexical_id
    definitions = packet.get("semantic_definitions")
    if definitions is not None:
        if not isinstance(definitions, list) or not all(isinstance(item, Mapping) for item in definitions):
            raise ResearchError("packet.semantic_definitions must be a list of objects")
        for item in definitions:
            if not isinstance(item.get("definition_id"), str) or not item.get("definition_id").strip():
                raise ResearchError("a semantic definition needs a definition id")
        checked["semantic_definitions"] = [dict(item) for item in definitions]
    dissonant = packet.get("dissonant_occurrence_ids")
    if dissonant is not None:
        named = _strings(dissonant, "dissonant_occurrence_ids") if dissonant else ()
        unknown = [item for item in named if item not in set(evidence_ids)]
        if unknown:
            raise ResearchError("a dissonant occurrence is not in the packet")
        checked["dissonant_occurrence_ids"] = list(named)
    return checked


def _occurrence_records(occurrences: Any, evidence_ids: tuple[str, ...]) -> list[dict[str, Any]] | None:
    """Keep source wording when the caller supplied it. Ids alone are not that wording."""
    if occurrences is None:
        return None
    if not isinstance(occurrences, (list, tuple)):
        raise ResearchError("packet.occurrences must be a list when set")
    known = set(evidence_ids)
    recorded = []
    seen: list[str] = []
    for item in occurrences:
        if not isinstance(item, Mapping):
            raise ResearchError("an occurrence record must be an object")
        occurrence_id = item.get("occurrence_id")
        surface = item.get("surface")
        reference = item.get("reference")
        if not isinstance(occurrence_id, str) or occurrence_id not in known:
            raise ResearchError("occurrence record names evidence that is not in the packet")
        if not isinstance(surface, str) or surface == "":
            raise ResearchError("occurrence record needs the source surface")
        if not isinstance(reference, str) or not reference.strip():
            raise ResearchError("occurrence record needs a reference")
        features = item.get("features")
        if features is None:
            features = []
        if not isinstance(features, list) or not all(isinstance(feature, str) for feature in features):
            raise ResearchError("occurrence features must be strings")
        morph_raw = item.get("morph_raw")
        if morph_raw is None:
            morph_raw = ""
        if not isinstance(morph_raw, str):
            raise ResearchError("occurrence morph_raw must be a string")
        lemma_id = item.get("lemma_id")
        if lemma_id is not None and not isinstance(lemma_id, str):
            raise ResearchError("occurrence lemma_id must be a string when set")
        language = item.get("language")
        if language is not None and not isinstance(language, str):
            raise ResearchError("occurrence language must be a string when set")
        source_revision = item.get("source_revision")
        if source_revision is not None and not isinstance(source_revision, str):
            raise ResearchError("occurrence source_revision must be a string when set")
        record = {
            "occurrence_id": occurrence_id,
            "reference": reference,
            "surface": surface,
            "morph_raw": morph_raw,
            "features": features,
            "lemma_id": lemma_id,
            "language": language,
            "source_revision": source_revision,
        }
        if "context" in item and item.get("context") is not None:
            record["context"] = _occurrence_context(item.get("context"))
        recorded.append(record)
        seen.append(occurrence_id)
    if len(seen) != len(set(seen)):
        raise ResearchError("occurrence records must be unique")
    if set(seen) != known:
        raise ResearchError("every named evidence id needs its source wording")
    return recorded


def _occurrence_context(value: Any) -> dict[str, Any]:
    """Verse-token context supplied by the caller. This function does not infer syntax."""
    if not isinstance(value, Mapping):
        raise ResearchError("occurrence context must be an object")
    available = value.get("available")
    if not isinstance(available, bool):
        raise ResearchError("occurrence context.available must be a boolean")
    before = value.get("before") or []
    after = value.get("after") or []
    if not isinstance(before, list) or not all(isinstance(part, str) for part in before):
        raise ResearchError("occurrence context.before must be a list of strings")
    if not isinstance(after, list) or not all(isinstance(part, str) for part in after):
        raise ResearchError("occurrence context.after must be a list of strings")
    record: dict[str, Any] = {
        "available": available,
        "before": list(before),
        "after": list(after),
        "inferred": False,
    }
    for key in ("sequence_id", "reason"):
        item = value.get(key)
        if item is None:
            continue
        if not isinstance(item, str):
            raise ResearchError(f"occurrence context.{key} must be a string")
        record[key] = item
    for key in ("position", "verse_length"):
        item = value.get(key)
        if item is None:
            continue
        if not isinstance(item, int) or item < 0:
            raise ResearchError(f"occurrence context.{key} must be zero or greater")
        record[key] = item
    return record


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
    if "examined_occurrence_ids" not in raw:
        examined: tuple[str, ...] = ()
        stated = False
    else:
        supplied = raw.get("examined_occurrence_ids")
        examined = _strings(supplied, "examined_occurrence_ids") if supplied else ()
        outside = [item for item in examined if item not in known]
        if outside:
            raise ResearchError(f"examiner {identity} examined an occurrence that is not in the packet")
        stated = True
    group = raw.get("examination_group")
    if group is None:
        reason = None
    elif not isinstance(group, str) or not group.strip():
        raise ResearchError(f"examiner {identity} examination group needs a reason")
    elif not examined:
        raise ResearchError(f"examiner {identity} named a group without the occurrences it covers")
    else:
        reason = group.strip()
    return {
        "identity": identity,
        "codified": None if codified is None else codified.strip(),
        "rationale": "" if raw.get("rationale") is None else str(raw.get("rationale")).strip(),
        "evidence_ids_cited": cited,
        "examined_occurrence_ids": list(examined),
        "examination_was_stated": stated,
        "examination_group": reason,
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
    examined = sorted({item for row in results for item in row["examined_occurrence_ids"]})
    total = checked["evidence_total"]
    listed = checked["evidence_ids"]
    unexamined_ids = [item for item in listed if item not in set(examined)] if checked["evidence_ids_complete"] else None
    return {
        "question": checked["question"],
        "evidence_total": total,
        "evidence_ids_complete": checked["evidence_ids_complete"],
        "coverage": checked["coverage"],
        "coverage_is_not_probability": True,
        "examiners": results,
        "examined_occurrence_ids": examined,
        "unexamined_occurrence_ids": unexamined_ids,
        "examination_coverage": {
            "retrieved": total,
            "examined": len(examined),
            "unexamined": total - len(examined),
            "coverage_is_not_probability": True,
        },
        "citation_is_not_examination": True,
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
    examined_occurrence_ids: Sequence[str] | None = None,
    examination_group: str | None = None,
) -> dict[str, Any]:
    """Record an explicit decision. The caller supplies the rationale.

    Citing an evidence id does not record that the occurrence was examined.
    """
    checked = validate_packet(packet)
    if not isinstance(authority, str) or not authority.strip():
        raise ResearchError("authority must be a non-empty string")
    if not isinstance(rationale, str) or not rationale.strip():
        raise ResearchError("a decision requires a rationale")
    if codified is not None and (not isinstance(codified, str) or not codified.strip()):
        raise ResearchError("codified text must be a non-empty string when set")
    cited = _strings(evidence_ids_cited, "evidence_ids_cited")
    known = set(checked["evidence_ids"])
    if codified and checked["evidence_total"] and not cited:
        raise ResearchError("a codified decision must cite evidence")
    unknown = [item for item in cited if item not in known]
    if unknown:
        raise ResearchError("decision cited evidence that is not in the packet")
    if examined_occurrence_ids is None:
        examined: tuple[str, ...] = ()
        stated = False
    else:
        examined = _strings(examined_occurrence_ids, "examined_occurrence_ids") if examined_occurrence_ids else ()
        if len(examined) != len(set(examined)):
            raise ResearchError("examined occurrence ids must be unique")
        outside = [item for item in examined if item not in known]
        if outside:
            raise ResearchError("decision examined an occurrence that is not in the packet")
        stated = True
    if examination_group is None:
        reason = None
    elif not isinstance(examination_group, str) or not examination_group.strip():
        raise ResearchError("examination group needs a reason")
    elif not examined:
        raise ResearchError("examination group needs the occurrences it covers")
    else:
        reason = examination_group.strip()
    unexamined_ids = None
    if stated and checked["evidence_ids_complete"]:
        examined_known = set(examined)
        unexamined_ids = [item for item in checked["evidence_ids"] if item not in examined_known]
    return {
        "question": checked["question"],
        "authority": authority.strip(),
        "rationale": rationale.strip(),
        "codified": None if codified is None else codified.strip(),
        "evidence_ids_cited": cited,
        "examined_occurrence_ids": list(examined),
        "examination_was_stated": stated,
        "examination_group": reason,
        "unexamined_occurrence_ids": unexamined_ids,
        "examination_coverage": {
            "retrieved": checked["evidence_total"],
            "examined": len(examined) if stated else 0,
            "unexamined": checked["evidence_total"] - (len(examined) if stated else 0),
            "coverage_is_not_probability": True,
        },
        "citation_is_not_examination": True,
        "unresolved": _strings(unresolved, "unresolved"),
        "rejected": _strings(rejected, "rejected"),
        "counterexamples": _strings(counterexamples, "counterexamples"),
        "coverage": checked["coverage"],
        "coverage_is_not_probability": True,
        "resolution_by_vote": False,
        "established_truth": False,
    }
