# Milcah independent build evidence

## Model revision for review

- SCL `89a44c2cde2594f5a8036c372a5b6222c925fea1` with `iomr-evolved` 2.1.0.
- Proposal `proposal-2fcadc68b8f220ff1975a940`.
- Canonical base `67ab9b579b58ca991bdcec86e04f6467fec5a4e1ea73cbcffb80270ef0f1d610`.
- Previous proposal revision `ac71ee57438d7c29b2413b7fec3bf474803e1b00810f7caafc943903b446b192`.
- Amended proposal revision `bb70b6c76584343cc9dda332892a2d1917055be301acc908d95693f6a544f05b`.
- SCL `validate_proposal` returned `valid` with zero findings. `validate_model` returned `valid` for the canonical base.

OQ-001 is open. OQ-002 is resolved. OQ-003 is resolved. OQ-004 is resolved. Coverage reports zero local open-question blockers. The collective integration question names the proposed contribution without tying local readiness to future federation. SCL traces all four intent rows in the candidate. The candidate still awaits approval and integration, so the coverage report shows all four rows as pending.

- `intent-equal-pressure` → `outcome-symmetric-scrutiny`
- `intent-honest-score` → `outcome-score-does-not-settle-truth`
- `intent-recursive-scrutiny` via its three refinements
- `intent-visible-reasoning` → `outcome-inspectable-reasoning`

The owner's statements are anchored in [the owner direction](owner-direction-2026-12-07.md). The proposal records directly supported requirements with submitted basis `stated`. Experimental implementation choices below are engineering conclusions. In an SCL preview of this `ai-inferred` proposal, provenance retains the submitted `claimed_basis` and normalises `original_basis` to `inferred`, effective basis to `derived`, and proposed record status to `planned`. The proposal remains pending. Canonical records still contain zero model records.

## Observations

The fixture runs both delivery and verification frameworks through the same single round and four-node expansion budget. It retains one explicit unresolved objection per framework in each case. It exercises a shared premise with a disputed warrant, a differing foundational premise, and a case where missing custody evidence leaves the locus uncertain. Alternative grounds appear as separate groups and joint grounds as a single group. The extractor supplies typed units and the fixture annotates the support relationships and contextual qualifier.

A `bridge` with role and ground-group metadata carried an explicit warrant through the existing ontology. The implicit premise remained a separately tagged `enthymeme` with reconstruction provenance. These controls required no new entity type. The ontology's single-parent edge is a scaffold, so the fixture preserves joint and alternative groups in metadata. The existing extractor and placement engine do not infer those groups from prose.

Adding agreement provenance and a conditional validity assessment leaves the metrics and unresolved conclusion placement unchanged. The all-resolved scaffold suppresses its global coherence score. The round budget stop leaves the objections open. Existing tests exercise repeated objections and no-new-work stops. The fixture supplies annotated disagreement and uses deterministic callbacks. A live model's extraction, scrutiny quality and ability to establish whether the purpose was achieved or evidence was unavailable remain unmeasured.

An Abigail consumer could retain framework and unit IDs, source segment and provenance, groups of supporting unit IDs, objection text and locus, and the stop reason and budget alongside the unresolved status. Treat these results as inspectable evidence for an independent decision about applicability and relevance. The product experiment used no live supplier.

## Verification

- Baseline `PYTHONPATH=src .venv/bin/python -m pytest -q` returned 160 passed, 1 skipped.
- Focused `PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_delivery_scrutiny.py` returned 4 passed.
- Final `PYTHONPATH=src .venv/bin/python -m pytest -q` returned 164 passed, 1 skipped.
- The first PR check found two existing metadata tests that constructed the optional Hoglah client on a runner without that package. The tests now substitute an offline client and assert the metadata on the actual submitted job. The live-worker test remains the one skip.
