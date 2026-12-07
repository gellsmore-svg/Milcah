# Milcah — recursive scrutiny of reasoning

7 December 2026. This is the design basis for the product IOMR requested in gellsmore-svg/Milcah#21. Milcah is an independently useful scrutiny engine. Abigail is a possible later consumer of a scrutiny, not a required participant, and this model does not name an Abigail record or a federation link. Tirzah and Mahalath are not participants and are not dependencies.

The candidate was prepared with SCL `af21cc797dc93dc046f793e422248b99ee95f909`, experimental `iomr-evolved` 2.1.0. Issue #21 names that main or a reviewed successor. `origin/main` is that commit. The project was created with `bootstrap_project`. Model id `milcah`, path `knowledge`.

Main was inspected at `031d975e96c38f90317119f05277999ea548bebc`. PR #20 (`iomr/consumer-root` at `e253eeb5e91bf1907daff8dfcd2dc1ba40f9c38e`) stays unmerged. Its scaffold is `iomr-evolved` 2.0.0 at `meta/iomr-model`, with no `model_id`. `proposal-53e2c9967643d57ebf4838b5` is a proposed capture of 40 `capture_source` operations. This branch does not copy those captures, does not overwrite that proposal, and does not merge that PR.

SCL #90 is open and has no comments. On this pin, applying an `ai-inferred` proposal forces `original_basis` to `inferred`, stores basis `derived`, and turns a `proposed` record into `planned`. The change list is the text under review. This tranche does not approve the model and does not commit it, so that rewrite does not run.

The README, philosophy, and `src/milcah/metrics.py` are evidence of behaviour. They are not copied in as a second ontology. No runtime change and no model approval are authorised here.

## Owner purpose

Support inspection and recursive scrutiny of reasoning, including premises, enthymemes, warrants, claims, unresolved dissonance and competing frameworks, without substituting consensus or a coherence score for truth.

The sentence completes the purpose clause in issue #21. It is not a separate confirmation.

## Scrutiny boundary

Milcah inspects reasoning and pressure-tests it recursively. It does not decide that a framework is true, and it does not decide cognitive purpose or pertinence. Consensus and a coherence score are not a finding of truth. Unresolved dissonance stays visible. Competing frameworks receive the same scrutiny. Semantic persistence and meaning differentiation belong to other products. No supplier is required for the scrutiny to be available.

## Visible reasoning

The offline extract types claims, observations, assumptions, bridges, enthymemes and conclusions. An unresolved placement stays a visible outcome. Failure to locate a concept inside a framework is a prompt for investigation. It is not automatically a contradiction. The issue names warrants. The implementation types bridges and enthymemes. This model does not add a warrant type.

## Equal pressure

Every framework pays the same explanatory cost. Popularity, institutional acceptance, confidence and model agreement are excluded from the coherence score (`EXCLUDED_SIGNALS` in `src/milcah/metrics.py`). A competing framework is scrutinised under that same cost. Agreement between models is recorded as provenance. It is not counted as evidence that a claim is true.

## Honest score

The purpose recorded in `docs/philosophy.md` is not to prove truth. On the structural scaffold, when every node is resolved, `global_coherence` is suppressed so a scaffold ratio is not advertised as argument quality (`src/milcah/metrics.py`). A reported score, when one is present, remains a structural measure. It does not settle whether the framework is true.

## Suppliers stay outside

Abigail proposal `proposal-028ef4af4248ea7e0ab80439` is still `proposed`. Its canonical `records.json` is empty, so none of its intent ids is integrated. Those ids are `intent-evolving-understanding`, `intent-differentiate-meaning`, `intent-discover-intentionality`, `intent-continuity`, `intent-preserve-dissonance`, `intent-autonomous-understanding`, `intent-scope-authority`, `intent-visible-accessible-understanding` and `intent-reciprocal-understanding`. None is a record in this model. Tirzah's model id `tirzah-semantic-engine` and Mahalath's model id `mahalath` are not records here. The offline extract path does not call them.

## First fixture

A synthetic three-claim argument with one enthymeme and one competing framework. No organisational text. No call to Abigail, Tirzah or Mahalath. Both frameworks stay visible and receive the same explanatory cost. One placement stays unresolved. Agreement between two recorded extractors is kept as provenance and does not mark a claim true. A scaffold in which every node is resolved does not report `global_coherence` as argument quality. Negative controls: treating model agreement as truth, hiding the unresolved placement, and protecting one framework because of its source.

## Open questions

These stay open.

- Which of the proposed Abigail intent ids, once integrated, may a Milcah scrutiny inform?
- May Tirzah or Mahalath be an optional later support without becoming a required supplier?
- Which stop conditions of a scrutiny round are product rules, beyond the requirement that dissonance may remain unresolved?
- Is a warrant one of the existing bridge or enthymeme types, or a further unit the fixture must show?
