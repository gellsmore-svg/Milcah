# Rational polarity and the consult contract: M2.2 evidence

9 December 2026. This covers Milcah's P1 contribution to M2.2: typed rational polarity, a new multi-segment holdout, and a narrow consumer contract for Abigail. It is engineering evidence. Nothing here is approved or adopted, and no Abigail host integration exists yet.

## What changed

| Commit | Change |
|---|---|
| `bdbdbf8` | Opt-in `polarity=True` (needs `grounded=True`) on `build_extraction_prompt`, `parse_extraction_response` and `HoglahExtractor`. Each typed link and ground group carries `supports`, `undermines` or `unknown`, kept separate from direction and relation role. A statement that a needed ground is absent goes to `missing_grounds`, never to a ground group. The unit `text` keeps the author's proposition; any judgement goes to `assessment`, and `attribution` records `author`, `reported` or `reconstruction`. A repeated quote can be pinned with `{"quote", "within"}` as well as `occurrence`. Every unit records the `sha256:` revision of the text its offsets refer to, and whole-document spans carry their `segment_index`. An omitted link polarity is `unknown`, never assumed support. Legacy and M1 grounded output are unchanged. |
| `dddf183` | The holdout key and scorer, committed and pushed **before** any model run of them. |
| `1df0fbe` | `milcah.consult/1`, the `milcah consult` CLI, the opt-in `ClaudeCliRoute`, the Keturah capability `scrutinise_proposition_group`, an Abigail-shaped example consumer, and the live consult key. |

## Holdout: new extractor vs M1 baseline, same model

There are nine raw multi-paragraph cases: contrary evidence, missing support, a three-paragraph transitive chain, warrant vs premise, a quote repeated across paragraphs, a homonym, reordered joint grounds, two-speaker dissonance, and a no-support control. Both arms run the actual `HoglahExtractor(grounded=True, per_segment=False)` over the whole document, so links can cross paragraphs. The new arm adds `polarity=True` at `dddf183`. The baseline is the M1 extractor exported from `2dcafa3` with `git archive`. Each arm made 27 calls (3 repeats) with 0 errors. Model: `claude-opus-5-5` via headless Claude Code 2.1.340, isolated per call.

| | New (`dddf183`) | Baseline (`2dcafa3`) |
|---|---|---|
| Expected links found | 47/48 | 43/48 |
| Relation role correct, of found | 47/47 | 43/43 |
| Polarity correct, of found | 46/47 | not expressible |
| False links between anchored units | **4** | 0 |
| Links touching unanchored units (not scored) | 39 | 39 |
| Forbidden ground presented as support | 0/18 | 0/18 |
| Missing ground recorded (missing-support) | 3/3 | not expressible |
| Explicit dissonance per key | 3/6 (contrary-evidence 3/3, two-speaker 0/3) | not expressible |
| Reported speaker attributed as `reported` | 3/3 | not expressible |
| Verdict written into proposition text | **0/30** units | 2/30 units (1 trial) |
| Repeated quote located in the right paragraph | 3/3 | 3/3 |
| Joint grounds / homonym kept unlinked | 3/3 / 6/6 | 3/3 / 6/6 |
| Mean input / output tokens per call | 1,779 / 1,137 | 1,269 / 921 |
| Median wall time per call | 8.4 s | 9.0 s |
| Cost (list-price equivalent, no separate charge) | $0.80 | $0.64 |

Anchored precision is 47/51 for the new arm and 43/43 for the baseline. It covers anchored links only. No global precision is claimed, because 39 links in each arm touch units the key does not anchor.

### Misses and false links, case by case

- **Two-speaker dissonance (3 false links, dissonance 0/3).** In all three trials the new extractor linked Tom's reason ("the dry run used last year's schema") to Priya's claim as `evidence`/`undermines`. It never linked the two opposed conclusions directly. The precommitted key names only the safe/unsafe pair as dissonance, so these count as false links. My reading is that the undermining link is rational and the missing piece is a direct conflict link between the two conclusions. That is judgement, not a score, and the key is unchanged.
- **Repeated quote, trial 3 (1 false link).** "The courier was late" was linked to "intact on arrival" as a premise with polarity `unknown`. It is not support, but it is an unwarranted link.
- **Missing support, trial 1 (1 missed link).** The rule "Shipping requires…" reached the conclusion only through a reconstructed step ("the requirement is not met"), not through a direct warrant link.
- **Missing support, trial 3 (1 polarity miss).** The model typed the unmet rule as a warrant that *undermines* shipping. The key expects `supports`, the rule's role towards the conclusion it licenses. Both readings are arguable; the key stands.
- **Baseline.** It omitted the contrary report's link in 3/3 contrary-evidence trials, since its format cannot say "undermines". It missed the same warrant link as the new arm in 2/3 missing-support trials. In one two-speaker trial it wrote "(Priya's position; contested by Tom)" into the conclusion text.

The M1 finding that the missing ground was filed as support (0/3) does not recur. In all three missing-support trials the absent signature is a `missing_grounds` entry on the conclusion. In trials 1 and 3 the conclusion is undermined through a reconstructed step ("the requirement is not met"). In trial 2 the model instead reconstructed the author's implicit assumption ("the signature will be verified before shipping today") as a supporting premise, flagged as a reconstruction, and still recorded the missing ground. The absence itself was never filed as support.

## Consult contract (`milcah.consult/1`)

`consult(request, submit)` takes the consumer's held propositions and one candidate statement. It makes at most one call through the **caller's** model route; Milcah selects no provider. It returns:

- exact grounded relations, with offsets into each proposition's own text and its `text_sha256`, a relation role and a polarity;
- ground groups;
- dissonance;
- unknowns: missing grounds, unknown polarity, ambiguous quotes, unresolved links and reconstructions;
- advisory assessments;
- a stop reason: `completed`, `unresolved_dissonance`, `no_relations`, `provider_unavailable`, `malformed_output`, `budget_exhausted` or `invalid_request`;
- `no_change`: whether anything bears on the held propositions. It is null when scrutiny did not run.

Originals are echoed unchanged and `adopted` is always false. `validate_consult_result` deterministically checks every reference against the request text and needs no model.

The Keturah manifest now declares `scrutinise_proposition_group` with these schemas (`validate_manifest` returns no errors). `examples/consult_consumer.py` is a minimal Abigail-shaped consumer. It keeps held statements, stores Milcah output as evidence, keeps the candidate as `proposed`, and refuses to retain a result that fails validation.

### Live run

`experiments/consult_live.py` was run at `1df0fbe` (clean tree): four precommitted cases × 2 repeats, 8 calls, 0 errors, $0.31. Each call averaged 1,790 input and 1,495 output tokens, with a median of 13.8 s.

| Case | Expectation | Result |
|---|---|---|
| conflict: courier photographs a broken seal | dissonance with held statements; candidate not support; not no-change | 2/2 |
| support: second inspector found the seal intact | support, no dissonance, not no-change | 2/2 |
| unrelated: van repainted | no-change, no dissonance, no support | 2/2 |
| missing ground: delivery note unsigned | candidate not support; recorded as missing or contrary | 1/2 under evaluator v1, 2/2 under v2 |

In all 8 trials the result was retained, the originals were unchanged, the candidate stayed `proposed` and `adopted` was false.

**Evaluator revision, disclosed.** Evaluator v1 counted the candidate's support for a *reconstructed* step ("because the note is unsigned, the release condition is not met") as support for a held statement. A reconstruction is not a held statement, and the relation check already excluded it, so this was a scorer bug. v2 fixes it. `--rescore` re-scores the recorded output with no model call (`2026-12-09-consult-live-1df0fbe.rescored-v2.jsonl`). The key is unchanged.

## Exit criterion and gaps

The tranche exit asks that Abigail can consult Milcah on a conflicting new statement and retain support and contrary evidence without overwriting the original or adopting a conclusion. The **library contract** meets this in the live run above, through an example consumer. **Abigail's host adapter does not consume Milcah yet.** Its M2.1 host work is in progress, and M2.2 integration is listed after it. This is therefore an independently exercised contract, not an integration.

The Keturah capability is declared, but no installed host has discovered or invoked it. Placement is not exercised by either harness. Cross-paragraph links are scored only in the whole-document path; per-segment extraction still cannot link across segments. Temperature cannot be set on this route, so variation is sampled by repeats.

## Direct conflict link (`562e4a0`)

Run 1 never linked opposed conclusions directly (0/3). With `polarity=True` the extractor may now record `{"relation": "conflicts"}` between two units that cannot both be accepted, separate from any undermining reasons. A conflict is always `undermines`; any other polarity is left unresolved, and the relation is rejected outside polarity mode. `consult` reports it as dissonance with basis `conflict`.

**Key v2, committed and pushed before running.** It has 12 cases:
- The two-speaker case now requires a direct conflict link.
- A new cross-paragraph contradiction case requires one: the vendor reports all forty units updated, while the site log shows unit 12 never was.
- Two controls must not get one: safe on staging versus unsafe on production, and a bridge open on Monday versus closed on Tuesday.

*Disclosed:* links that run 1 showed to be rational are now **allowed**: one speaker's reason undermining the other's claim, and the two test reports conflicting. Allowed links are neither required nor counted false. I chose them after seeing run 1.

Both arms use the same model and the same key, at 36 calls each with 0 errors. The comparison arm is the previous polarity extractor, exported from `17f3102`.

| | Conflict link (`562e4a0`) | Previous (`17f3102`) |
|---|---|---|
| Direct conflict link where required | **6/6** | 0/6 |
| False conflict on the two controls | 0/6 | 0/6 |
| Explicit dissonance | 9/9 | 6/9 |
| Expected links / polarity correct | 48/48 / 45/48 | 48/48 / 45/48 |
| False anchored links | **2** | 0 |
| Unanchored links (not scored) | 42 | 43 |
| Forbidden ground as support / verdicts in text | 0 / 0 | 0 / 0 |
| Mean input / output tokens; median wall | 1,926 / 984; 8.5 s | 1,776 / 1,050; 8.6 s |
| Cost | $0.97 | $0.90 |

**Side effect.** In 2 of 3 missing-support trials, the conflict-aware prompt also linked "Nobody has verified the signature yet" straight to the conclusion as `evidence`/`undermines`. That was on top of recording it as a missing ground. Absence is then encoded twice, once as a missing ground and once as contrary evidence, which blurs the distinction the owner asked for. The previous prompt did not do this on the same key. The 3 polarity misses are identical in both arms: the unmet rule is typed as undermining shipping.

Next, I propose telling the model that a statement of absence is never contrary evidence, then re-running on a fresh precommitted key. Re-running this key after tuning on it would overfit.

## Absence is not contrary evidence (`aab373a`)

The polarity guidance now says a statement that a needed ground is absent must not be linked, by a link or a ground group, to the unit it leaves unsupported. Contrary evidence is described as a positive reason to doubt.

**Case set v3, committed and pushed before running.** It has 6 fresh texts, none reused from v2:
- an absence with a stated rule, and an absence without one;
- a genuine-contrary control: a later survey finds a crack, so the fix must not suppress real undermining evidence;
- an absence and a contrary report together;
- a conflict regression case and a non-conflict control.

The new check `absence_as_contrary` flags any link or ground group from the conclusion to the absence statement. Both arms ran 18 calls on the same model with 0 errors. The comparison arm is the conflict extractor, exported from `562e4a0`.

| v3 (held out) | Fix (`aab373a`) | Previous (`562e4a0`) |
|---|---|---|
| Absence linked to the conclusion | **0/9** trials | 4/9 |
| Missing ground recorded | 9/9 | 9/9 |
| Expected links found | **13/18** | 18/18 |
| Polarity correct, of found | 12/13 | 11/18 |
| False anchored links | 0 | 4 |
| Genuine-contrary control: crack undermines refilling | 3/3 | 3/3 |
| Conflict link / false conflict | 3/3 / 0/3 | 3/3 / 0/3 |
| Explicit dissonance | 6/9 | 6/9 |
| Cost; mean in/out tokens; median wall | $0.47; 1,995/922; 6.9 s | $0.45; 1,921/891; 6.9 s |

**Over-correction.** All five lost links are in the absence-and-contrary case. In 3/3 trials the fix arm put no undermining link from "The customer wrote that the parcel never arrived" on the conclusion "The order can be closed", and in 2/3 it dropped the rule's warrant link too. The objection appears only in the advisory assessment ("Unsupported: … the customer's report does not support …"). The previous arm did link the customer's report, but as `unknown`, not `undermines`, and typed the unmet rule as undermining. Neither arm met the key on this case: explicit dissonance was 0/3 in both.

My reading, which is inference and not a score, is twofold. First, the model treats a report of non-occurrence ("never arrived") as if it were a statement of absence. Second, once a conclusion has a missing ground, it stops linking anything to it. The genuine-contrary control, a positive report of a crack, was unaffected.

**Seen-case check, not held out.** On the v2 key, where the side effect was first observed, the fix arm found 47/48 links with 47/47 polarity correct, 0 false links, conflicts 6/6 with 0/6 false, and the missing ground 3/3. That is 36 calls, $0.98. The absence links seen at `562e4a0` did not recur, but these cases informed the fix.

Next, I propose clarifying that a report that something did *not* happen is positive contrary evidence, not an absence. The model should still link the rule and the other grounds when a ground is missing. I would test that on a fresh precommitted key (v4).

## M2 integration follow-up: consult/2 and kinds of negative information

The owner review of `4b9be2b` asked for three things: a hardened consumer boundary (A), honest no-change semantics (B), and one focused experiment on kinds of absence before integrating (C). Each review finding was reproduced as a failing probe before it was fixed.

### A. `milcah.consult/2` (`9cdea05`)

**Before the fix:**
- `consult` crashed on a non-list `propositions` or an unhashable id.
- `validate_consult_result` crashed on a non-object relation or `stop`.
- It accepted results with missing originals, a replayed request id, and bad references in unknowns or dissonance.
- Provider error text was echoed back unbounded.

**Now:**
- **Request validation is total.** Ids must be unique non-empty strings; the request must be plain JSON within size limits; the budget is 0–1, and `true` is rejected. An invalid request yields no originals, relations or digest.
- **Results are bound to one request.** Each result carries `request_digest`, and validation requires the exact `request_id`, `scope`, `candidate_id` and digest, plus the complete original set exactly once (text, source and hash).
- **Every reference is checked strictly.** That includes unknowns, assessments, dissonance (exactly two sides and a known basis), relation type, conflict polarity, stop reason, call count and detail length. Validation never raises.
- **Failures are contained.** Provider errors report only the exception type. Non-text replies and parser exceptions become `malformed_output`.

There are 62 new tests: malformed requests and results, 28 targeted mutations, replay against another request, and the bearing cases. Validation proves shape and fidelity to the request. It does not prove truth, authority or rational adequacy, so the consumer still rechecks its own scope.

### B. Bearing instead of a bare no-change

`bearing` takes one of three values:
- `bears`: a direct relation or ground group of any polarity, or one step through a reconstruction, connects the candidate to a held proposition.
- `no_detected_bearing`: the candidate was located, nothing about it is unresolved, and the scope is stated as "one extraction pass; relations Milcah did not detect may exist".
- `incomplete`: anything else.

`coverage` lists the direct and via-reconstruction held propositions. `no_change` remains as a compatibility view. The contract is versioned because the meaning changed.

### C. Kinds of negative information (`e8d9d91`)

I removed the categorical sentence the owner objected to. The guidance now distinguishes four kinds of negative or opposing information:
- an absent ground;
- a report of non-occurrence, whose force depends on scope, period, method and reliability;
- a contrary positive observation;
- a conflict under the same conditions.

A missing required condition may undermine a *permission* conclusion without showing that the event did not happen, and the rule and the present grounds stay linked.

**Case set v4** has 7 fresh texts, precommitted at `e8d9d91` before any run. Where the text leaves force conditional, the key allows a set of polarities. Unanchored links are recorded in full for audit. Each arm made 21 calls on the same model with 0 errors.

| v4 | `e8d9d91` (integrated) | `aab373a` | `562e4a0` |
|---|---|---|---|
| Expected links found | **16/21** | 11/21 | 14/21 |
| Polarity correct, of found | 12/16 | 10/11 | 14/14 |
| False anchored links | 2 | 2 | 3 |
| Unanchored links (recorded, not scored) | **19** | 23 | 33 |
| Unsupported inferences | 0 | 0 | 0 |
| Conflict link / false conflict | 3/3 / 0/3 | 3/3 / 0/3 | 3/3 / 0/3 |
| Missing ground recorded | 6/6, any 3/3 | 6/6, 3/3 | 6/6, 3/3 |
| Mixed contrary + missing: rule linked | 3/3 | 1/3 | 1/3 |
| Mean in/out tokens; median wall | 2,285/994; 9.3 s | 2,002/1,079; 8.8 s | 1,928/1,163; 10.2 s |
| Cost | $0.59 | $0.61 | $0.64 |

**Misses with the integrated guidance:**
- **Uncertain testimony:** the passer-by's report was left unlinked to the claim it bears on in 3/3 trials. This happens in every arm, so it is not a regression.
- **More hedging:** the passed credit check was typed `unknown` towards "the loan may be paid out" in 3/3 trials, and the scoped negative result was typed `unknown` in 1/3. The key expects `supports`.
- **The customer report:** it was linked in only 1/3 trials in the mixed case.
- **False links:** both are camera coverage → "no one was seen" as support. That is arguably sound, but the key does not allow it. The other arms made the same link.

As the owner directed, tuning stops here. The guidance is integrated with these limits stated.

RS has been asked, in its own directive, to supply author-grounded examples of kinds of absence. They are not yet available, so v4 is generic synthetic text.

### D. Live consumer check on consult/2

`experiments/consult_live.py` case set 2 adds precommitted bearing expectations: conflict, support and missing-ground should `bear`, and the unrelated control should be `no_detected_bearing`. Run at `f85998f`: 8 calls, 0 errors, **30/30 key checks**, bearing as precommitted in 8/8, originals unchanged and nothing adopted in 8/8. Mean 2,298 input and 1,469 output tokens, median 12.9 s, $0.32.

The first attempt, at `fe8d1b3` on 9 December, hit the account's usage limit after two cases. The remaining six stopped cleanly as `provider_unavailable`, with bearing `incomplete` and `no_change` null. That was an unplanned real exercise of the unavailable-provider path. A concurrent Codex session committed that trace (`f85998f`) and ran the same four cases on GPT-6.2-Sol through a new opt-in `CodexCliRoute` (`m2-codex-consult.md`).

## IOMR amendment through SCL

`design-work/product-iomr/iomr-amendment-m2-2026-12-09.py` called `update_proposal` through the SCL service at main `bd790714bd22462d1a85c95bc1c39e0235bffcef`. That revision is a verified successor of the reviewed `a84347d`, differing only in `AGENTS.md` and `BUILD-NEXT.md`. The script read the live proposal and checked both expected revisions before writing. The identical amendment was rehearsed first on a scratch copy.

| | |
|---|---|
| Proposal | `proposal-2fcadc68b8f220ff1975a940`, state `proposed`, approval not verified |
| Base model revision | `67ab9b579b58ca991bdcec86e04f6467fec5a4e1ea73cbcffb80270ef0f1d610` (unchanged; canonical records still empty) |
| Proposal revision | `bb70b6c7…` → `f86851ed647c5c1b0a1b651ada5966ff36710ac90c2e7f107e09022e4b848862` |
| Candidate revision (preview) | `7fd62bc3a815cba8c13b1f2e89f0132eaf79019244c15a37309a0d00eeb80f97` |
| Validation | `validate_proposal` valid, 0 findings; `validate_model` valid; preview 0 destructive changes; required approval: reviewer |
| Changes | 73 → 91 |

The 18 added changes are:

- four sources: the M1/M2 owner direction at `888bb02`, and the three evidence documents at their commits;
- four owner-stated requirements, each traced with `specifies` to existing interactions and constrained by the stated scrutiny boundary:
  - `requirement-typed-rational-relations`
  - `requirement-original-proposition-preserved`
  - `requirement-exact-source-occurrence`
  - `requirement-consumer-receives-evidence-not-adoption`
- nine relationships;
- open question OQ-005, the testimony vs consensus policy.

Five existing requirements gained evidence references, and OQ-001's context records the consult gap. Each new requirement states its acceptance and its known gaps. Requirements are evidenced as partially realised, not fulfilled.

`get_intent_coverage` shows all four intents traceable, with no local open-question blockers. OQ-001 blocks collective integration only. OQ-005 blocks `testimony-evidence-policy`, not a requirement, because no requirement yet encodes that policy. `product_ready` is false only because the chain records are uncommitted. Nothing is approved, committed or adopted.

**Follow-up after the conflict run.** `design-work/product-iomr/iomr-amendment-conflict-2026-12-09.py` replaced the stale gap on `requirement-typed-rational-relations` and cited the conflict evidence. It used the same service and pin and was rehearsed first. The proposal revision moved from `f86851ed…` to `11ae481c66baa45fddd11e5687c044d6d8308e38be6043ba8f26210cfc0228e7` (92 changes). It validates with 0 findings, the candidate is `6e85437c97246d04030a5dea128e9ae1d22e1f36c5fb656959e9a3339e9ab3dd`, and there are 0 destructive changes. It is still `proposed`, and nothing is approved.

**Follow-up after the absence run.** `iomr-amendment-absence-2026-12-09.py` used the same service and pin and was rehearsed first. It moved the proposal revision from `11ae481c…` to `673742b083c656ae7cccd884a788fc8c51d031a8092a198c1189ccca8a28a8dc` (93 changes). It validates with 0 findings, the candidate is `acec5034e0f2f4d734a328088c64985ebd35dc4109ac22e58a8cf5d20ae0e79d`, and there are 0 destructive changes. The gap on `requirement-typed-rational-relations` now records the under-linking. It is still `proposed`, and nothing is approved.

**M2 follow-up and owner position/coherence input (10 December).** `iomr-amendment-m2-followup-2026-12-10.py` used the same service and pin, rehearsed first, and made two `update_proposal` calls:

1. It appended the owner-staged `POSITION-COHERENCE-AMENDMENT-REQUEST.json` unchanged, after checking that its expected base and proposal revisions matched and that no ids overlapped. That adds 7 operations: one source and two stated requirements, `requirement-scrutinise-substantiation-independently` and `requirement-scrutiny-does-not-confer-commitment`, each with two trace links. The revision moved from `673742b0…` to `11dea9d917bf469a2b369959f90aeda7d73e8a53f0287d2a1759bdd18b725bdd`.
2. It cited the consult/2 and v4 evidence and refreshed the gaps on `requirement-consumer-receives-evidence-not-adoption` and `requirement-typed-rational-relations`. The revision moved to `d3ddf73bd2989b4bf14d0a2820e3d2500469964097370a3abde0d2240f7ea2c1`.

The proposal now has 101 changes and validates with 0 findings. The candidate is `0debb776aeccb76b91e5bc2dd83f4f5027c699d63b2debecc71c5126421aa735`, with 0 destructive changes. All four intents are traceable, with no local open-question blockers. It is still `proposed`, and nothing is approved. The substantiation requirement is not yet implemented.

## Reproduce

```sh
# holdout (new arm, then baseline)
.venv/bin/python experiments/polarity_holdout.py --arm new --repeats 3 --out new.jsonl
mkdir -p /tmp/b && git archive 2dcafa3 src | tar -x -C /tmp/b
MILCAH_SRC=/tmp/b/src MILCAH_SRC_COMMIT=$(git rev-parse 2dcafa3) \
  .venv/bin/python experiments/polarity_holdout.py --arm baseline --repeats 3 --out base.jsonl
.venv/bin/python experiments/polarity_holdout.py --summarise new.jsonl
# consult contract
.venv/bin/python experiments/consult_live.py --repeats 2 --out consult.jsonl
.venv/bin/python experiments/consult_live.py --rescore consult.jsonl
milcah consult request.json --claude-model claude-opus-5-5   # one call; no route -> provider_unavailable
.venv/bin/python -m pytest -q
```

Recorded inputs, raw outputs and scores are in `experiments/results/2026-12-09-polarity-holdout-*` and `2026-12-09-consult-live-1df0fbe*`.

## Next

1. Ask for an explicit conflict link between opposed conclusions, then re-run the two-speaker case under a new precommitted key.
2. Coordinate the consult contract with Abigail PR #1 once its M2.1 host exists. Offer the Keturah declaration for host discovery.
3. Owner questions remain open: the testimony vs consensus policy (OQ-005, proposed) and which Abigail intent a scrutiny may inform (OQ-001).
