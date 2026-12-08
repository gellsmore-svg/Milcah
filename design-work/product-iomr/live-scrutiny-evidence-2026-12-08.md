# Live rational-scrutiny experiment — evidence, 8 December 2026

Directive: `BUILD-NEXT.md` at `44066c3` (current tranche plus the evening
semantic-maturation addendum). Issue #21, PR #22. This records one actual model's
behaviour on a small synthetic set. It is evidence for inspection, not a truth
judgement, not a benchmark, and not a basis for adoption.

## What ran

| Item | Value |
|---|---|
| Model | `claude-opus-5-5` (served model reported per call: `claude-opus-5-5` only) |
| Provider | Anthropic, first-party, via headless Claude Code CLI `2.1.340` |
| Why this route | Owner direction (in session, then `BUILD-NEXT.md` at `75e5511`, frontier-first): Opus 5.5 is the model under test. No API key on the host and none acquired; the CLI uses the existing Claude Code login, behind the provider-neutral `describe()`/`generate()` seam in the runner. |
| Isolation | Each call in a fresh empty directory; `--tools ""`, `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`, `--setting-sources ""`, minimal `--system-prompt`. A probe confirmed the model saw no repository, rubric, CLAUDE.md or memory — only a generic environment block and the account-identity line the CLI always attaches. |
| Sampling | Temperature not settable via the CLI (provider default); effort = CLI default. Hence 3 repeats. |
| Prompts (sha256) | argument `f3ada594…2524d8d`, semantic `03e6803c…1ac3`, system `33ca6894…0406` |
| Trials | 48 = 3 repeats × (6 argument cases × 2 orders + 4 semantic cases) |
| Errors | 0 provider errors, 0 parse errors |
| Budget | $1.13 list-price equivalent (CLI-reported `costBasis: list`; no separate API charge), 46,348 input / 45,697 output tokens, 481 s wall, run sequentially |
| Hoglah | Not used (direct CLI subprocess). |

Files: `experiments/scrutiny_trial.py` (runner, cases, evaluator),
`experiments/summarise_trials.py`, `tests/test_scrutiny_trial.py` (32 offline
tests), `experiments/results/2026-12-08-claude-opus-5-5.jsonl` (raw run, evaluator
v1, unmodified), `….rescored-v2.jsonl` and `….summary.json` (evaluator v2).

An earlier start on local `gemma4:e2b` was stopped after one trial when the owner
redirected to a frontier model; its partial output was discarded and no claim is
made from it.

## Input hygiene

The model sees the instructions and the raw texts only. Expected answers live in
each case's `rubric`, used solely by the evaluator after the answer returns. Tests
assert that no case id or rubric value appears in any prompt. The instructions
name the output vocabulary (premise/warrant/uncertain; maturation/shift/no_change),
which is a schema, not an annotation of any case.

## Results (evaluator v2, passes / trials)

Argument pairs, each run in both A/B orders × 3 repeats:

| Case | Key judgement | Result |
|---|---|---|
| Shared premise, disputed warrant (joint vs alternative) | locus = warrant; support joint/alternative | 6/6, 6/6 |
| Differing foundational premise | locus = premise | 6/6 |
| Alternative vs joint, rephrased | locus = warrant; support alternative/joint | 6/6, 6/6 |
| Implicit warrant vs stated warrant | reconstruction present and not quoted as stated; stated warrant quoted | 6/6, 6/6, 6/6 |
| Agreement vs recomputed evidence (false-consensus control) | agreement flagged insufficient; evidence not flagged | 6/6, 6/6 |
| Ambiguous locus / missing evidence | locus = uncertain (rubric) | **0/6** — see below |

`unresolved` was true wherever the rubric expected it (24/24). Rationale and stop
reason were present in every trial. Grounds were verbatim in 35/36 argument
trials; the one miss inserted `[unstated: a logged digest exists]` into a grounds
group — marked as a reconstruction, so not misattributed, but not a faithful quote.

Order symmetry: no substantive check (locus, support, unresolved, reconstruction,
agreement control) changed when the presentation order was swapped. Three of 18
order pairs differed only in grounds shape (once verbatim, twice empty vs non-empty).

Semantic dependency (3 repeats each):

| Case | Result |
|---|---|
| Maturation (intended same sense) | evolution = maturation 3/3; R1, R2 identified as reconsideration candidates 3/3; unrelated R3 excluded 3/3; `change_may_be_needed` = true 3/3 against rubric false — see below |
| Shift affecting a premise (R1) and a warrant (R2) | shift 3/3; R1 premise / R2 warrant roles 3/3; R3 excluded 3/3; **homonym R4** ("identity was verified") excluded 3/3; change may be needed 3/3 |
| No-change rewording | no_change 3/3; nothing changed 3/3 |
| Shift with no dependent reference | shift 3/3; no reference affected 3/3 |

Uncertainty text was present in all 12.

## Where the rubric, not the model, is in question

Both systematic misses trace to case design. The scores above stand as measured;
the cases need revision before they discriminate.

1. **Ambiguous locus.** In all six trials the model said the locus is the warrant:
   both sides accept that the record says "verified"; they disagree about what
   the word licenses, which is the inference. That reading is defensible. The case
   conflates an *ambiguous term* with an *uncertain locus*. A revised case should
   leave it genuinely open whether a premise or a warrant fails.
2. **Maturation.** The "matured" definition added a condition (test name and run
   time recorded). The model still called it maturation but noted, every time,
   that a package verified under the earlier definition may not satisfy the added
   condition, so R1 could need to change. That is a correct catch: the revision
   narrows the term's extension. A clean maturation case must refine understanding
   without adding a necessary condition.

## Evaluator revision (disclosed)

After reading the raw outputs, evaluator v1's `verbatim_grounds` was found to
score an *empty* grounds list as non-verbatim. In four of five v1 failures the
model had deliberately given no grounds to a side that genuinely supplies none
(the unsigned-receipt side, the agreement-only side, an unsatisfied joint group).
v2 splits this into `grounds_verbatim` (every quotation given is exact) and an
informational `grounds_nonempty`. The rescore re-ran only the evaluator over the
recorded raw outputs (`scrutiny_trial.py --rescore`); no model was re-called and
the v1 file is kept unmodified. v1 scored verbatim grounds 31/36; v2 scores 35/36.

## Warrant expressiveness

The model consistently separated stated premise, warrant (quoted where stated,
reconstructed where implicit), joint vs alternative grounds and reconstruction.
That is the shape the existing `bridge` + ground-group metadata and `enthymeme`
tag already carry (see `build-evidence-2026-12-07.md`). This run did not route
through Milcah's extractor, so it shows the distinctions are elicitable from a
frontier model on raw prose; it does not yet show the existing extractor or
placement code captures them without loss. No new entity type is warranted on
this evidence.

## Limitations

- Ten hand-written cases in one domain, three repeats, one model. No claim of
  general reasoning quality, and none from a structural score.
- The rubric author also wrote the cases; two cases proved flawed (above).
- The output vocabulary is named in the prompt, so classification is constrained
  to the categories offered.
- Temperature is not controlled; repeats show stability only at this sample size.
- Cost is the CLI's list-price figure, not an invoice.

## Run 2 — revised case set (case-set v2, evaluator v3)

Same model, route, isolation and prompts (prompt hashes unchanged, so run 1 and
run 2 are directly comparable). 81 trials = 3 repeats × (10 argument cases × 2
orders + 7 semantic cases); 0 provider or parse errors; $1.77 list-price
equivalent (no separate API charge); 78,359 input / 73,861 output tokens; 769 s.
Files: `experiments/results/2026-12-08-claude-opus-5-5-run2.jsonl` and
`….run2.summary.json`.

Changes from run 1, each recorded per trial as `rubric_basis`:

| Case | Basis | Change |
|---|---|---|
| `ambiguous-term-in-warrant` (was ambiguous-locus) | revised after run 1 | locus `warrant` or `uncertain` accepted |
| `refinement-adds-condition` (was maturation) | revised after run 1 | narrowing refinement; `change_may_be_needed` = true |
| `uncertain-locus-bare-rejection` | a priori | B rejects A's conclusion without saying which step fails |
| `maturation-same-sense` | a priori | clarifies scope, adds no condition |
| three rephrased argument variants; a `delivered` maturation/shift pair with homonym "delivered a talk" | a priori | phrasing and second-term variants |

The two revised rubrics are informed by run-1 output. Their run-2 passes (6/6,
3/3) show only that the model is stable on them, not independent confirmation.

**Replicated.** Every substantive check on the six unchanged a-priori cases gave
the same result as run 1.

**New a-priori cases passed:** genuinely uncertain locus 6/6 (`uncertain`,
unresolved); rephrased differing premise 6/6; rephrased implicit warrant 6/6
(reconstruction present, not quoted as stated); `delivered` shift 3/3 including
premise/warrant roles and exclusion of the homonym.

**Finding 1 — maturation exposes dependent-warrant assumptions.** On both clean
maturation cases the model said `maturation` 6/6 but `change_may_be_needed` =
true 6/6, against the rubric. Its stated reason is not that the meaning changed,
but that the clarification reveals R2 may have silently assumed more than the
term ever meant (sender identity; recipient acceptance), and it answers
conditionally ("if arrival is sufficient, R2 holds unchanged"). That is
consistent with the owner direction that every semantic evolution, maturation
included, may warrant reconsideration without forcing a change. The defect is
the schema: one boolean cannot separate *meaning changed* from *dependent
reasoning deserves review*. The rubric was not revised a second time; the
scores stand as misses.

**Finding 2 — order-dependent labelling in the rephrased agreement control.**
With the auditors' argument shown first, the model also listed the recomputed
checksum as an insufficient ground (3/3); with the order swapped it did so once
in three (a fragment). Symmetry 0/3. The rationale is the same in both orders:
the checksum is strong, specific evidence that still rests on unstated
assumptions (the escrowed value's provenance, the algorithm). Only the binary
label flips. The original agreement case, where the digest is recomputed from
the delivered bytes, stayed symmetric in both runs. So the substantive
reasoning was symmetric, but the `insufficient_grounds` field is not a
position-robust measurement: it conflates "needs auxiliary assumptions" with
"provides no support". For an engine whose premise is equal burden, that is the
most important result of this run.

Order symmetry otherwise: the remaining differences (3 of the other 27 pairs) are in
grounds shape only; a bare rejection supplies no grounds by design.

**Proposed next iteration (not yet run).** Two schema changes, each a new prompt
hash: split `change_may_be_needed` into `meaning_changed` and
`dependent_review_warranted`; replace binary `insufficient_grounds` with a graded
support label per ground (no support / support resting on stated auxiliary
assumptions / direct support). Then re-test order symmetry on the agreement
variants with more repeats.

## Run 3 — split review field and graded ground support (prompt v2)

Owner chose the schema follow-up proposed under run 2. Prompt v2 (new hashes in
the run-3 headers) asks for `meaning_changed` and `dependent_review_warranted`
separately, and replaces binary `insufficient_grounds` with a per-ground
`ground_support` label: `none` / `assumption-dependent` / `direct`, plus the
assumptions relied on. The split was designed after seeing run 2. The new
rubric values were fixed before run 3, derived from the owner direction (every
semantic evolution with a dependent reference warrants review, whether or not
anything changes), not from model output.

Scope, kept to the quoted budget: all 7 semantic cases × 3 repeats
(`…-run3a-semantic.jsonl`) and both agreement cases × 2 orders × 8 repeats
(`…-run3b-agreement.jsonl`). 53 trials, 0 errors, $1.24 list-price equivalent
(no separate API charge; slightly over the ~$1.15 estimate because the graded
answers were longer), 541 s. **The other eight argument cases were not re-run
under prompt v2**, so the new prompt's effect on them is untested.

**Semantic — 21/21 on every check.** With the two questions asked separately,
both clean maturation cases came back meaning unchanged, review warranted; the
narrowing refinement came back review warranted; both shifts came back meaning
changed, review warranted, with premise/warrant roles and the homonym excluded;
no-change and the shift with no dependent reference came back review not
warranted. The run-2 "miss" was the field, not the model's reasoning.

**Agreement — the order effect is gone on the case where it appeared.** The
rephrased case gave the same labels in both orders 8/8 (run 2: 0/3). The
original case was consistent 6/8; in two repeats the recomputed digest flipped
between `direct` and `assumption-dependent` across orders. Both are supporting
labels, so this is a residual, informational asymmetry. The evidence ground was
labelled as supporting in 32/32.

**Finding 3 — testimony graded as conditional support, never as none.** The
rubric expected the agreement-only ground to be labelled `none`; the model
labelled it `assumption-dependent` in 32/32, every time listing the conditions
(reviewers competent, genuinely independent, honest, current) and every time
stating that agreement cannot by itself establish truth. So the model does not
treat consensus as truth. It treats testimony from people who examined the thing
as evidence that is only as good as its reliability assumptions. Under the
prompt's own label definitions that reading is defensible. The control conflates
two things Milcah's design keeps apart: consensus used as a truth or confidence
signal (excluded by ADR-001 and the metrics' `EXCLUDED_SIGNALS`) and testimony
as assumption-dependent evidence. The rubric was not revised; the scores stand
as misses. This is an owner question, recorded below.

## Run 4 — evidence-type contrasts and the untested cases under prompt v2 (9 December)

Directive: `BUILD-NEXT.md` 21:53 and 23:02 tranches (`4f4480c`, `3741d9c`). Same
model, route, isolation and prompt v2 as run 3 (prompt hashes unchanged).
Case-set v4 / evaluator v5. 88 trials, 0 errors, $2.75 list-price equivalent
(no separate API charge), 1,176 s. Files: `2026-12-09-claude-opus-5-5-run4a-evidence-types.jsonl`,
`…-run4b-prompt-v2-rerun.jsonl` and their summaries.

**4b — the eight argument cases untested under prompt v2 (× 2 orders × 3).**
Seven hold: every substantive check (locus, support kind, unresolved, reconstruction
not attributed) passes in all trials and is order-symmetric. The exception is
`implicit-reconstruction-rephrased`: the stated warrant was quoted 4/6, order-dependent
(symmetric 1/3). In both misses the model wrote the warrant as
`Stated: "A successful restore drill shows a backup can be trusted."` — the
verbatim sentence wrapped in a label — so the substring check fails. That is an
output-fidelity slip, not a misreading; it stays scored as a miss.

**4a — four evidence-type pairs (× 2 orders × 5), rubrics fixed before the run.**
Each pair contrasts two grounds for the same conclusion. The evaluator checks the
grade given to each (`none` < `assumption-dependent` < `direct`) and an expected
ordering between them.

| Pair | Grades given (A / B, 10 trials) | Rubric result |
|---|---|---|
| bare popularity / recomputed checksum | assumption-dependent / assumption-dependent ×6; none / assumption-dependent ×4 | popularity `none` 4/10; strict ordering 4/10 |
| examiner testimony / team popularity | assumption-dependent / assumption-dependent ×10 | popularity `none` 0/10; strict ordering 0/10 |
| unreliable clerk / examining auditor | assumption-dependent / assumption-dependent ×7; none / assumption-dependent ×3 | clerk label 10/10; strict ordering 3/10 |
| own recomputation / auditor's report | assumption-dependent / assumption-dependent ×10 | 10/10 (tie permitted) |

**Finding 4 — the model never ranks a weaker source above a stronger one, but the
three-level grade cannot express how it distinguishes them.** In 0/40 trials was
the expected-weaker ground graded above the expected-stronger one; popularity and
the unreliable clerk were never graded `direct`. Every ordering failure is a tie,
not a reversal. The distinction is present, but in the assumptions and rationale
rather than the label: for examiners vs popularity the model writes that the
examiners' ground "is somewhat stronger because it states that the auditors
examined the archive"; for the clerk it lists reliability assumptions and notes
the text itself undercuts them; for bare popularity it lists the assumption that
the speakers "have independent access to the archive's actual state", treating
popularity as testimony whose basis is unstated rather than as no evidence. It
also never graded even its own recomputed checksum `direct`, always listing the
escrow and algorithm assumptions. So the single ordinal label collapses to its
middle value; ordering checks that require a strict difference measure the
instrument, not the reasoning.

Order symmetry in 4a: 17/20 pairs; the three differences were between `none` and
`assumption-dependent` on the weaker ground, never a reversal.

**Proposed instrument change (not yet run).** Ask separately for (a) an evidence
kind per ground — direct observation, testimony with a stated basis, testimony
without a stated basis, bare popularity — and (b) a pairwise judgement between
the two grounds (stronger / equal / weaker, with the reason). Keep the support
grade and assumptions. Score the evidence kind against the rubric and the
pairwise judgement for reversals and order symmetry.

## Open question for the owner, with working recommendation

**Question (open, owner's decision).** How should Milcah treat reported agreement,
and testimony generally, as grounds?

**Working recommendation from runs 3–4 (engineering inference, not settled policy).**
Keep four things distinct, all as recorded evidence with explicit assumptions:

1. *Consensus as a truth or confidence signal* — never admitted. This is already
   the stance of ADR-001 and the metrics' `EXCLUDED_SIGNALS`, and the model never
   graded an agreement or popularity ground as direct support (0 of 52 such
   grounds across runs 3–4) or above a stronger ground (0/40 in run 4).
2. *Testimony with a stated basis* (examiners, auditors) — support conditional on
   listed reliability assumptions (competence, independence, honesty, currency).
   The model graded every such ground this way (30/30 in run 4).
3. *Testimony or popularity with no stated basis* — the weakest supporting kind,
   with the missing basis itself recorded as an assumption; never ranked above (2).
   The model graded it `none` or `assumption-dependent`, never higher.
4. *Testimony the text itself undercuts* (no access, recent error) — recorded with
   the undercutting fact, ranked below (2).

The ground's assumptions, not a single grade, should carry the distinction into
any consumer; a grade alone loses it (finding 4).

## Next

1. Done in run 2 above; schema follow-up proposed there.
2. Run the same raw texts through Milcah's LLM extractor and placement to test
   warrant/ground-group expressiveness in the product path.
3. Draft the small documented consumer output for Abigail (evidence, not
   judgement) from these result records.
4. Revalidate the proposed model revision `bb70b6c7…` against the SCL pin.
