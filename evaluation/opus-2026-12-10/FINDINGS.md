# Independent evaluation of Milcah PR #23 (transition-level scrutiny)

10 December 2026. Opus 5.5, as an independent reviewer. Reviewed PR #23
head `572b657`, with Codex's branch untouched. The existing tests pass
(13 in `test_substantiation.py` and `test_consult.py`).

## Fresh frontier evaluation

- **Precommitted.** Five waypoint cases and their expectations were
  committed in `ae7dfed`, together with the exact prompts Milcah builds,
  before any reply.
- **Model under test.** Claude Opus 5.5, as a fresh subagent given only
  Milcah's prompts.
- **Pipeline.** The raw replies (`run/reply-M*.txt`) were replayed through
  the real `consult` (parse and validation), then `inspect_transitions`.
  Results are in `run/results.json`.
- **Caveat (OTR §9.3).** The author, the model and this reviewer share a
  model family. This is not independent corroboration.

| Case | Expectation | Outcome |
| --- | --- | --- |
| M1, support with dissonance | Both visible; neither suppresses the other | **Met.** Supporting and undermining relations, 3 dissonance items (bases `conflict`, `undermining_relation` and `undermining_ground`), and both assessments ("Supported by the log." / "Contested …") |
| M2, gap without contradiction | Located gap; no direct contradiction | **Met on gaps, with a qualification.** Gaps: production latency, and the target value. There is no `conflict`-basis dissonance. However the defeater "different request mix" is reported in `dissonance` (`undermining_*`), and the stop reason is `unresolved_dissonance` |
| M3, inapplicable ground | Applicability is visibly in question | **Met in free text only.** Assessments read "Supported, but only for 20 degrees Celsius." and "Insufficient: calibration conditions do not cover the deployment temperature." A gap is recorded. Nothing structured marks applicability |
| M4, insufficient ground | Insufficiency distinct from contradiction | **Met.** Gaps for timing data and for more than one customer. The assessment says "unverified rather than false". There is no dissonance, and the stop reason is `completed` |
| M5, coverage across two transitions | t2's gap visible; unexamined is distinguishable from clean | **Gap met** ("remaining eleven controls"). Whether unexamined can be told from clean is **not testable from this reply**, because the model addressed both transitions. See W1 |

## The waypoint concept: what the interface supports

| Distinction | Status |
| --- | --- |
| Presence of grounds | Supported (`grounds`) |
| Contradictory grounds | Supported. `dissonance` with basis `conflict` is distinguishable from `undermining_*` |
| Missing grounds | Supported (`gaps`, which carry `needed`) |
| Applicability of grounds | Left to the consumer by design. In the frontier run it appears only as free-text `assessments` |
| Sufficiency of grounds | The same: free-text `assessments` such as "Insufficient: …" |
| Incomplete assessment coverage | **Weakness W1** (below) |
| Support and dissonance coexisting | Confirmed in M1 (frontier) and in a deterministic probe |
| Substantiation gaps without contradiction | Confirmed in M4 (frontier). M2 shows that defeaters are labelled as dissonance |

## Findings

**W1. Per-transition coverage is not represented.**
- A probe (`tests/test_opus_transition_probes.py`) builds a structurally
  valid reply that never addresses `t2`. The scrutiny still reports
  `status: examined`, and `t2` has empty relations, grounds, dissonance,
  gaps and assessments. That is identical to "examined, nothing found".
- `coverage.direct_held` describes the candidate's bearing, not whether a
  transition was examined.
- **Recommendation:** a per-transition `examined: bool`, or the list of
  transitions the reply actually addressed. Then a consumer cannot mistake
  silence for clearance.

**W2. Defeaters and contradictions share one channel.**
- In M2, M3 and M5, undermining relations about the *transfer* or
  *applicability* of a ground become `dissonance`, and the stop reason
  becomes `unresolved_dissonance`, although no `conflict` exists.
- A consumer that reads only the stop reason or the list's length would
  treat an applicability defeater as a contradiction.
- **Recommendation:** report the `conflict` basis separately from the
  `undermining_*` bases, or add a distinct stop reason, without removing
  either.

**W3. Applicability and sufficiency exist only as free text.**
- The frontier model expressed both clearly in `assessments`, but no field
  separates "the ground applies, but is not enough" from "the ground does
  not apply here".
- This follows the documented design ("left to the consumer"). If Abigail
  is to act on the distinction, a small enumerated qualifier on assessments
  (`applicable` / `inapplicable` / `insufficient` / `unknown`) would make it
  machine-readable without Milcah judging truth.
- This is an owner and Codex decision, not a defect.

## Not done

- The evaluation is one reply per case from one model; there are no
  repeats.
- No Abigail-side consumer of this interface exists yet (see Abigail
  acceptance test 06, pending).
