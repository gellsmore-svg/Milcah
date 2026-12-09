"""Milcah's Keturah manifest — its LLM-consumable interfaces.

Built from milcah.contract so the published interface and the enforced specialist
contract share one source. Exposed via build_manifest()/to_mcp().
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version as _pkg_version

from keturah import Manifest, capability, manifest

from milcah.consult import BEARINGS, CONTRACT as CONSULT_CONTRACT, MAX_MODEL_CALLS, RELATIONS as CONSULT_RELATIONS
from milcah.consult import STOP_REASONS as CONSULT_STOPS, UNKNOWN_KINDS
from milcah.contract import REQUEST_FIELDS, SPECIALIST_MODES, TERMINAL_REASONS
from milcah.extraction import POLARITIES


def _version() -> str:
    try:
        return _pkg_version("milcah")
    except PackageNotFoundError:
        return "0.0.0+source"


def _coherence_input_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "the claim/framework to pressure-test"},
            "mode": {
                "type": "string",
                "enum": sorted(SPECIALIST_MODES),
                "default": "coherence",
            },
            "context": {"type": "string", "description": "the framework text to analyse"},
            "max_iterations": {
                "type": "integer",
                "minimum": 0,
                "default": 3,
                "description": "upper bound on specialist recursion depth",
            },
            "trace_id": {"type": "string", "description": "caller trace identifier"},
            "session_id": {"type": "string", "description": "caller session identifier"},
        },
        "required": list(REQUEST_FIELDS),
    }


def _coherence_output_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "claims": {"type": "array", "items": {"type": "string"}},
            "objections": {"type": "array", "items": {"type": "string"}},
            "evidence": {"type": "array", "items": {"type": "string"}},
            "citations": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "terminal_reason": {"type": "string", "enum": sorted(TERMINAL_REASONS)},
            "trace_metadata": {"type": "object"},
        },
        "required": [
            "claims",
            "objections",
            "evidence",
            "citations",
            "confidence",
            "terminal_reason",
            "trace_metadata",
        ],
    }


def _proposition_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "text": {"type": "string", "description": "exact proposition text; no blank lines"},
            "source": {"type": "object", "description": "caller provenance, echoed unchanged"},
        },
        "required": ["id", "text"],
    }


def _consult_input_schema() -> dict:
    return {
        "type": "object",
        "properties": {
            "request_id": {"type": "string"},
            "scope": {"description": "host-held scope, echoed; Milcah grants no authority"},
            "propositions": {"type": "array", "items": _proposition_schema()},
            "candidate": _proposition_schema(),
            "max_model_calls": {"type": "integer", "minimum": 0, "maximum": MAX_MODEL_CALLS, "default": 1},
        },
        "required": ["request_id", "propositions", "candidate"],
    }


def _consult_output_schema() -> dict:
    ref = {"type": "object", "description": "{proposition_id, quote, start, end, text_sha256} or {reconstruction}"}
    return {
        "type": "object",
        "properties": {
            "contract": {"const": CONSULT_CONTRACT},
            "originals": {"type": "array", "description": "request propositions, unchanged, with text_sha256"},
            "relations": {"type": "array", "items": {"type": "object", "properties": {
                "dependent": ref, "ground": ref, "relation": {"enum": list(CONSULT_RELATIONS)},
                "polarity": {"enum": list(POLARITIES)}}}},
            "grounds": {"type": "array"},
            "dissonance": {"type": "array"},
            "unknowns": {"type": "array", "items": {"type": "object", "properties": {
                "kind": {"enum": list(UNKNOWN_KINDS)}}}},
            "assessments": {"type": "array", "description": "advisory only"},
            "request_digest": {"type": ["string", "null"], "description": "sha256 of the exact request"},
            "bearing": {"enum": list(BEARINGS),
                        "description": "bears / no_detected_bearing (within stated coverage) / incomplete"},
            "coverage": {"type": ["object", "null"]},
            "no_change": {"type": ["boolean", "null"], "description": "compatibility view of bearing"},
            "stop": {"type": "object", "properties": {"reason": {"enum": list(CONSULT_STOPS)}}},
            "adopted": {"const": False},
        },
        "required": ["contract", "request_digest", "originals", "relations", "dissonance", "unknowns", "bearing",
                     "coverage", "no_change", "stop", "adopted"],
    }


def _capability(name: str, description: str, **kwargs):
    """Build a capability; Stage-0 kwargs require keturah≥0.4 (fail-soft if older)."""
    try:
        return capability(name, description, **kwargs)
    except TypeError:
        # Pre-0.4 keturah: drop Stage-0 fields.
        for key in ("negotiable", "semantics", "evidence", "cost", "failure_modes"):
            kwargs.pop(key, None)
        return capability(name, description, **kwargs)


def build_manifest() -> Manifest:
    # `critique` is the Deborah ASSUMES / CALL name for the same specialist surface
    # as `coherence_check` (Tirzah planner + MCP). Both share schemas and tags.
    coherence_desc = (
        "Pressure-test a claim/framework for internal coherence, or run counter-framework "
        "research. Returns claims, objections, evidence, citations, a confidence in [0,1], "
        "and a terminal_reason."
    )
    stage0 = dict(
        negotiable=True,
        semantics={
            "purpose": coherence_desc,
            "can": ["detect-contradiction", "detect-unsupported-inference"],
            "cannot": ["establish-ground-truth", "retrieve-sources"],
        },
        evidence={"provides": ["objections", "counter-frameworks"], "confidence": "heuristic"},
        cost={"model_calls": "1..3", "budget_class": "medium"},
        failure_modes=["underspecified-claim", "domain-out-of-scope", "blocked"],
    )
    return manifest(
        "milcah",
        version=_version(),
        description="Specialist recursive-coherence and counter-framework research engine.",
        capabilities=[
            _capability(
                "coherence_check",
                coherence_desc,
                input_schema=_coherence_input_schema(),
                output_schema=_coherence_output_schema(),
                tags=["specialist", "coherence", "planner"],
                **stage0,
            ),
            _capability(
                "critique",
                coherence_desc
                + " Alias used by Deborah PLAN ASSUMES/CALL (milcah.critique).",
                input_schema=_coherence_input_schema(),
                output_schema=_coherence_output_schema(),
                tags=["specialist", "coherence", "critique", "evaluate", "planner"],
                **stage0,
            ),
            _capability(
                "validate_against_intent",
                "Score whether a provisional reading / critique aligns with declared "
                "intent and outcomes (intent_alignment criterion). May re-run critique "
                "when no prior evaluate artifact exists.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "intent": {"type": "string"},
                        "outcomes": {"type": "array", "items": {"type": "string"}},
                        "query": {"type": "string"},
                        "context": {"type": "string"},
                    },
                },
                output_schema={
                    "type": "object",
                    "properties": {
                        "criteria": {"type": "array", "items": {"type": "string"}},
                        "scores": {"type": "object"},
                        "objections": {"type": "array", "items": {"type": "string"}},
                        "intent": {"type": "string"},
                    },
                },
                tags=["specialist", "evaluate", "intent", "planner"],
                **stage0,
            ),
            _capability(
                "scrutinise_proposition_group",
                "Scrutinise held propositions plus one candidate statement: exact grounded typed "
                "relations with supports/undermines/unknown polarity, explicit dissonance, missing "
                "grounds and other unknowns, a stop reason and a bearing verdict with its coverage. Evidence only: "
                "originals are echoed unchanged and nothing is adopted. Contract "
                + CONSULT_CONTRACT + "; library milcah.consult.consult(request, submit) with the "
                "caller's own model route, or CLI `milcah consult REQUEST --claude-model MODEL`.",
                input_schema=_consult_input_schema(),
                output_schema=_consult_output_schema(),
                tags=["specialist", "scrutiny", "dissonance", "grounded", "consumer:abigail"],
                negotiable=False,
                semantics={
                    "purpose": "locate rational support and contrary evidence between propositions",
                    "can": ["detect-contrary-evidence", "detect-missing-ground", "report-exact-offsets"],
                    "cannot": ["establish-ground-truth", "adopt-or-overwrite", "grant-authority",
                               "retrieve-sources", "select-a-model-provider"],
                },
                evidence={"provides": ["typed-relations", "dissonance", "unknowns"],
                          "confidence": "none"},
                cost={"model_calls": "0..1 via the caller's route", "budget_class": "low"},
                failure_modes=list(CONSULT_STOPS[3:]),
            ),
            _capability(
                "assess_confidence",
                "Aggregate confidence bands from prior observe/infer/evaluate step "
                "artifacts; flag residual when inference is below a floor.",
                input_schema={
                    "type": "object",
                    "properties": {
                        "confidence_floor": {
                            "type": "string",
                            "enum": ["high", "medium", "low"],
                        }
                    },
                },
                output_schema={
                    "type": "object",
                    "properties": {
                        "criteria": {"type": "array"},
                        "scores": {"type": "object"},
                        "confidence": {"type": "object"},
                    },
                },
                tags=["specialist", "evaluate", "confidence"],
                negotiable=False,
                evidence={"provides": ["confidence bands"], "confidence": "heuristic"},
                cost={"model_calls": "0", "budget_class": "free"},
                failure_modes=["missing_prior_artifacts"],
            ),
        ],
    )
