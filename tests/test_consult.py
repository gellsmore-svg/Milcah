"""Deterministic tests for the milcah.consult consumer contract (no model)."""

import copy
import json

from milcah.consult import CONTRACT, consult, text_sha256, validate_consult_result, validate_request

REQUEST = {
    "request_id": "r1",
    "scope": {"mind": "synthetic-mind", "grant": "read"},
    "propositions": [
        {"id": "p1", "text": "The depot check found the seal intact.", "source": {"ref": "note:1", "revision": "a"}},
        {"id": "p2", "text": "The parcel can be released because the seal is intact.",
         "source": {"ref": "note:2", "revision": "b"}},
    ],
    "candidate": {"id": "c1", "text": "The courier photographed a broken seal at the door.",
                  "source": {"ref": "msg:9", "revision": "c"}},
}


def _reply(*units):
    return json.dumps(list(units))


def _unit(key, kind, quote, links=(), groups=(), missing=(), assessment=None, attribution="author",
          reconstructed=False, text=None):
    return {"key": key, "type": kind, "text": text or (quote if isinstance(quote, str) else "x"),
            "source_role": "inference", "warrant_status": "explicit", "ground_groups": list(groups),
            "reconstructed": reconstructed, "source_quote": quote, "missing_grounds": list(missing),
            "assessment": assessment, "attribution": attribution,
            "depends_on": [{"key": k, "relation": r, "polarity": p} for k, r, p in links]}


CONFLICT_REPLY = _reply(
    _unit("u1", "observation", "The depot check found the seal intact."),
    _unit("u2", "conclusion", "The parcel can be released because the seal is intact.",
          links=[("u1", "evidence", "supports"), ("u3", "evidence", "undermines")],
          groups=[{"polarity": "supports", "quotes": ["The depot check found the seal intact."]},
                  {"polarity": "undermines", "quotes": ["The courier photographed a broken seal at the door."]}],
          missing=[{"needed": "when the seal broke", "source_quote": None}],
          assessment="Contested by the courier's photograph."),
    _unit("u3", "observation", "The courier photographed a broken seal at the door."),
)


def test_conflicting_candidate_returns_grounded_contrary_evidence_without_adoption():
    prompts = []
    result = consult(copy.deepcopy(REQUEST), lambda prompt: prompts.append(prompt) or CONFLICT_REPLY)
    assert validate_consult_result(result, REQUEST) == []
    assert len(prompts) == 1 and "c1" not in prompts[0] and "synthetic-mind" not in prompts[0]
    assert result["contract"] == CONTRACT and result["adopted"] is False
    assert result["stop"] == {"reason": "unresolved_dissonance", "detail": None, "model_calls": 1}
    assert result["no_change"] is False
    assert [o["text"] for o in result["originals"]] == [p["text"] for p in REQUEST["propositions"]] + [
        REQUEST["candidate"]["text"]]
    contrary = [r for r in result["relations"] if r["polarity"] == "undermines"]
    assert contrary == [{"dependent": {"proposition_id": "p2", "quote": REQUEST["propositions"][1]["text"],
                                       "start": 0, "end": 54, "text_sha256": text_sha256(REQUEST["propositions"][1]["text"])},
                         "ground": {"proposition_id": "c1", "quote": REQUEST["candidate"]["text"], "start": 0,
                                    "end": 51, "text_sha256": text_sha256(REQUEST["candidate"]["text"])},
                         "relation": "evidence", "polarity": "undermines"}]
    assert {d["basis"] for d in result["dissonance"]} == {"undermining_relation", "undermining_ground"}
    assert [u["kind"] for u in result["unknowns"]] == ["missing_ground"]
    assert result["assessments"] == [{"unit": contrary[0]["dependent"], "assessment": "Contested by the courier's "
                                      "photograph.", "advisory": True, "attribution": "author"}]


def test_unrelated_candidate_is_no_change():
    reply = _reply(_unit("u1", "observation", "The depot check found the seal intact."),
                   _unit("u2", "conclusion", "The parcel can be released because the seal is intact.",
                         links=[("u1", "evidence", "supports")]),
                   _unit("u3", "observation", "The courier photographed a broken seal at the door."))
    result = consult(REQUEST, lambda prompt: reply)
    assert validate_consult_result(result, REQUEST) == []
    assert result["no_change"] is True and result["stop"]["reason"] == "completed" and result["dissonance"] == []


def test_failures_are_stop_reasons_not_exceptions():
    def down(prompt):
        raise OSError("route unavailable")

    assert consult(REQUEST, down)["stop"]["reason"] == "provider_unavailable"
    assert consult(REQUEST, None)["stop"] == {"reason": "provider_unavailable", "detail": "no model route supplied",
                                              "model_calls": 0}
    assert consult(REQUEST, lambda p: "I cannot help")["stop"]["reason"] == "malformed_output"
    zero = consult({**REQUEST, "max_model_calls": 0}, lambda p: 1 / 0)
    assert zero["stop"]["reason"] == "budget_exhausted" and zero["no_change"] is None
    bad = consult({**REQUEST, "candidate": {"id": "p1", "text": "a\n\nb"}}, lambda p: CONFLICT_REPLY)
    assert bad["stop"]["reason"] == "invalid_request" and bad["adopted"] is False
    for result in (zero, bad):
        assert result["relations"] == [] and result["no_change"] is None


def test_ambiguous_and_reconstructed_material_is_reported_as_unknown():
    request = copy.deepcopy(REQUEST)
    request["propositions"][0]["text"] = "The seal is intact. The seal is intact."
    reply = _reply(_unit("u1", "observation", "The seal is intact."),
                   _unit("u2", "enthymeme", None, reconstructed=True, text="An intact seal shows no tampering"),
                   _unit("u3", "conclusion", "The parcel can be released because the seal is intact.",
                         links=[("u1", "evidence", "supports"), ("u2", "warrant", "unknown"), ("u9", "premise", "supports")]))
    result = consult(request, lambda prompt: reply)
    assert validate_consult_result(result, request) == []
    kinds = sorted(u["kind"] for u in result["unknowns"])
    assert kinds == ["ambiguous_quote", "reconstruction", "unknown_polarity", "unresolved_link", "unresolved_link"]
    assert result["relations"] == [{"dependent": result["relations"][0]["dependent"],
                                    "ground": {"reconstruction": "An intact seal shows no tampering"},
                                    "relation": "warrant", "polarity": "unknown"}]


def test_validator_rejects_tampered_results():
    result = consult(REQUEST, lambda prompt: CONFLICT_REPLY)
    for mutate, message in [
        (lambda r: r.update(adopted=True), "adopted must be false"),
        (lambda r: r["originals"][0].update(text="rewritten"), "differs from the request"),
        (lambda r: r["relations"][0]["ground"].update(start=1), "quote does not match"),
        (lambda r: r["relations"][0].update(polarity="maybe"), "invalid polarity"),
        (lambda r: r["stop"].update(model_calls=2), "budget"),
        (lambda r: r["assessments"][0].update(advisory=False), "advisory"),
    ]:
        tampered = copy.deepcopy(result)
        mutate(tampered)
        assert any(message in error for error in validate_consult_result(tampered, REQUEST)), message


def test_request_validation():
    assert validate_request({"request_id": "", "propositions": "x", "candidate": None, "max_model_calls": -1}) == [
        "request_id must be a non-empty string", "propositions must be a list", "candidate must be an object",
        "max_model_calls must be a non-negative integer"]
    assert validate_request(REQUEST) == []


def test_keturah_manifest_declares_the_runnable_consult_capability():
    from keturah.manifest import validate_manifest

    from milcah.manifest import build_manifest

    manifest = build_manifest()
    assert validate_manifest(manifest) == []
    cap = next(c for c in manifest.capabilities if c.name == "scrutinise_proposition_group")
    assert set(cap.input_schema["required"]) == {"request_id", "propositions", "candidate"}
    assert cap.output_schema["properties"]["adopted"] == {"const": False}
    assert "adopt-or-overwrite" in cap.semantics["cannot"]


def test_cli_consult_without_a_route_stops_cleanly(tmp_path, capsys):
    from milcah.cli import main

    path = tmp_path / "request.json"
    path.write_text(json.dumps(REQUEST))
    assert main(["consult", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["stop"]["reason"] == "provider_unavailable" and result["validation_errors"] == []


def test_claude_cli_route_is_isolated_and_records_calls(monkeypatch):
    import subprocess

    from milcah.routes import ClaudeCliRoute

    seen = {}

    def fake_run(cmd, input, capture_output, text, cwd, timeout):
        seen.update(cmd=cmd, input=input, cwd=cwd)
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(
            {"result": CONFLICT_REPLY, "usage": {"input_tokens": 5, "output_tokens": 7},
             "total_cost_usd": 0.01, "modelUsage": {"claude-opus-5-5": {}}}), stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    route = ClaudeCliRoute("claude-opus-5-5")
    result = consult(REQUEST, route)
    assert result["stop"]["reason"] == "unresolved_dissonance"
    for flag in ("--tools", "--strict-mcp-config", "--setting-sources", "--no-session-persistence"):
        assert flag in seen["cmd"]
    assert "milcah-consult-" in seen["cwd"] and seen["input"] == route.calls[0]["prompt"]
    assert route.calls[0]["served_models"] == ["claude-opus-5-5"] and route.calls[0]["cost_usd"] == 0.01


def test_conflict_link_is_reported_as_dissonance_with_conflict_basis():
    reply = _reply(_unit("u1", "observation", "The depot check found the seal intact."),
                   _unit("u2", "conclusion", "The parcel can be released because the seal is intact."),
                   _unit("u3", "observation", "The courier photographed a broken seal at the door.",
                         links=[("u1", "conflicts", "undermines")]))
    result = consult(REQUEST, lambda prompt: reply)
    assert validate_consult_result(result, REQUEST) == []
    assert result["dissonance"] == [{"between": [result["relations"][0]["dependent"], result["relations"][0]["ground"]],
                                     "basis": "conflict", "relation": "conflicts"}]
    assert result["stop"]["reason"] == "unresolved_dissonance" and result["no_change"] is False
