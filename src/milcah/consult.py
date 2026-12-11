"""Narrow consumer contract: scrutinise a proposition group (M2.2, for Abigail).

A consumer (Abigail, or a Keturah-discovered host tool) sends the propositions it
already holds plus one candidate statement and its own model route. Milcah runs
its opt-in grounded, polarity-aware extraction over them and returns rational
*evidence*: exact grounded relations with polarity, dissonance, unknowns, any
advisory assessment, a stop reason and a bearing verdict with its coverage. It
never rewrites, adopts, ranks or decides; the consumer keeps its originals and
decides.

Cognition and validation are separate: :func:`consult` makes at most one model
call through the caller's ``submit``; :func:`validate_consult_result` is
deterministic, never raises, and checks every reference against the exact
request. Validation proves shape and fidelity to the request; it does not prove
truth, authority or rational adequacy. The consumer must still recheck its own
scope and references before storing anything.

Request::

    {"request_id": str, "scope": <JSON value, echoed>,
     "propositions": [{"id": str, "text": str, "source": <JSON value>}, ...],
     "candidate": {"id": str, "text": str, "source": <JSON value>},
     "max_model_calls": 0 | 1}

References in the result are ``{"proposition_id", "quote", "start", "end",
"text_sha256"}`` with offsets into that proposition's own ``text``, or
``{"reconstruction": text}`` for an implicit step Milcah's model supplied.

consult/2 (from consult/1): ``request_digest`` binds a result to one exact
request; ``bearing`` replaces the bare ``no_change`` judgement with
``bears`` / ``no_detected_bearing`` / ``incomplete`` plus ``coverage``; supporting
ground groups and one-step paths through a reconstruction count as bearing;
validation is strict and total.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from milcah.extraction import (
    APPLICABILITY, POLARITIES, SUFFICIENCY, build_extraction_prompt, parse_extraction_response,
)
from milcah.models import Framework, Segment, SourceType

CONTRACT = "milcah.consult/2"
STOP_REASONS = ("completed", "unresolved_dissonance", "no_relations", "provider_unavailable",
                "malformed_output", "budget_exhausted", "invalid_request")
RAN = ("completed", "unresolved_dissonance", "no_relations")
UNKNOWN_KINDS = ("missing_ground", "unknown_polarity", "ambiguous_quote", "unresolved_link",
                 "unverified_unit", "unlocated_unit", "reconstruction")
RELATIONS = ("premise", "warrant", "evidence", "conflicts")
DISSONANCE_BASES = ("conflict", "undermining_relation", "undermining_ground")
BEARINGS = ("bears", "no_detected_bearing", "incomplete")
SEPARATOR = "\n\n"
MAX_TEXT_CHARS = 20_000      # per proposition
MAX_TOTAL_CHARS = 100_000    # whole request text sent to the model
MAX_PROPOSITIONS = 200
MAX_MODEL_CALLS = 1
MAX_DETAIL_CHARS = 200

Submit = Callable[[str], str]


def text_sha256(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def request_digest(request: dict) -> str:
    """Digest of the exact request a result answers (canonical JSON)."""
    blob = json.dumps(request, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return "sha256:" + hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _is_json(value: Any) -> bool:
    try:
        json.dumps(value, allow_nan=False)
        return True
    except (TypeError, ValueError):
        return False


def _items(request: Any) -> list[dict]:
    """Held propositions then candidate, only those that are well-formed objects."""
    if not isinstance(request, dict):
        return []
    held = request.get("propositions")
    held = held if isinstance(held, list) else []
    candidate = request.get("candidate")
    return [p for p in held + [candidate] if isinstance(p, dict)]


def validate_request(request: Any) -> list[str]:
    """Total: returns errors for any input, never raises."""
    if not isinstance(request, dict):
        return ["request must be an object"]
    errors = []
    if not isinstance(request.get("request_id"), str) or not request["request_id"]:
        errors.append("request_id must be a non-empty string")
    if not _is_json(request):
        errors.append("request must be plain JSON")
    items = request.get("propositions")
    if not isinstance(items, list):
        errors.append("propositions must be a list")
        items = []
    elif len(items) > MAX_PROPOSITIONS:
        errors.append(f"at most {MAX_PROPOSITIONS} propositions")
    seen: set[str] = set()
    total = 0
    labelled = [(f"propositions[{i}]", p) for i, p in enumerate(items)] + [("candidate", request.get("candidate"))]
    for label, item in labelled:
        if not isinstance(item, dict):
            errors.append(f"{label} must be an object")
            continue
        pid, text = item.get("id"), item.get("text")
        if not isinstance(pid, str) or not pid:
            errors.append(f"{label}.id must be a non-empty string")
        elif pid in seen:
            errors.append(f"{label}.id {pid!r} is duplicated")
        else:
            seen.add(pid)
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{label}.text must be non-empty")
            continue
        if SEPARATOR in text:
            errors.append(f"{label}.text must not contain a blank line")
        if len(text) > MAX_TEXT_CHARS:
            errors.append(f"{label}.text exceeds {MAX_TEXT_CHARS} characters")
        total += len(text)
    if total > MAX_TOTAL_CHARS:
        errors.append(f"total text exceeds {MAX_TOTAL_CHARS} characters")
    budget = request.get("max_model_calls", MAX_MODEL_CALLS)
    if not isinstance(budget, int) or isinstance(budget, bool) or not 0 <= budget <= MAX_MODEL_CALLS:
        errors.append(f"max_model_calls must be an integer from 0 to {MAX_MODEL_CALLS}")
    return errors


def _compose(request: dict) -> tuple[str, list[tuple[int, int, dict]]]:
    """Held propositions then the candidate, one paragraph each, with their bounds."""
    parts, bounds, at = [], [], 0
    for item in list(request["propositions"]) + [request["candidate"]]:
        bounds.append((at, at + len(item["text"]), item))
        parts.append(item["text"])
        at += len(item["text"]) + len(SEPARATOR)
    return SEPARATOR.join(parts), bounds


def _result(request: Any, stop: str, detail: str | None = None, *, valid: bool = True, **body) -> dict:
    request = request if isinstance(request, dict) else {}
    originals = [{**p, "text_sha256": text_sha256(p["text"])} for p in _items(request)
                 if isinstance(p.get("text"), str)] if valid else []
    candidate = request.get("candidate") if isinstance(request.get("candidate"), dict) else {}
    ran = stop in RAN
    bearing = body.get("bearing", "incomplete")
    return {
        "contract": CONTRACT,
        "request_id": request.get("request_id") if valid else None,
        "request_digest": request_digest(request) if valid else None,
        "scope": request.get("scope") if valid else None,
        "originals": originals, "candidate_id": candidate.get("id") if valid else None,
        "relations": body.get("relations", []), "grounds": body.get("grounds", []),
        "dissonance": body.get("dissonance", []), "unknowns": body.get("unknowns", []),
        "assessments": body.get("assessments", []),
        "bearing": bearing if ran else "incomplete",
        "coverage": body.get("coverage"),
        # Compatibility view: true only for a completed scrutiny that found no bearing with full coverage.
        "no_change": (bearing == "no_detected_bearing") if ran and bearing != "incomplete" else None,
        "stop": {"reason": stop, "detail": detail, "model_calls": body.get("model_calls", 0)},
        "adopted": False, "standing": "evidence for the consumer's own judgement; not truth, not adoption",
    }


def consult(request: Any, submit: Submit | None) -> dict:
    """Scrutinise ``request`` with at most one call to the caller's ``submit``.

    ``submit(prompt) -> raw model text`` is the consumer's own authorised route;
    Milcah selects no provider. Time limits belong to that route. Failures become
    stop reasons, never exceptions; error details never echo provider text."""
    errors = validate_request(request)
    if errors:
        return _result(request, "invalid_request", "; ".join(errors)[:MAX_DETAIL_CHARS], valid=False)
    if request.get("max_model_calls", MAX_MODEL_CALLS) < 1:
        return _result(request, "budget_exhausted", "max_model_calls is 0; no model call made")
    if submit is None:
        return _result(request, "provider_unavailable", "no model route supplied")
    prompt = prepare_consultation(request)
    try:
        raw = submit(prompt)
    except Exception as exc:  # the consumer's route failed; report the kind only
        return _result(request, "provider_unavailable", f"route raised {type(exc).__name__}", model_calls=1)
    return complete_consultation(request, raw)


def _framework(request):
    composed, bounds = _compose(request)
    framework = Framework.make(title="Proposition group", source_type=SourceType.ARGUMENT_TREE,
                               raw_text=composed,
                               segments=[Segment(index=i, text=b[2]["text"]) for i, b in enumerate(bounds)])
    return framework, bounds


def prepare_consultation(request: dict) -> str:
    """Prepare the supplier prompt for a host-owned, explicitly bounded turn."""
    if validate_request(request) or request.get("max_model_calls", MAX_MODEL_CALLS) < 1:
        raise ValueError("A valid consultation with one authorised model call is required.")
    framework, _ = _framework(request)
    return build_extraction_prompt(framework, grounded=True, polarity=True)


def complete_consultation(request: dict, raw: str) -> dict:
    """Adjudicate a supplied response against the exact input, without invoking a provider."""
    if validate_request(request):
        return _result(request, "invalid_request", "invalid prepared request", valid=False)
    if request.get("max_model_calls", MAX_MODEL_CALLS) < 1:
        return _result(request, "budget_exhausted", "max_model_calls is 0; no model call made")
    if not isinstance(raw, str) or len(raw) > 65536:
        return _result(request, "malformed_output", "route returned an invalid or oversized reply", model_calls=1)
    framework, bounds = _framework(request)
    try:
        units = parse_extraction_response(raw, framework, grounded=True, polarity=True)
    except Exception as exc:  # parser must never take the consumer down
        return _result(request, "malformed_output", f"parser raised {type(exc).__name__}", model_calls=1)
    if not units:
        return _result(request, "malformed_output", "no parseable units in the model reply", model_calls=1)
    return _interpret(request, units, bounds)


def bind_disclosures(request: dict, disclosures: dict) -> dict:
    """Use host-verified exact source attribution and reject any conflicting caller claim."""
    if validate_request(request):
        raise ValueError("Invalid consultation request.")
    items = _items(request)
    if set(disclosures) != {item["id"] for item in items}:
        raise ValueError("Each proposition needs a separately verified disclosure.")
    bound = []
    for item in items:
        checked = disclosures[item["id"]]
        if item["text"] != checked["text"] or ("source" in item and item["source"] != checked["source"]):
            raise ValueError("Proposition text or source differs from its verified disclosure.")
        bound.append({**item, "source": checked["source"]})
    return {**request, "propositions": bound[:-1], "candidate": bound[-1]}


def _ref_from_span(span: Any, bounds) -> dict | None:
    if not isinstance(span, dict) or not isinstance(span.get("start"), int) or not isinstance(span.get("end"), int):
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
            relations.append({"dependent": here, "ground": ground, "relation": rel["relation"],
                              "polarity": rel["polarity"]})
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
        # Advisory qualifiers appear only when the model supplied one; absent means unknown,
        # so results without them keep the existing consult/2 shape.
        qualifiers = meta.get("qualifiers") or {}
        qualified = (qualifiers.get("applicability", "unknown") != "unknown"
                     or qualifiers.get("sufficiency", "unknown") != "unknown"
                     or bool(qualifiers.get("scope")))
        if meta.get("assessment") or qualified:
            entry = {"unit": here, "assessment": meta.get("assessment") or "", "advisory": True,
                     "attribution": meta.get("attribution", "unspecified")}
            if qualified:
                entry.update({key: value for key, value in qualifiers.items() if value is not None})
            assessments.append(entry)
    bearing, coverage = _bearing(request["candidate"]["id"], relations, grounds, unknowns, refs.values())
    stop = ("unresolved_dissonance" if dissonance else "completed" if relations or grounds else "no_relations")
    return _result(request, stop, relations=relations, grounds=grounds, dissonance=dissonance, unknowns=unknowns,
                   assessments=assessments, bearing=bearing, coverage=coverage, model_calls=1)


def _node(ref: dict) -> tuple[str, str]:
    if "reconstruction" in ref:
        return ("r", ref["reconstruction"])
    return ("p", ref["proposition_id"])


def _bearing(candidate: str, relations, grounds, unknowns, located) -> tuple[str, dict]:
    """Does anything connect the candidate with a held proposition?

    Edges come from relations and from ground groups of any polarity. A direct
    edge, or a path through one reconstruction, is bearing. With no such path,
    the verdict is only "no_detected_bearing" when the candidate was located and
    nothing about it is unresolved; otherwise "incomplete" (absence of a detected
    relation is not evidence of no relation)."""
    edges = {(_node(r["dependent"]), _node(r["ground"])) for r in relations}
    edges |= {(_node(g["unit"]), _node(q)) for g in grounds for group in g["groups"] for q in group["quotes"]}
    neighbours: dict = {}
    for a, b in edges:
        if a != b:
            neighbours.setdefault(a, set()).add(b)
            neighbours.setdefault(b, set()).add(a)
    me = ("p", candidate)
    direct = {n for n in neighbours.get(me, ()) if n[0] == "p"}
    indirect = {m for n in neighbours.get(me, ()) if n[0] == "r" for m in neighbours.get(n, ()) if m[0] == "p"}
    direct.discard(me)
    indirect -= direct | {me}
    candidate_unknown = sum(
        1 for u in unknowns
        if u["kind"] in ("unknown_polarity", "unresolved_link", "unlocated_unit", "ambiguous_quote", "unverified_unit")
        and any(isinstance(u.get(k), dict) and u[k].get("proposition_id") == candidate
                for k in ("unit", "dependent", "ground"))
        or u["kind"] in ("unlocated_unit", "ambiguous_quote", "unresolved_link")
        and not any(isinstance(u.get(k), dict) for k in ("unit", "dependent", "ground")))
    located_candidate = any(r.get("proposition_id") == candidate for r in located)
    coverage = {"candidate_located": located_candidate, "direct_held": sorted(p for _, p in direct),
                "via_reconstruction_held": sorted(p for _, p in indirect),
                "unresolved_items_touching_or_unplaced": candidate_unknown,
                "scope": "one extraction pass; relations Milcah did not detect may exist"}
    if direct or indirect:
        return "bears", coverage
    if not located_candidate or candidate_unknown:
        return "incomplete", coverage
    return "no_detected_bearing", coverage


# --- deterministic validation (no model, never raises) -----------------------------

def validate_consult_result(result: Any, request: Any) -> list[str]:
    """Check a result against the exact request it claims to answer.

    Total: malformed input yields errors, never an exception. Proves shape and
    fidelity to the request, not truth, authority or rational adequacy."""
    try:
        return _validate(result, request)
    except Exception as exc:  # backstop; every branch below should already be guarded
        return [f"malformed result ({type(exc).__name__})"]


def _validate(result: Any, request: Any) -> list[str]:
    if not isinstance(result, dict):
        return ["result must be an object"]
    errors: list[str] = []
    request_errors = validate_request(request)
    stop = result.get("stop")
    if not isinstance(stop, dict):
        return errors + ["stop must be an object"]
    reason, calls = stop.get("reason"), stop.get("model_calls")
    if reason not in STOP_REASONS:
        errors.append(f"invalid stop reason: {reason!r}")
    if not isinstance(calls, int) or isinstance(calls, bool) or calls < 0:
        errors.append("stop.model_calls must be a non-negative integer")
    detail = stop.get("detail")
    if detail is not None and (not isinstance(detail, str) or len(detail) > MAX_DETAIL_CHARS):
        errors.append("stop.detail must be short text or null")
    if result.get("contract") != CONTRACT:
        errors.append(f"contract must be {CONTRACT}")
    if result.get("adopted") is not False:
        errors.append("adopted must be false")
    if request_errors:
        if reason != "invalid_request":
            errors.append("an invalid request can only yield invalid_request")
        if result.get("originals") or result.get("relations") or result.get("request_digest") is not None:
            errors.append("an invalid request must not yield originals, relations or a digest")
        return errors
    budget = request.get("max_model_calls", MAX_MODEL_CALLS)
    if isinstance(calls, int) and not isinstance(calls, bool) and calls > budget:
        errors.append("model_calls exceeds the request budget")
    if result.get("request_id") != request["request_id"]:
        errors.append("request_id does not match the request")
    if result.get("request_digest") != request_digest(request):
        errors.append("request_digest does not match the request")
    if result.get("scope") != request.get("scope"):
        errors.append("scope does not match the request")
    if result.get("candidate_id") != request["candidate"]["id"]:
        errors.append("candidate_id does not match the request")
    expected = [{**p, "text_sha256": text_sha256(p["text"])} for p in _items(request)]
    if result.get("originals") != expected:
        errors.append("originals must be every request proposition and the candidate, exactly once, unchanged")
    items = {p["id"]: p for p in _items(request)}

    def check_ref(ref, where, *, optional=False):
        if ref is None and optional:
            return
        if not isinstance(ref, dict):
            errors.append(f"{where}: reference must be an object")
            return
        if "reconstruction" in ref:
            if set(ref) != {"reconstruction"} or not isinstance(ref["reconstruction"], str):
                errors.append(f"{where}: malformed reconstruction reference")
            return
        if set(ref) != {"proposition_id", "quote", "start", "end", "text_sha256"}:
            errors.append(f"{where}: reference has unexpected or missing fields")
            return
        pid = ref["proposition_id"]
        held = items.get(pid) if isinstance(pid, str) else None
        if held is None:
            errors.append(f"{where}: unknown proposition")
            return
        start, end = ref["start"], ref["end"]
        if not (type(start) is int and type(end) is int and 0 <= start < end <= len(held["text"])):
            errors.append(f"{where}: offsets out of range")
        elif held["text"][start:end] != ref["quote"]:
            errors.append(f"{where}: quote does not match the proposition text at its offsets")
        if ref["text_sha256"] != text_sha256(held["text"]):
            errors.append(f"{where}: text_sha256 mismatch")

    def as_list(name):
        value = result.get(name)
        if not isinstance(value, list):
            errors.append(f"{name} must be a list")
            return []
        return value

    for i, rel in enumerate(as_list("relations")):
        if not isinstance(rel, dict):
            errors.append(f"relations[{i}] must be an object")
            continue
        check_ref(rel.get("dependent"), f"relations[{i}].dependent")
        check_ref(rel.get("ground"), f"relations[{i}].ground")
        if rel.get("relation") not in RELATIONS:
            errors.append(f"relations[{i}]: invalid relation")
        if rel.get("polarity") not in POLARITIES:
            errors.append(f"relations[{i}]: invalid polarity")
        elif rel.get("relation") == "conflicts" and rel["polarity"] != "undermines":
            errors.append(f"relations[{i}]: a conflict must undermine")
    for i, entry in enumerate(as_list("grounds")):
        if not isinstance(entry, dict) or not isinstance(entry.get("groups"), list):
            errors.append(f"grounds[{i}] must be an object with groups")
            continue
        check_ref(entry.get("unit"), f"grounds[{i}].unit")
        for j, group in enumerate(entry["groups"]):
            if not isinstance(group, dict) or group.get("polarity") not in POLARITIES \
                    or not isinstance(group.get("quotes"), list) or not group["quotes"]:
                errors.append(f"grounds[{i}].groups[{j}]: malformed group")
                continue
            for k, quote in enumerate(group["quotes"]):
                check_ref(quote, f"grounds[{i}].groups[{j}].quotes[{k}]")
    for i, entry in enumerate(as_list("dissonance")):
        if not isinstance(entry, dict) or not isinstance(entry.get("between"), list) or len(entry["between"]) != 2:
            errors.append(f"dissonance[{i}] must relate exactly two references")
            continue
        if entry.get("basis") not in DISSONANCE_BASES:
            errors.append(f"dissonance[{i}]: invalid basis")
        if "relation" in entry and entry["relation"] not in RELATIONS:
            errors.append(f"dissonance[{i}]: invalid relation")
        for j, ref in enumerate(entry["between"]):
            check_ref(ref, f"dissonance[{i}].between[{j}]")
    for i, entry in enumerate(as_list("unknowns")):
        if not isinstance(entry, dict) or entry.get("kind") not in UNKNOWN_KINDS:
            errors.append(f"unknowns[{i}]: invalid unknown")
            continue
        for key in ("unit", "dependent", "ground", "source"):
            if key in entry:
                check_ref(entry[key], f"unknowns[{i}].{key}", optional=True)
        if entry["kind"] == "missing_ground" and not isinstance(entry.get("needed"), str):
            errors.append(f"unknowns[{i}]: missing_ground needs text")
    for i, entry in enumerate(as_list("assessments")):
        if not isinstance(entry, dict):
            errors.append(f"assessments[{i}] must be an object")
            continue
        check_ref(entry.get("unit"), f"assessments[{i}].unit")
        if entry.get("advisory") is not True:
            errors.append(f"assessments[{i}] must be advisory")
        if not isinstance(entry.get("assessment"), str):
            errors.append(f"assessments[{i}]: assessment must be text")
        if entry.get("applicability", "unknown") not in APPLICABILITY:
            errors.append(f"assessments[{i}]: applicability must be one of " + ", ".join(APPLICABILITY))
        qualifier_scope = entry.get("scope")
        if qualifier_scope is not None and (
            not isinstance(qualifier_scope, str) or not qualifier_scope.strip() or len(qualifier_scope) > 200
        ):
            errors.append(f"assessments[{i}]: scope must be text of at most 200 characters")
        if entry.get("sufficiency", "unknown") not in SUFFICIENCY:
            errors.append(f"assessments[{i}]: sufficiency must be one of " + ", ".join(SUFFICIENCY))
    bearing = result.get("bearing")
    if bearing not in BEARINGS:
        errors.append("bearing must be one of " + ", ".join(BEARINGS))
    if reason in RAN:
        expected_no_change = None if bearing == "incomplete" else bearing == "no_detected_bearing"
        if result.get("no_change") != expected_no_change:
            errors.append("no_change must follow bearing")
        if not isinstance(result.get("coverage"), dict):
            errors.append("coverage must be reported when scrutiny ran")
    else:
        if bearing != "incomplete" or result.get("no_change") is not None:
            errors.append("a stopped scrutiny must report bearing incomplete and no_change null")
        if result.get("relations") or result.get("dissonance"):
            errors.append("a stopped scrutiny must not report relations")
    if reason == "unresolved_dissonance" and not result.get("dissonance"):
        errors.append("unresolved_dissonance needs dissonance")
    return errors
