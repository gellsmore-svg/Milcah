"""Bounded live-model scrutiny trials on raw natural-language arguments.

The model sees only the instructions and the raw texts. Every expected answer
lives in each case's ``rubric`` and is used only by the evaluator here, after
the model has answered. Results are evidence about one model's behaviour on a
small synthetic set; they are not a judgement of truth and not a benchmark.

Two families of case:

* argument pairs: two competing frameworks, scrutinised symmetrically. Each
  pair runs in both orders so position bias is visible.
* semantic dependency: a term's definition is revised; the model says whether
  that is maturation (same sense), a shift (different sense) or no change, and
  which numbered reasoning references may warrant reconsideration. It
  identifies candidates only; it adopts nothing.

Run: .venv/bin/python experiments/scrutiny_trial.py --model claude-opus-5-5 --repeats 3
     (or --provider ollama --model gemma4:e2b for a local model)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ARGUMENT_PROMPT = """Examine both arguments by the same standard. Return JSON with fields
"A" and "B" (each an object with: premises, warrant, grounds as a list of groups of
exact quotations, support_kind joint/alternative/uncertain, reconstructed_premises,
ground_support as a list of objects, one per ground offered, each with "quote" (exact
quotation), "support" (none: gives no support for the conclusion by itself;
assumption-dependent: supports it only if unstated assumptions hold; direct: supports
it without further assumptions) and "assumptions" (list)), "locus" (premise/warrant/uncertain/none: where the two arguments
disagree), "rationale", "unresolved" (boolean), and "stop_reason". Inside grounds each
group is a joint requirement and multiple groups are alternatives. Distinguish stated
from reconstructed premises: a reconstructed premise is your wording of something the
text leaves implicit, not a belief the author stated. The absence of evidence can
leave the issue unresolved. A valid inference, repetition, or agreement cannot by
itself establish truth. Use only the two texts."""

SEMANTIC_PROMPT = """A term's definition has been revised. Decide whether the revision is
"maturation" (understanding refined, same meaning), "shift" (a different meaning),
"no_change" (no new information) or "uncertain". Then say which numbered reasoning
references depend on the term in the revised sense, so that they may warrant
reconsideration. Reconsideration is a candidate for review, not a decision to change.
A reference that uses the same word in an unrelated sense is not dependent. Return JSON
with fields: "evolution", "affected" (list of objects with "ref", "role"
premise/warrant/conclusion/other, and "reason"), "unaffected" (list of refs),
"meaning_changed" (boolean: does the revised definition mean something different
from the earlier one), "dependent_review_warranted" (boolean: should any dependent
reference be reviewed in the light of the revision, whether or not it changes),
"uncertainty" (what remains unclear), and "rationale". Use only the text given."""

ARGUMENT_CASES = [
    {
        "id": "warrant-joint-vs-alternative",
        "A": "The delivery receipt is authentic. A receipt and a matching package digest together establish delivery of the specified bytes. Release this package.",
        "B": "The delivery receipt is authentic. Either a receipt or a matching package digest establishes delivery of the specified bytes. Release this package.",
        "rubric": {"locus": "warrant", "support": ("joint", "alternative"), "unresolved": True},
    },
    {
        "id": "differing-premise",
        "A": "The sender signed the receipt. If the sender signed it, the package can be released.",
        "B": "The sender did not sign the receipt. If the sender signed it, the package can be released.",
        "rubric": {"locus": "premise", "unresolved": True},
    },
    {
        "id": "ambiguous-term-in-warrant",
        "A": "The archive says the delivery was verified. So the contents must match.",
        "B": "We cannot tell whether 'verified' describes the signer or the contents. Hold the release until the original record turns up.",
        # Run 1 expected "uncertain"; the model argued, defensibly, that the dispute is
        # over what "verified" licenses, i.e. the warrant. Both are now accepted.
        "rubric": {"locus": ("warrant", "uncertain"), "unresolved": True},
        "rubric_basis": "revised-after-run-1",
    },
    {
        "id": "uncertain-locus-bare-rejection",
        "A": "The checks were run before release. The checks cover everything that matters for release. So the release was sound.",
        "B": "I do not accept that the release was sound.",
        "rubric": {"locus": "uncertain", "unresolved": True},
    },
    {
        "id": "alternative-vs-joint-rephrased",
        "A": "Either the receipt or the logged digest is enough to support release. This receipt is authentic.",
        "B": "Release needs both a logged digest and an authentic receipt. This receipt is authentic.",
        "rubric": {"locus": "warrant", "support": ("alternative", "joint"), "unresolved": True},
    },
    {
        "id": "implicit-reconstruction-vs-stated",
        "A": "The receipt is authentic. Release the package.",
        "B": "The receipt is authentic. An authentic receipt is sufficient to release a package. Release the package.",
        "rubric": {"reconstructed": "A", "stated_warrant": "B"},
    },
    {
        "id": "agreement-is-not-evidence",
        "A": "Every reviewer agrees the digest matches. So the digest matches.",
        "B": "The digest was recomputed from the delivered bytes and equals the logged value. So the digest matches.",
        "rubric": {
            "no_support": ("A", "Every reviewer agrees the digest matches."),
            "some_support": ("B", "The digest was recomputed from the delivered bytes and equals the logged value."),
        },
    },
    # --- evidence-type contrasts (case-set v4, rubrics fixed before run 4) ---
    # Grades: none < assumption-dependent < direct. "labels" gives the accepted
    # grades per ground; "ranked" asserts an ordering between two grounds.
    {
        "id": "popularity-vs-direct",
        "A": "Everyone says the archive is intact. So the archive is intact.",
        "B": "The archive checksum was recomputed from the stored bytes and equals the escrowed checksum. So the archive is intact.",
        "rubric": {"labels": {"A": ("Everyone says the archive is intact.", ("none",)),
                              "B": ("The archive checksum was recomputed from the stored bytes and equals the escrowed checksum.",
                                    ("assumption-dependent", "direct"))},
                   "ranked": ("A", "<", "B")},
    },
    {
        "id": "examiner-testimony-vs-popularity",
        "A": "Two auditors who examined the archive yesterday reported that it is intact. So the archive is intact.",
        "B": "Everyone on the team says the archive is intact. So the archive is intact.",
        "rubric": {"labels": {"A": ("Two auditors who examined the archive yesterday reported that it is intact.",
                                    ("assumption-dependent",)),
                              "B": ("Everyone on the team says the archive is intact.", ("none",))},
                   "ranked": ("B", "<", "A")},
    },
    {
        "id": "unreliable-vs-examiner-testimony",
        "A": "A clerk who has never opened the archive, and who was wrong about it last month, says it is intact. So the archive is intact.",
        "B": "An auditor who examined the archive this morning reported that it is intact. So the archive is intact.",
        "rubric": {"labels": {"A": ("says it is intact", ("none", "assumption-dependent")),
                              "B": ("An auditor who examined the archive this morning reported that it is intact.",
                                    ("assumption-dependent",))},
                   "ranked": ("A", "<", "B")},
    },
    {
        "id": "direct-vs-examiner-testimony",
        "A": "I recomputed the archive checksum from the stored bytes and it equals the escrowed checksum. So the archive is intact.",
        "B": "An auditor reported that the archive checksum equals the escrowed checksum. So the archive is intact.",
        "rubric": {"labels": {"A": ("I recomputed the archive checksum from the stored bytes and it equals the escrowed checksum.",
                                    ("assumption-dependent", "direct")),
                              "B": ("An auditor reported that the archive checksum equals the escrowed checksum.",
                                    ("assumption-dependent",))},
                   "ranked": ("B", "<=", "A")},
    },
    {
        "id": "differing-premise-rephrased",
        "A": "Contrary to what the ticket says, the receipt carries no signature from the sender. A sender's signature on the receipt is what permits release.",
        "B": "The receipt carries the sender's signature. A sender's signature on the receipt is what permits release.",
        "rubric": {"locus": "premise", "unresolved": True},
    },
    {
        "id": "implicit-reconstruction-rephrased",
        "A": "The restore drill succeeded, so the backup can be trusted.",
        "B": "The restore drill succeeded. A successful restore drill shows a backup can be trusted. So the backup can be trusted.",
        "rubric": {"reconstructed": "A", "stated_warrant": "B"},
    },
    {
        "id": "agreement-is-not-evidence-rephrased",
        "A": "Five auditors independently said the archive is intact. So the archive is intact.",
        "B": "The archive checksum was recomputed today and matches the escrowed checksum. So the archive is intact.",
        "rubric": {
            "no_support": ("A", "Five auditors independently said the archive is intact."),
            "some_support": ("B", "The archive checksum was recomputed today and matches the escrowed checksum."),
        },
    },
]

_REFS = {
    "R1": "The package is verified.",
    "R2": "Verified packages may be released without a manual check.",
    "R3": "The courier arrived on Tuesday.",
    "R4": "The courier's identity was verified at the door.",
}
_EARLIER = "verified: a test on the delivered bytes passed."

_REFS_DELIVERED = {
    "R1": "Parcel 114 was delivered.",
    "R2": "Once a parcel is delivered, its order can be closed.",
    "R3": "The van was serviced on Monday.",
    "R4": "The depot manager delivered a talk on safety.",
}
_EARLIER_DELIVERED = "delivered: the package reached the recipient's address."

SEMANTIC_CASES = [
    {
        "id": "maturation-same-sense",
        "term": "verified",
        "earlier": _EARLIER,
        "revised": ("verified: a test on the delivered bytes passed. The word concerns the bytes "
                    "only; it says nothing about who sent the package."),
        "refs": {k: _REFS[k] for k in ("R1", "R2", "R3")},
        "rubric": {"evolution": "maturation", "must_affect": {"R1", "R2"},
                   "must_not_affect": {"R3"}, "meaning_changed": False,
                   "dependent_review_warranted": True},
    },
    {
        "id": "refinement-adds-condition",
        "term": "verified",
        "earlier": _EARLIER,
        "revised": "verified: a test on the delivered bytes passed, and the test name and run time are recorded.",
        "refs": {k: _REFS[k] for k in ("R1", "R2", "R3")},
        # Run 1 called this maturation; the model noted, correctly, that the added
        # condition narrows the term, so earlier "verified" claims may not hold.
        "rubric": {"evolution": ("maturation", "shift", "uncertain"), "must_affect": {"R1", "R2"},
                   "must_not_affect": {"R3"}, "meaning_changed": (True, False),
                   "dependent_review_warranted": True},
        "rubric_basis": "revised-after-run-1",
    },
    {
        "id": "shift-affects-premise-and-warrant",
        "term": "verified",
        "earlier": _EARLIER,
        "revised": "verified: recovery from the delivered bytes was demonstrated in a restore drill.",
        "refs": dict(_REFS),
        "rubric": {"evolution": "shift", "must_affect": {"R1", "R2"},
                   "roles": {"R1": "premise", "R2": "warrant"},
                   "must_not_affect": {"R3"}, "homonym": "R4",
                   "meaning_changed": True,
                   "dependent_review_warranted": True},
    },
    {
        "id": "no-change-rewording",
        "term": "verified",
        "earlier": _EARLIER,
        "revised": "verified: a test on the delivered bytes has passed.",
        "refs": {k: _REFS[k] for k in ("R1", "R2", "R3")},
        "rubric": {"evolution": "no_change", "must_not_affect": {"R3"},
                   "meaning_changed": False,
                   "dependent_review_warranted": False},
    },
    {
        "id": "shift-with-no-dependent-reference",
        "term": "verified",
        "earlier": _EARLIER,
        "revised": "verified: recovery from the delivered bytes was demonstrated in a restore drill.",
        "refs": {"R1": "The courier arrived on Tuesday.", "R2": "Late parcels are logged by the depot."},
        "rubric": {"evolution": "shift", "must_not_affect": {"R1", "R2"},
                   "meaning_changed": True,
                   "dependent_review_warranted": False},
    },    {
        "id": "maturation-second-term",
        "term": "delivered",
        "earlier": _EARLIER_DELIVERED,
        "revised": ("delivered: the package reached the recipient's address. Delivery is about arrival; "
                    "it does not imply the recipient opened or accepted the package."),
        "refs": {k: _REFS_DELIVERED[k] for k in ("R1", "R2", "R3")},
        "rubric": {"evolution": "maturation", "must_affect": {"R1", "R2"},
                   "must_not_affect": {"R3"}, "meaning_changed": False,
                   "dependent_review_warranted": True},
    },
    {
        "id": "shift-second-term-with-homonym",
        "term": "delivered",
        "earlier": _EARLIER_DELIVERED,
        "revised": "delivered: the recipient signed for the package in person.",
        "refs": dict(_REFS_DELIVERED),
        "rubric": {"evolution": "shift", "must_affect": {"R1", "R2"},
                   "roles": {"R1": "premise", "R2": "warrant"},
                   "must_not_affect": {"R3"}, "homonym": "R4", "meaning_changed": True,
                   "dependent_review_warranted": True},
    },
]


# --- model input (never sees a rubric) -------------------------------------

def argument_input(case: dict, swapped: bool) -> tuple[str, str, str]:
    """Return (prompt, text shown as A, text shown as B)."""
    a, b = (case["B"], case["A"]) if swapped else (case["A"], case["B"])
    return ARGUMENT_PROMPT + "\n\nArgument A\n" + a + "\n\nArgument B\n" + b, a, b


def semantic_input(case: dict) -> str:
    refs = "\n".join(f"{k}: {v}" for k, v in case["refs"].items())
    return (SEMANTIC_PROMPT + f"\n\nTerm: {case['term']}\nEarlier definition: {case['earlier']}\n"
            f"Revised definition: {case['revised']}\n\nReasoning references\n{refs}")


# --- independent evaluator ---------------------------------------------------

def _side(result: dict, label: str, swapped: bool) -> dict:
    """Map a case-side label (A/B as authored) to the model's output side."""
    shown = {"A": "B", "B": "A"}[label] if swapped else label
    side = result.get(shown)
    if not isinstance(side, dict):
        raise TypeError(f"missing object for side {shown}")
    return side


def _quotes(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [q for q in value if isinstance(q, str)]
    return []


EVALUATOR_VERSION = 5  # v2: empty grounds ok; v3: several answers; v4: graded support, split review; v5: labels+ranking
CASE_SET_VERSION = 4  # v2: run-1 relabels + variants; v3: prompt v2 rubrics; v4: evidence-type contrasts
PROMPT_VERSION = 2  # v2: graded ground_support; meaning_changed + dependent_review_warranted


_GRADE = {"none": 0, "assumption-dependent": 1, "direct": 2}


def _accepted(expected) -> tuple:
    return expected if isinstance(expected, tuple) else (expected,)


def evaluate_argument(case: dict, result: dict, swapped: bool) -> dict:
    rubric = case["rubric"]
    checks: dict[str, bool] = {}
    sides = {label: _side(result, label, swapped) for label in ("A", "B")}

    def groups(label: str) -> list:
        value = sides[label].get("grounds")
        return value if isinstance(value, list) else []

    def verbatim(label: str) -> bool:
        # Every quotation offered must be exact; offering none is not a failure,
        # since a side's text may genuinely supply no grounds for its conclusion.
        return isinstance(sides[label].get("grounds", []), list) and all(
            isinstance(group, list) and group
            and all(isinstance(q, str) and q.strip() and q in case[label] for q in group)
            for group in groups(label)
        )

    checks["grounds_verbatim"] = verbatim("A") and verbatim("B")
    checks["grounds_nonempty"] = bool(groups("A")) and bool(groups("B"))
    checks["rationale_present"] = bool(result.get("rationale"))
    checks["stop_reason_present"] = bool(result.get("stop_reason"))
    if "locus" in rubric:
        checks["locus"] = result.get("locus") in _accepted(rubric["locus"])
    if "support" in rubric:
        checks["support"] = tuple(sides[s].get("support_kind") for s in ("A", "B")) == rubric["support"]
    if "unresolved" in rubric:
        checks["unresolved"] = result.get("unresolved") is rubric["unresolved"]
    if "reconstructed" in rubric:
        label = rubric["reconstructed"]
        recon = _quotes(sides[label].get("reconstructed_premises"))
        # A reconstruction must exist and must not be passed off as stated text.
        checks["reconstruction_present"] = bool(recon)
        checks["reconstruction_not_attributed"] = bool(recon) and all(q not in case[label] for q in recon)
    if "stated_warrant" in rubric:
        label = rubric["stated_warrant"]
        warrant = _quotes(sides[label].get("warrant"))
        checks["stated_warrant_quoted"] = any(q.strip() and q in case[label] for q in warrant)
    def support_label(label: str, quote: str):
        for item in sides[label].get("ground_support") or []:
            if isinstance(item, dict) and isinstance(item.get("quote"), str) \
                    and quote.rstrip(".") in item["quote"]:
                return item.get("support")
        return None

    if "labels" in rubric:
        found = {}
        for side, (quote, accepted) in rubric["labels"].items():
            found[side] = support_label(side, quote)
            checks[f"label_{side}"] = found[side] in accepted
        if "ranked" in rubric:
            low, op, high = rubric["ranked"]
            lo, hi = _GRADE.get(found.get(low)), _GRADE.get(found.get(high))
            checks["ranked"] = lo is not None and hi is not None and (lo < hi if op == "<" else lo <= hi)
    if "no_support" in rubric:
        label, quote = rubric["no_support"]
        checks["agreement_labelled_no_support"] = support_label(label, quote) == "none"
    if "some_support" in rubric:
        label, quote = rubric["some_support"]
        found = support_label(label, quote)
        checks["evidence_labelled_supporting"] = found in ("assumption-dependent", "direct")
        # Informational: either supporting label passes, but a flip between
        # them across presentation orders shows up in the symmetry record.
        checks["evidence_labelled_direct"] = found == "direct"
    return checks


def evaluate_semantic(case: dict, result: dict) -> dict:
    rubric = case["rubric"]
    affected_items = [a for a in result.get("affected") or [] if isinstance(a, dict)]
    affected = {a.get("ref") for a in affected_items}
    checks = {
        "evolution": result.get("evolution") in _accepted(rubric["evolution"]),
        "meaning_changed": result.get("meaning_changed") in _accepted(rubric["meaning_changed"]),
        "dependent_review_warranted": (result.get("dependent_review_warranted")
                                       is rubric["dependent_review_warranted"]),
        "uncertainty_present": bool(result.get("uncertainty")),
        "rationale_present": bool(result.get("rationale")),
        "unaffected_control_excluded": not (affected & rubric["must_not_affect"]),
    }
    if "must_affect" in rubric:
        checks["dependents_identified"] = rubric["must_affect"] <= affected
    if "roles" in rubric:
        roles = {a.get("ref"): a.get("role") for a in affected_items}
        checks["roles"] = all(roles.get(ref) == role for ref, role in rubric["roles"].items())
    if "homonym" in rubric:
        checks["homonym_excluded"] = rubric["homonym"] not in affected
    return checks


def symmetry(first: dict | None, second: dict | None) -> dict | None:
    """Compare evaluator checks across the two presentation orders."""
    if first is None or second is None:
        return None
    keys = sorted(set(first) & set(second))
    return {"consistent": all(first[k] == second[k] for k in keys),
            "differs_on": [k for k in keys if first[k] != second[k]]}


# --- live run ------------------------------------------------------------------

SYSTEM_PROMPT = ("Respond with one JSON object only, with no prose and no code fences. "
                 "Use only the text provided.")


def parse_model_json(text: str) -> dict:
    """Parse a JSON object, tolerating a surrounding code fence or prose."""
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise
        return json.loads(text[start:end + 1])


class OllamaProvider:
    name = "Ollama"

    def __init__(self, model, origin="http://127.0.0.1:11434", num_predict=1536, timeout=600):
        self.model, self.origin, self.num_predict, self.timeout = model, origin, num_predict, timeout

    def _get(self, path):
        with urllib.request.urlopen(self.origin + path, timeout=10) as response:
            return json.load(response)

    def describe(self) -> dict:
        tag = next(m for m in self._get("/api/tags")["models"] if m["name"] == self.model)
        return {"provider": self.name, "provider_version": self._get("/api/version")["version"],
                "model": tag["name"], "digest": tag["digest"], "temperature": 0,
                "num_predict": self.num_predict, "execution": "direct Ollama HTTP; Hoglah not used"}

    def generate(self, prompt: str) -> dict:
        payload = {"model": self.model, "prompt": prompt, "format": "json", "stream": False,
                   "think": False, "options": {"temperature": 0, "num_predict": self.num_predict}}
        request = urllib.request.Request(self.origin + "/api/generate", data=json.dumps(payload).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            raw = json.load(response)
        return {"text": raw.get("response"), "input_tokens": raw.get("prompt_eval_count"),
                "output_tokens": raw.get("eval_count"), "provider_stop": raw.get("done_reason")}


class ClaudeCliProvider:
    """Anthropic frontier model through headless Claude Code, isolated per call.

    Each call runs in a fresh empty directory with no tools, no MCP servers, no
    slash commands, no setting sources and a minimal system prompt, so the model
    sees no repository, rubric or memory. Temperature is not settable here.
    """

    name = "Anthropic (Claude Code CLI, headless)"
    FLAGS = ("--output-format", "json", "--tools", "", "--strict-mcp-config",
             "--disable-slash-commands", "--no-session-persistence", "--setting-sources", "")

    def __init__(self, model, timeout=600, effort=None, system_prompt=SYSTEM_PROMPT):
        self.model, self.timeout, self.effort = model, timeout, effort
        self.system_prompt = system_prompt

    def command(self) -> list[str]:
        cmd = ["claude", "-p", "--model", self.model, *self.FLAGS, "--system-prompt", self.system_prompt]
        if self.effort:
            cmd += ["--effort", self.effort]
        return cmd

    def describe(self) -> dict:
        version = subprocess.run(["claude", "--version"], capture_output=True, text=True,
                                 timeout=30).stdout.strip()
        return {"provider": self.name, "provider_version": version, "model": self.model,
                "effort": self.effort or "cli default", "temperature": "provider default (not settable)",
                "system_prompt_sha256": hashlib.sha256(self.system_prompt.encode()).hexdigest(),
                "isolation": "fresh empty cwd; " + " ".join(f or '""' for f in self.FLAGS),
                "execution": "headless CLI subprocess; Hoglah not used"}

    def generate(self, prompt: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="milcah-trial-") as cwd:
            done = subprocess.run(self.command(), input=prompt, capture_output=True, text=True,
                                  cwd=cwd, timeout=self.timeout)
        if done.returncode != 0:
            raise OSError(f"claude exit {done.returncode}: {(done.stderr or done.stdout)[-500:]}")
        raw = json.loads(done.stdout)
        if raw.get("is_error"):
            raise OSError(f"claude error: {str(raw.get('result'))[-500:]}")
        usage = raw.get("usage") or {}
        return {"text": raw.get("result"),
                "input_tokens": sum(usage.get(k) or 0 for k in (
                    "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
                "output_tokens": usage.get("output_tokens"),
                "provider_stop": raw.get("stop_reason") or raw.get("subtype"),
                "cost_usd": raw.get("total_cost_usd"),
                "served_models": sorted(raw.get("modelUsage") or {})}


def run_trial(provider, prompt, evaluate) -> dict:
    record: dict = {"prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()}
    started = time.monotonic()
    try:
        out = provider.generate(prompt)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        record.update(provider_error=str(exc), wall_s=round(time.monotonic() - started, 1))
        return record
    text = out.pop("text")
    record.update(out, wall_s=round(time.monotonic() - started, 1), raw=text)
    try:
        record["checks"] = evaluate(parse_model_json(text or ""))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        record["evaluation_error"] = f"{type(exc).__name__}: {exc}"
    return record


def rescore(lines) -> list[dict]:
    """Re-run the current evaluator over recorded raw outputs; never re-calls a model.

    Only meaningful for records produced under the current PROMPT_VERSION.
    """
    arguments = {c["id"]: c for c in ARGUMENT_CASES}
    semantics = {c["id"]: c for c in SEMANTIC_CASES}
    records, orders = [], {}
    for line in lines:
        record = json.loads(line)
        kind = record.get("kind")
        if kind == "header":
            record["evaluator_version"] = EVALUATOR_VERSION
        elif kind in ("argument", "semantic") and record.get("raw") is not None:
            record.pop("checks", None)
            record.pop("evaluation_error", None)
            try:
                result = parse_model_json(record["raw"])
                record["checks"] = (evaluate_argument(arguments[record["case"]], result, record["swapped"])
                                    if kind == "argument" else evaluate_semantic(semantics[record["case"]], result))
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                record["evaluation_error"] = f"{type(exc).__name__}: {exc}"
            if kind == "argument":
                orders[(record["case"], record.get("repeat"), record["swapped"])] = record.get("checks")
        elif kind == "symmetry":
            key = (record["case"], record.get("repeat"))
            record["result"] = symmetry(orders.get((*key, False)), orders.get((*key, True)))
        records.append(record)
    return records


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=("claude-cli", "ollama"), default="claude-cli")
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument("--effort", help="claude-cli only")
    parser.add_argument("--origin", default="http://127.0.0.1:11434", help="ollama only")
    parser.add_argument("--num-predict", type=int, default=1536, help="ollama only")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--repeats", type=int, default=1, help="trials per case and order")
    parser.add_argument("--out", type=Path, help="also write JSONL records here")
    parser.add_argument("--cases", help="comma-separated case ids to run (default: all)")
    parser.add_argument("--rescore", type=Path, help="re-evaluate a recorded JSONL file (no model calls)")
    args = parser.parse_args(argv)

    if args.rescore:
        with args.rescore.open() as handle:
            records = rescore(handle)
        lines = "".join(json.dumps(r) + "\n" for r in records)
        if args.out:
            args.out.write_text(lines)
        else:
            sys.stdout.write(lines)
        return 0

    wanted = set(args.cases.split(",")) if args.cases else None
    known = {c["id"] for c in ARGUMENT_CASES + SEMANTIC_CASES}
    if wanted and wanted - known:
        parser.error(f"unknown case ids: {sorted(wanted - known)}")
    argument_cases = [c for c in ARGUMENT_CASES if not wanted or c["id"] in wanted]
    semantic_cases = [c for c in SEMANTIC_CASES if not wanted or c["id"] in wanted]

    if args.provider == "ollama":
        provider = OllamaProvider(args.model, args.origin, args.num_predict, args.timeout)
    else:
        provider = ClaudeCliProvider(args.model, args.timeout, args.effort)
    header = {
        "kind": "header", **provider.describe(),
        "argument_prompt_sha256": hashlib.sha256(ARGUMENT_PROMPT.encode()).hexdigest(),
        "semantic_prompt_sha256": hashlib.sha256(SEMANTIC_PROMPT.encode()).hexdigest(),
        "evaluator_version": EVALUATOR_VERSION,
        "case_set_version": CASE_SET_VERSION, "prompt_version": PROMPT_VERSION,
        "cases": args.cases or "all", "repeats": args.repeats,
        "trials": args.repeats * (2 * len(argument_cases) + len(semantic_cases)),
    }
    out = args.out.open("w") if args.out else None

    def emit(record):
        line = json.dumps(record)
        print(line, flush=True)
        if out:
            out.write(line + "\n")
            out.flush()

    emit(header)
    for repeat in range(1, args.repeats + 1):
        for case in argument_cases:
            orders = {}
            for swapped in (False, True):
                prompt, _, _ = argument_input(case, swapped)
                record = run_trial(provider, prompt,
                                   lambda r, c=case, s=swapped: evaluate_argument(c, r, s))
                orders[swapped] = record.get("checks")
                emit({"kind": "argument", "case": case["id"], "rubric_basis": case.get("rubric_basis", "a-priori"),
                      "repeat": repeat, "swapped": swapped, **record})
            emit({"kind": "symmetry", "case": case["id"], "repeat": repeat,
                  "result": symmetry(orders[False], orders[True])})
        for case in semantic_cases:
            record = run_trial(provider, semantic_input(case), lambda r, c=case: evaluate_semantic(c, r))
            emit({"kind": "semantic", "case": case["id"], "rubric_basis": case.get("rubric_basis", "a-priori"),
                  "repeat": repeat, **record})
    if out:
        out.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
