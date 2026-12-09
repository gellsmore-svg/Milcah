# Milcah product IOMR: modelling review

Proposed model only. The runtime is unchanged. PR #20 is unmerged. The model is not approved.

## Tooling

SCL `af21cc797dc93dc046f793e422248b99ee95f909`, experimental `iomr-evolved` 2.1.0. Issue #21 names that main or a reviewed successor. `origin/main` is that commit. The service ran from an extract of that pin. The project was created with `bootstrap_project`.

Model id `milcah`, path `knowledge`. Among the `imk.json` files checked (`abigail`, `deborah`, `ellensuly`, `keturah`, `mahalath`, `milcah`, `tirzah-semantic-engine`) the id is unique. This repository's `main` had no `imk.json`.

## Provenance

SCL #90 is open and has no comments. On this pin, `apply_changes` of an `ai-inferred` proposal forces `original_basis` to `inferred`, stores basis `derived`, and turns `proposed` into `planned`. `get_intent_coverage` shows that candidate status as `planned`. The stored change list still says `proposed`, and the one stated decision is still `stated` there. This tranche does not approve or commit, so the canonical model is not rewritten. The origin was not changed to `human-authored`.

## Bootstrap

- `imk.json`: `iomr-evolved` 2.1.0, model path `knowledge`, `model_id` `milcah`.
- `knowledge/metamodel.json`: the shipped 2.1.0 metamodel.
- `knowledge/nodes/records.json` and `knowledge/relationships/links.json`: empty arrays. They are still empty after the proposal.
- `meta/open-questions.md`: the register header only. The four questions are in the proposal and compile on commit.

Base model revision `67ab9b579b58ca991bdcec86e04f6467fec5a4e1ea73cbcffb80270ef0f1d610`. `validate_model` on this pin is valid.

## Reconciliation with PR #20

PR #20 remains open and unmerged at `e253eeb5e91bf1907daff8dfcd2dc1ba40f9c38e` on `iomr/consumer-root`. Its scaffold is `iomr-evolved` 2.0.0 at `meta/iomr-model`, with no `model_id`. `proposal-53e2c9967643d57ebf4838b5` holds 40 `capture_source` operations and stays on that branch, still proposed. This branch does not copy those captures and does not merge that PR.

## Proposal

| | |
|---|---|
| Proposal | `proposal-2fcadc68b8f220ff1975a940` |
| State | `proposed`; approval absent |
| Origin | `ai-inferred`; author claim `Grok` |
| Proposal revision | `ac71ee57438d7c29b2413b7fec3bf474803e1b00810f7caafc943903b446b192` |
| Base model revision | `67ab9b579b58ca991bdcec86e04f6467fec5a4e1ea73cbcffb80270ef0f1d610` |
| Validation | `valid`, 0 findings, `candidate_valid` true |
| Changes | 72: 24 records, 43 relationships, 1 source, 4 questions |
| Destructive changes | none |

The one `stated` record is `decision-scrutiny-boundary`. Its text is the Scrutiny boundary section, which restates the constraints in issue #21: recursive scrutiny, no finding of truth from consensus or a coherence score, unresolved dissonance stays visible, competing frameworks receive the same scrutiny, and no supplier is required.

The root intent `intent-recursive-scrutiny` is `inferred`. Its sentence completes the purpose clause in issue #21. It is not a separate confirmation.

Ten requirements are `derived` restatements of that boundary or of the design-basis sections that quote the README, the philosophy, and `src/milcah/metrics.py`. The three refinements, three outcomes, three interactions, the scrutineer, the system, and `requirement-scrutiny-may-remain-unresolved` are `inferred`.

## Traceability

`get_intent_coverage` with this proposal id. Every leaf is covered. No untraced outcome. No cycle. `product_ready` is false because the chain records are uncommitted and four questions are open.

| Intent | Coverage | Open questions | Uncommitted chain records | product_ready |
|---|---|---|---|---|
| intent-recursive-scrutiny | descendant | 4 | 21 | false |
| intent-visible-reasoning | direct | 4 | 8 | false |
| intent-equal-pressure | direct | 2 | 9 | false |
| intent-honest-score | direct | 2 | 7 | false |

## Open questions

All four stay open.

- OQ-001 blocks `requirement-milcah-does-not-own-cognition`. Which integrated Abigail intent a scrutiny may inform is unanswered. The nine ids in `proposal-028ef4af4248ea7e0ab80439` are still unintegrated: that proposal is `proposed` and Abigail `records.json` is empty. None is a record here.
- OQ-002 blocks `requirement-no-required-supplier`. Whether Tirzah or Mahalath may later be optional support is unanswered. `tirzah-semantic-engine` and `mahalath` are not records here.
- OQ-003 blocks `requirement-scrutiny-may-remain-unresolved`. Which stop conditions are product rules, beyond dissonance remaining unresolved, is unanswered. The current convergence, repeated-objection and budget stops are implementation evidence.
- OQ-004 blocks `requirement-reasoning-units-stay-distinct`. Whether a warrant is a bridge, an enthymeme, or a further unit is unanswered. Risk level High. This model does not add a warrant type.

## Reuse

| Class | What |
|---|---|
| Retain | Offline extract of claims, observations, assumptions, bridges, enthymemes and conclusions. `EXCLUDED_SIGNALS` in `src/milcah/metrics.py`. Agreement recorded as provenance. Suppression of `global_coherence` when the scaffold is resolved throughout. Unresolved placement kept visible. |
| Adapt | The default text-hint fallacy load, the rounds stop list, and the optional Hoglah, Mahalath placement, SearxNG, Galeed and Mongo paths. They are implementation evidence. They are not product rules. |
| Create | This product IOMR. The boundary that a score and consensus are not truth. The synthetic fixture below. |
| Unknown | Whether a warrant is an existing unit. Which stop conditions are product rules. Whether Tirzah or Mahalath may be optional later support. Which integrated Abigail intents a scrutiny may inform. |
| Retire | Nothing. |

## Fixture

Specified, and not run. A synthetic three-claim argument with one enthymeme and one competing framework. Both stay visible under the same explanatory cost. One placement stays unresolved. Agreement between two recorded extractors stays provenance. A scaffold in which every node is resolved does not report `global_coherence` as argument quality. Negative controls: treating model agreement as truth, hiding the unresolved placement, and protecting one framework because of its source. No organisational text. No call to Abigail, Tirzah or Mahalath.

## Contribution intents

No contribution intent id was created. Abigail's intent ids are not integrated, so no federation link was added.
