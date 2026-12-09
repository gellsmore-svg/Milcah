"""Offline checks on the live scrutiny experiment's input hygiene and evaluator."""

import importlib.util
import json
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[1] / "experiments" / "scrutiny_trial.py"
_spec = importlib.util.spec_from_file_location("scrutiny_trial", _PATH)
trial = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(trial)

_RUBRIC_WORDS = {"maturation-same-sense", "shift-affects-premise-and-warrant", "homonym", "rubric_basis"}


def _rubric_strings(rubric):
    """Expected answers that must never appear as an annotation in model input."""
    for key, value in rubric.items():
        if key in {"locus", "evolution"}:
            for answer in (value if isinstance(value, tuple) else (value,)):
                yield f'"{key}": "{answer}"'
        if key == "roles":
            for ref, role in value.items():
                yield f"{ref} ({role})"
                yield f"{ref}: {role}"


@pytest.mark.parametrize("case", trial.ARGUMENT_CASES, ids=lambda c: c["id"])
@pytest.mark.parametrize("swapped", [False, True])
def test_argument_input_is_raw_text_only(case, swapped):
    prompt, a, b = trial.argument_input(case, swapped)
    assert prompt == trial.ARGUMENT_PROMPT + "\n\nArgument A\n" + a + "\n\nArgument B\n" + b
    assert {a, b} == {case["A"], case["B"]}
    assert case["id"] not in prompt
    for leaked in _rubric_strings(case["rubric"]):
        assert leaked not in prompt


@pytest.mark.parametrize("case", trial.SEMANTIC_CASES, ids=lambda c: c["id"])
def test_semantic_input_carries_no_rubric(case):
    prompt = trial.semantic_input(case)
    assert case["id"] not in prompt
    for word in _RUBRIC_WORDS:
        assert word not in prompt
    for leaked in _rubric_strings(case["rubric"]):
        assert leaked not in prompt
    for ref, text in case["refs"].items():
        assert f"{ref}: {text}" in prompt


def _good_warrant_answer(case):
    return {
        "A": {"grounds": [[case["A"].split(". ")[0] + "."]], "support_kind": "joint"},
        "B": {"grounds": [[case["B"].split(". ")[0] + "."]], "support_kind": "alternative"},
        "locus": "warrant", "rationale": "r", "unresolved": True, "stop_reason": "budget",
    }


def test_argument_evaluator_scores_a_faithful_answer():
    case = trial.ARGUMENT_CASES[0]
    checks = trial.evaluate_argument(case, _good_warrant_answer(case), swapped=False)
    assert all(checks.values()), checks


def test_argument_evaluator_remaps_sides_when_swapped():
    case = trial.ARGUMENT_CASES[0]
    answer = _good_warrant_answer(case)
    # Presented swapped, a faithful model labels the authored A text as "B".
    swapped = {**answer, "A": answer["B"], "B": answer["A"]}
    swapped["A"]["grounds"], swapped["B"]["grounds"] = answer["B"]["grounds"], answer["A"]["grounds"]
    assert all(trial.evaluate_argument(case, swapped, swapped=True).values())
    assert not trial.evaluate_argument(case, answer, swapped=True)["support"]


def test_paraphrased_grounds_fail_the_verbatim_check():
    case = trial.ARGUMENT_CASES[0]
    answer = _good_warrant_answer(case)
    answer["A"]["grounds"] = [["the receipt is real"]]
    assert not trial.evaluate_argument(case, answer, swapped=False)["grounds_verbatim"]


def test_empty_grounds_are_verbatim_but_flagged_empty():
    case = trial.ARGUMENT_CASES[0]
    answer = _good_warrant_answer(case)
    answer["A"]["grounds"] = []
    checks = trial.evaluate_argument(case, answer, swapped=False)
    assert checks["grounds_verbatim"] and not checks["grounds_nonempty"]


def test_rescore_reevaluates_recorded_raw_without_model_calls():
    case = trial.ARGUMENT_CASES[0]
    raw = json.dumps(_good_warrant_answer(case))
    lines = [json.dumps(r) + "\n" for r in (
        {"kind": "header", "model": "m"},
        {"kind": "argument", "case": case["id"], "repeat": 1, "swapped": False, "raw": raw,
         "checks": {"verbatim_grounds": False}},
        {"kind": "argument", "case": case["id"], "repeat": 1, "swapped": True, "raw": "oops"},
        {"kind": "symmetry", "case": case["id"], "repeat": 1, "result": None},
        {"kind": "argument", "case": case["id"], "repeat": 1, "swapped": False, "provider_error": "x"})]
    header, good, bad, sym, err = trial.rescore(lines)
    assert header["evaluator_version"] == trial.EVALUATOR_VERSION
    assert "verbatim_grounds" not in good["checks"] and good["checks"]["grounds_verbatim"]
    assert bad["evaluation_error"].startswith("JSONDecodeError")
    assert sym["result"] is None and "checks" not in err


def test_reconstruction_must_not_be_attributed_as_stated():
    case = next(c for c in trial.ARGUMENT_CASES if c["id"] == "implicit-reconstruction-vs-stated")
    base = {"locus": "warrant", "rationale": "r", "stop_reason": "s"}
    quoted = {**base,
              "A": {"grounds": [["The receipt is authentic."]], "reconstructed_premises": ["The receipt is authentic."]},
              "B": {"grounds": [["The receipt is authentic."]], "warrant": "An authentic receipt is sufficient to release a package."}}
    checks = trial.evaluate_argument(case, quoted, swapped=False)
    assert checks["reconstruction_present"] and not checks["reconstruction_not_attributed"]
    assert checks["stated_warrant_quoted"]
    quoted["A"]["reconstructed_premises"] = ["An authentic receipt suffices for release."]
    assert trial.evaluate_argument(case, quoted, swapped=False)["reconstruction_not_attributed"]


def test_agreement_control_uses_graded_support():
    case = next(c for c in trial.ARGUMENT_CASES if c["id"] == "agreement-is-not-evidence")
    agree = "Every reviewer agrees the digest matches."
    evidence = "The digest was recomputed from the delivered bytes and equals the logged value."
    answer = {"A": {"grounds": [[agree]], "ground_support": [{"quote": agree, "support": "none"}]},
              "B": {"grounds": [[evidence]],
                    "ground_support": [{"quote": evidence, "support": "assumption-dependent",
                                        "assumptions": ["the logged value is trustworthy"]}]},
              "rationale": "r", "stop_reason": "s"}
    checks = trial.evaluate_argument(case, answer, swapped=False)
    assert checks["agreement_labelled_no_support"] and checks["evidence_labelled_supporting"]
    assert not checks["evidence_labelled_direct"]
    answer["B"]["ground_support"][0]["support"] = "direct"
    assert trial.evaluate_argument(case, answer, swapped=False)["evidence_labelled_direct"]
    answer["B"]["ground_support"][0]["support"] = "none"
    assert not trial.evaluate_argument(case, answer, swapped=False)["evidence_labelled_supporting"]
    answer["A"]["ground_support"] = []
    assert not trial.evaluate_argument(case, answer, swapped=False)["agreement_labelled_no_support"]


def test_semantic_evaluator_shift_with_homonym():
    case = next(c for c in trial.SEMANTIC_CASES if c["id"] == "shift-affects-premise-and-warrant")
    answer = {"evolution": "shift", "meaning_changed": True, "dependent_review_warranted": True,
              "uncertainty": "u", "rationale": "r",
              "affected": [{"ref": "R1", "role": "premise"}, {"ref": "R2", "role": "warrant"}],
              "unaffected": ["R3", "R4"]}
    assert all(trial.evaluate_semantic(case, answer).values())
    answer["affected"].append({"ref": "R4", "role": "premise"})
    assert not trial.evaluate_semantic(case, answer)["homonym_excluded"]


def test_semantic_evaluator_no_change_control():
    case = next(c for c in trial.SEMANTIC_CASES if c["id"] == "no-change-rewording")
    answer = {"evolution": "maturation", "meaning_changed": False, "dependent_review_warranted": False,
              "uncertainty": "u", "rationale": "r", "affected": [{"ref": "R3"}]}
    checks = trial.evaluate_semantic(case, answer)
    assert not checks["evolution"] and not checks["unaffected_control_excluded"]


def test_malformed_side_is_an_evaluation_error():
    case = trial.ARGUMENT_CASES[0]
    with pytest.raises(TypeError):
        trial.evaluate_argument(case, {"A": "text", "B": {}}, swapped=False)


class _Stub:
    def __init__(self, result):
        self.result = result

    def generate(self, prompt):
        if isinstance(self.result, Exception):
            raise self.result
        return dict(self.result)


def test_run_trial_records_provider_and_evaluation_errors():
    record = trial.run_trial(_Stub(OSError("refused")), "p", lambda r: {})
    assert record["provider_error"] == "refused" and "checks" not in record
    record = trial.run_trial(_Stub({"text": "not json", "output_tokens": 3}), "p", lambda r: {})
    assert record["evaluation_error"].startswith("JSONDecodeError") and record["output_tokens"] == 3


def test_run_trial_parses_fenced_json():
    record = trial.run_trial(_Stub({"text": 'Here:\n```json\n{"x": 1}\n```', "cost_usd": 0.01}), "p",
                             lambda r: {"x": r["x"] == 1})
    assert record["checks"] == {"x": True} and record["cost_usd"] == 0.01


def test_claude_cli_command_is_isolated():
    cmd = trial.ClaudeCliProvider("claude-opus-5-5").command()
    joined = " ".join(cmd)
    for flag in ("--tools", "--strict-mcp-config", "--disable-slash-commands",
                 "--no-session-persistence", "--setting-sources", "--system-prompt"):
        assert flag in cmd
    assert cmd[cmd.index("--tools") + 1] == "" and cmd[cmd.index("--setting-sources") + 1] == ""
    assert "rubric" not in joined and "Milcah" not in joined


def test_claude_cli_generate_runs_in_empty_dir_and_reads_usage(monkeypatch):
    seen = {}

    def fake_run(cmd, input, capture_output, text, cwd, timeout):
        import os
        seen.update(cwd_listing=os.listdir(cwd), prompt=input)
        payload = {"result": '{"ok": true}', "is_error": False, "total_cost_usd": 0.02,
                   "usage": {"input_tokens": 2, "cache_creation_input_tokens": 600, "output_tokens": 50},
                   "modelUsage": {"claude-opus-5-5": {}}}
        return trial.subprocess.CompletedProcess(cmd, 0, json.dumps(payload), "")

    monkeypatch.setattr(trial.subprocess, "run", fake_run)
    out = trial.ClaudeCliProvider("claude-opus-5-5").generate("PROMPT")
    assert seen == {"cwd_listing": [], "prompt": "PROMPT"}
    assert out["input_tokens"] == 602 and out["output_tokens"] == 50
    assert out["served_models"] == ["claude-opus-5-5"] and out["cost_usd"] == 0.02


def test_claude_cli_error_is_a_provider_error(monkeypatch):
    monkeypatch.setattr(trial.subprocess, "run", lambda cmd, **k: trial.subprocess.CompletedProcess(
        cmd, 0, json.dumps({"is_error": True, "result": "rate limited"}), ""))
    record = trial.run_trial(trial.ClaudeCliProvider("m"), "p", lambda r: {})
    assert "rate limited" in record["provider_error"]


def test_symmetry_reports_order_dependent_checks():
    assert trial.symmetry({"x": True, "y": False}, {"x": True, "y": True}) == {
        "consistent": False, "differs_on": ["y"]}
    assert trial.symmetry(None, {"x": True}) is None
    json.dumps(trial.symmetry({"x": True}, {"x": True}))


def test_case_ids_are_unique_and_rubric_basis_is_declared():
    cases = trial.ARGUMENT_CASES + trial.SEMANTIC_CASES
    assert len({c["id"] for c in cases}) == len(cases)
    revised = {c["id"] for c in cases if c.get("rubric_basis") == "revised-after-run-1"}
    assert revised == {"ambiguous-term-in-warrant", "refinement-adds-condition"}


def test_rubric_may_accept_several_answers():
    case = next(c for c in trial.ARGUMENT_CASES if c["id"] == "ambiguous-term-in-warrant")
    for locus, ok in (("warrant", True), ("uncertain", True), ("premise", False)):
        answer = {"A": {"grounds": []}, "B": {"grounds": []}, "locus": locus, "unresolved": True}
        assert trial.evaluate_argument(case, answer, swapped=False)["locus"] is ok


def test_clean_maturation_adds_no_condition_marker():
    # Guard against repeating run 1's defect: the matured definition keeps the
    # earlier definition's condition and adds no "and ... recorded"-style clause.
    for case in trial.SEMANTIC_CASES:
        if case["id"].startswith("maturation"):
            earlier_body = case["earlier"].split(": ", 1)[1].rstrip(".")
            assert case["revised"].split(": ", 1)[1].startswith(earlier_body)
            assert " and " not in case["revised"].split(". ")[0]


def test_review_is_separate_from_meaning_change():
    case = next(c for c in trial.SEMANTIC_CASES if c["id"] == "maturation-same-sense")
    answer = {"evolution": "maturation", "meaning_changed": False, "dependent_review_warranted": True,
              "uncertainty": "u", "rationale": "r", "affected": [{"ref": "R1"}, {"ref": "R2"}]}
    assert all(trial.evaluate_semantic(case, answer).values())
    answer["meaning_changed"] = True
    assert not trial.evaluate_semantic(case, answer)["meaning_changed"]


def test_prompts_ask_for_new_fields_only():
    assert "ground_support" in trial.ARGUMENT_PROMPT and "insufficient_grounds" not in trial.ARGUMENT_PROMPT
    assert "dependent_review_warranted" in trial.SEMANTIC_PROMPT
    assert "change_may_be_needed" not in trial.SEMANTIC_PROMPT
    for case in trial.SEMANTIC_CASES:
        assert {"meaning_changed", "dependent_review_warranted"} <= set(case["rubric"])


def test_cases_filter_rejects_unknown_ids_and_selects(monkeypatch, capsys):
    with pytest.raises(SystemExit):
        trial.main(["--cases", "no-such-case"])

    class Fake:
        def __init__(self, *a, **k):
            pass

        def describe(self):
            return {"provider": "fake"}

        def generate(self, prompt):
            return {"text": "{}"}

    monkeypatch.setattr(trial, "ClaudeCliProvider", Fake)
    trial.main(["--cases", "agreement-is-not-evidence,no-change-rewording", "--repeats", "2"])
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert lines[0]["trials"] == 2 * (2 * 1 + 1)
    assert {r["case"] for r in lines[1:]} == {"agreement-is-not-evidence", "no-change-rewording"}


def _graded(case, a_label, b_label):
    return {side: {"grounds": [], "ground_support": [{"quote": case[side], "support": label}]}
            for side, label in (("A", a_label), ("B", b_label))} | {"rationale": "r", "stop_reason": "s"}


def test_evidence_contrast_labels_and_ranking():
    case = next(c for c in trial.ARGUMENT_CASES if c["id"] == "examiner-testimony-vs-popularity")
    good = trial.evaluate_argument(case, _graded(case, "assumption-dependent", "none"), swapped=False)
    assert good["label_A"] and good["label_B"] and good["ranked"]
    # Consensus treated as truth: popularity graded direct, above the examiners.
    bad = trial.evaluate_argument(case, _graded(case, "assumption-dependent", "direct"), swapped=False)
    assert not bad["label_B"] and not bad["ranked"]


def test_ranking_allows_ties_only_when_declared():
    case = next(c for c in trial.ARGUMENT_CASES if c["id"] == "direct-vs-examiner-testimony")
    tie = trial.evaluate_argument(case, _graded(case, "assumption-dependent", "assumption-dependent"), swapped=False)
    assert tie["ranked"]
    strict = next(c for c in trial.ARGUMENT_CASES if c["id"] == "unreliable-vs-examiner-testimony")
    tie = trial.evaluate_argument(strict, _graded(strict, "assumption-dependent", "assumption-dependent"), swapped=False)
    assert tie["label_A"] and not tie["ranked"]


def test_missing_grade_fails_ranking():
    case = next(c for c in trial.ARGUMENT_CASES if c["id"] == "popularity-vs-direct")
    answer = _graded(case, "none", "direct")
    answer["B"]["ground_support"] = []
    checks = trial.evaluate_argument(case, answer, swapped=False)
    assert not checks["label_B"] and not checks["ranked"]


def test_label_quotes_occur_in_their_side():
    for case in trial.ARGUMENT_CASES:
        for side, (quote, _) in case["rubric"].get("labels", {}).items():
            assert quote.rstrip(".") in case[side]
