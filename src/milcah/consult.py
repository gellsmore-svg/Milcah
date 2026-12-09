"""Narrow consumer contract: scrutinise a proposition group (M2.2, for Abigail).

A consumer (Abigail, or a Keturah-discovered host tool) sends the propositions it
already holds plus one candidate statement and its own model route. Milcah runs
its opt-in grounded, polarity-aware extraction over them and returns rational
*evidence*: exact grounded relations with polarity, dissonance, unknowns, any
advisory assessment, a stop reason and a no-change flag. It never rewrites,
adopts, ranks or decides; the consumer keeps its originals and decides.

Cognition and validation are separate: :func:`consult` makes at most one model
call through the caller's ``submit``; :func:`validate_consult_result` is
deterministic and checks every reference against the exact proposition text.

Request::

    {"request_id": str, "scope": <opaque, echoed>,
     "propositions": [{"id": str, "text": str, "source": {"ref": str, "revision": str}}, ...],
     "candidate": {"id": str, "text": str, "source": {...}},
     "max_model_calls": 1}

References in the result are ``{"proposition_id", "quote", "start", "end",
"text_sha256"}`` with offsets into that proposition's own ``text``, or
``{"reconstruction": text}`` for an implicit step Milcah's model supplied.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

from milcah.extraction import POLARITIES, build_extraction_prompt, parse_extraction_response
from milcah.models import Framework, Segment, SourceType

CONTRACT = "milcah.consult/1"
STOP_REASONS = ("completed", "unresolved_dissonance", "no_relations", "provider_unavailable",
                "malformed_output", "budget_exhausted", "invalid_request")
UNKNOWN_KINDS = ("missing_ground", "unknown_polarity", "ambiguous_quote", "unresolved_link",
                 "unverified_unit", "unlocated_unit", "reconstruction")
SEPARATOR = "\n\n"

Submit = Callable[[str], str]


def text_sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_request(request: Any) -> list[str]:
    if not isinstance(request, dict):
        return ["request must be an object"]
    errors = []
    if not isinstance(request.get("request_id"), str) or not request["request_id"]:
        errors.append("request_id must be a non-empty string")
    items = request.get("propositions")
    if not isinstance(items, list):
        errors.append("propositions must be a list")
        items = []
    candidate = request.get("candidate")
    seen = set()
    for label, item in [(f"propositions[{i}]", p) for i, p in enumerate(items)] + [("candidate", candidate)]:
        if not isinstance(item, dict):
            errors.append(f"{label} must be an object")
            continue
        pid, text = item.get("id"), item.get("text")
        if not isinstance(pid, str) or not pid:
            errors.append(f"{label}.id must be a non-empty string")
        elif pid in seen:
            errors.append(f"{label}.id {pid!r} is duplicated")
        seen.add(pid)
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{label}.text must be non-empty")
        elif SEPARATOR in text:
            errors.append(f"{label}.text must not contain a blank line")
    budget = request.get("max_model_calls", 1)
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
        errors.append("max_model_calls must be a non-negative integer")
    return errors


def _compose(request: dict) -> tuple[str, list[tuple[int, int, dict]]]:
    """Held propositions then the candidate, one paragraph each, with their bounds."""
    items = list(request["propositions"]) + [request["candidate"]]
    parts, bounds, at = [], [], 0
    for item in items:
        bounds.append((at, at + len(item["text"]), item))
        parts.append(item["text"])
        at += len(item["text"]) + len(SEPARATOR)
    return SEPARATOR.join(parts), bounds


def _result(request: Any, stop: str, detail: str | None = None, **body) -> dict:
    request = request if isinstance(request, dict) else {}
    held = [p for p in request.get("propositions") or [] if isinstance(p, dict)]
    candidate = request.get("candidate") if isinstance(request.get("candidate"), dict) else None
    originals = [{**p, "text_sha256": text_sha256(p["text"])} for p in held + ([candidate] if candidate else [])
                 if isinstance(p.get("text"), str)]
    return {
        "contract": CONTRACT, "request_id": request.get("request_id"), "scope": request.get("scope"),
        "originals": originals, "candidate_id": (candidate or {}).get("id"),
        "relations": body.get("relations", []), "grounds": body.get("grounds", []),
        "dissonance": body.get("dissonance", []), "unknowns": body.get("unknowns", []),
        "assessments": body.get("assessments", []),
        # None when scrutiny did not run: absence of a result is not "no change".
        "no_change": body.get("no_change"),
        "stop": {"reason": stop, "detail": detail, "model_calls": body.get("model_calls", 0)},
        "adopted": False, "standing": "evidence for the consumer's own judgement; not truth, not adoption",
    }


def consult(request: dict, submit: Submit | None) -> dict:
    """Scrutinise ``request`` with at most one call to the caller's ``submit``.

    ``submit(prompt) -> raw model text`` is the consumer's own authorised route;
    Milcah selects no provider. Failures become stop reasons, never exceptions."""
    errors = validate_request(request)
    if errors:
        return _result(request, "invalid_request", "; ".join(errors))
    if request.get("max_model_calls", 1) < 1:
        return _result(request, "budget_exhausted", "max_model_calls is 0; no model call made")
    if submit is None:
        return _result(request, "provider_unavailable", "no model route supplied")
    composed, bounds = _compose(request)
    framework = Framework.make(title="Proposition group", source_type=SourceType.ARGUMENT_TREE,
                               raw_text=composed,
                               segments=[Segment(index=i, text=b[2]["text"]) for i, b in enumerate(bounds)])
    prompt = build_extraction_prompt(framework, grounded=True, polarity=True)
    try:
        raw = submit(prompt)
    except Exception as exc:  # the consumer's route failed; report, never raise
        return _result(request, "provider_unavailable", f"{type(exc).__name__}: {exc}", model_calls=1)
    units = parse_extraction_response(raw if isinstance(raw, str) else "", framework, grounded=True, polarity=True)
    if not units:
        return _result(request, "malformed_output", "no parseable units in the model reply", model_calls=1)
    return _interpret(request, units, bounds)


def _ref_from_span(span: dict | None, bounds) -> dict | None:
    if not isinstance(span, dict) or not isinstance(span.get("start"), int):
        return None
    for start, end, item in bounds:
        if start <= span["start"] and span["end"] <= end:
            return {"proposition_id": item["id"], "quote": span["quote"], "start": span["start"] - start,
                    "end": span["end"] - start, "text_sha256": text_sha256(item["text"])}
    return None


def _interpret(request: dict, units, bounds) -> dict:
    unknowns: list[dict] = []
    refs: dict[str, dict] = {}
    for unit in units:
        meta = unit.metadata
        if meta.get("reconstructed") is True:
            refs[unit.id] = {"reconstruction": unit.text}
            unknowns.append({"kind": "reconstruction", "text": unit.text,
                             "detail": "implicit step supplied by the model, not attributed to any author"})
            continue
        ref = _ref_from_span(meta.get("source_span"), bounds)
        if ref is None:
            span = meta.get("source_span") or {}
            kind = "ambiguous_quote" if span.get("status") == "ambiguous" else "unlocated_unit"
            unknowns.append({"kind": kind, "text": unit.text, "quote": span.get("quote")})
            continue
        refs[unit.id] = ref
        if meta.get("grounding_status") == "unverified":
            unknowns.append({"kind": "unverified_unit", "unit": ref})
    relations, dissonance, grounds, assessments = [], [], [], []
    for unit in units:
        meta, here = unit.metadata, refs.get(unit.id)
        for link in meta.get("unresolved_links", []):
            unknowns.append({"kind": "unresolved_link", "reason": link["reason"], "unit": here})
        for rel in meta.get("relations", []):
            ground = refs.get(rel["target"])
            if here is None or ground is None:
                unknowns.append({"kind": "unresolved_link", "reason": "endpoint_not_located",
                                 "relation": rel["relation"], "polarity": rel.get("polarity")})
                continue
            entry = {"dependent": here, "ground": ground, "relation": rel["relation"], "polarity": rel["polarity"]}
            relations.append(entry)
            if rel["polarity"] == "unknown":
                unknowns.append({"kind": "unknown_polarity", "dependent": here, "ground": ground})
            if rel["polarity"] == "undermines":
                basis = "conflict" if rel["relation"] == "conflicts" else "undermining_relation"
                dissonance.append({"between": [here, ground], "basis": basis, "relation": rel["relation"]})
        if here is None:
            continue
        groups = []
        for sign, spans in zip(meta.get("ground_polarities", []), meta.get("ground_spans") or []):
            quoted = []
            for span in spans:
                ref = _ref_from_span(span, bounds)
                if ref is None:
                    unknowns.append({"kind": "ambiguous_quote" if (span or {}).get("status") == "ambiguous"
                                     else "unlocated_unit", "quote": (span or {}).get("quote"), "unit": here})
                else:
                    quoted.append(ref)
            if quoted:
                groups.append({"polarity": sign, "quotes": quoted})
                if sign == "undermines":
                    dissonance.extend({"between": [here, q], "basis": "undermining_ground"} for q in quoted)
        if groups:
            grounds.append({"unit": here, "groups": groups})
        for missing in meta.get("missing_grounds", []):
            unknowns.append({"kind": "missing_ground", "unit": here, "needed": missing["needed"],
                             "source": _ref_from_span(missing.get("source_span"), bounds)})
        if meta.get("assessment"):
            assessments.append({"unit": here, "assessment": meta["assessment"], "advisory": True,
                                "attribution": meta.get("attribution", "unspecified")})
    candidate = request["candidate"]["id"]

    def touches(a, b):
        ids = {a.get("proposition_id"), b.get("proposition_id")}
        return candidate in ids and len(ids - {candidate, None}) > 0

    bearing = [r for r in relations if touches(r["dependent"], r["ground"])]
    bearing += [d for d in dissonance if touches(*d["between"])]
    stop = ("unresolved_dissonance" if dissonance else "completed" if relations or grounds else "no_relations")
    return _result(request, stop, relations=relations, grounds=grounds, dissonance=dissonance, unknowns=unknowns,
                   assessments=assessments, no_change=not bearing, model_calls=1)


# --- deterministic validation (no model) -----------------------------------------

def validate_consult_result(result: Any, request: dict) -> list[str]:
    """Check a result against the exact request text. Never consults a model."""
    if not isinstance(result, dict):
        return ["result must be an object"]
    errors = []
    if result.get("contract") != CONTRACT:
        errors.append(f"contract must be {CONTRACT}")
    if result.get("adopted") is not False:
        errors.append("adopted must be false")
    stop = result.get("stop") or {}
    if stop.get("reason") not in STOP_REASONS:
        errors.append(f"invalid stop reason: {stop.get('reason')!r}")
    if not isinstance(stop.get("model_calls"), int) or stop["model_calls"] > max(request.get("max_model_calls", 1), 0):
        errors.append("model_calls exceeds the request budget")
    items = {p["id"]: p for p in list(request.get("propositions") or []) + [request.get("candidate") or {}]
             if isinstance(p, dict) and "id" in p}
    for original in result.get("originals", []):
        held = items.get(original.get("id"))
        if held is None or original.get("text") != held.get("text") \
                or original.get("text_sha256") != text_sha256(held["text"]):
            errors.append(f"original {original.get('id')!r} differs from the request")

    def check_ref(ref, where):
        if not isinstance(ref, dict):
            errors.append(f"{where}: reference must be an object")
            return
        if "reconstruction" in ref:
            if not isinstance(ref["reconstruction"], str):
                errors.append(f"{where}: reconstruction must be text")
            return
        held = items.get(ref.get("proposition_id"))
        if held is None:
            errors.append(f"{where}: unknown proposition {ref.get('proposition_id')!r}")
            return
        start, end = ref.get("start"), ref.get("end")
        if not (isinstance(start, int) and isinstance(end, int) and 0 <= start < end <= len(held["text"])):
            errors.append(f"{where}: offsets out of range")
        elif held["text"][start:end] != ref.get("quote"):
            errors.append(f"{where}: quote does not match the proposition text at its offsets")
        if ref.get("text_sha256") != text_sha256(held["text"]):
            errors.append(f"{where}: text_sha256 mismatch")

    for i, rel in enumerate(result.get("relations", [])):
        check_ref(rel.get("dependent"), f"relations[{i}].dependent")
        check_ref(rel.get("ground"), f"relations[{i}].ground")
        if rel.get("polarity") not in POLARITIES:
            errors.append(f"relations[{i}]: invalid polarity")
    for i, entry in enumerate(result.get("grounds", [])):
        check_ref(entry.get("unit"), f"grounds[{i}].unit")
        for j, group in enumerate(entry.get("groups", [])):
            if group.get("polarity") not in POLARITIES:
                errors.append(f"grounds[{i}].groups[{j}]: invalid polarity")
            for k, quote in enumerate(group.get("quotes", [])):
                check_ref(quote, f"grounds[{i}].groups[{j}].quotes[{k}]")
    for i, entry in enumerate(result.get("dissonance", [])):
        for j, ref in enumerate(entry.get("between", [])):
            check_ref(ref, f"dissonance[{i}].between[{j}]")
    for i, entry in enumerate(result.get("unknowns", [])):
        if entry.get("kind") not in UNKNOWN_KINDS:
            errors.append(f"unknowns[{i}]: invalid kind {entry.get('kind')!r}")
    for i, entry in enumerate(result.get("assessments", [])):
        if entry.get("advisory") is not True:
            errors.append(f"assessments[{i}] must be advisory")
    if stop.get("reason") in ("completed", "unresolved_dissonance", "no_relations") \
            and not isinstance(result.get("no_change"), bool):
        errors.append("no_change must be a bool when scrutiny ran")
    return errors
