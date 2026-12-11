# M2.7 rerun of the independent waypoint cases

10 December 2026. The cases and expectations are byte-identical to the
independent Opus evaluation (`opus/pr23-frontier-evaluation`,
`evaluation/opus-2026-12-10/waypoint-cases.json`), and that branch is
unchanged.

- **Code under test:** `codex/m2-scrutiny` `387baa2`, which already has W1
  per-transition `coverage` and the W2 split between `direct_conflicts` and
  `defeaters`, plus the advisory qualifiers from this branch (W3).
- **Model:** a fresh headless Claude Code run (Claude Opus 5.5) per prompt,
  with no tools.
- **Pipeline:** the raw replies (`run/reply-*.txt`, `run/raw-*.json`) were
  replayed through the real `consult` and `inspect_transitions`
  (`run/results.json`).
- **Cost:** about $0.66 in total over five calls. Latencies are in
  `run/latency.txt`.

| Case | Original expectation | Result |
| --- | --- | --- |
| M1, support with dissonance | Both visible | **Met.** 1 direct conflict and 2 defeaters on `t`; qualifiers `limited` / `insufficient` |
| M2, gap without contradiction | Gap located; no direct contradiction | **Met.** 0 direct conflicts, 2 defeaters and 3 gaps (in the earlier evaluation, the defeaters were indistinguishable from conflicts) |
| M3, inapplicable ground | Applicability visibly in question | **Met, structured.** `applicability: limited`, scope "accuracy at the minus 40 degrees Celsius …" |
| M4, insufficient ground | Insufficiency distinct from contradiction | **Met.** `sufficiency: insufficient`, with no conflicts and no defeaters |
| M5, two transitions | t2's gap visible; coverage distinguishable | **Met.** Both transitions `addressed`; t2 has a gap and `insufficient`. A deterministic test covers `no-assessment` |

**Remaining.** The overall `stop` reason is still `unresolved_dissonance`
when only defeaters are present (M2, M3, M5). Changing the `consult/2`
stop vocabulary is a contract change, so it is recorded here and not made.

**Qualifiers are advisory.** They appear only when the model supplies one
of the allowed values. Anything else is dropped and read as unknown. They
carry no admission, score or endorsement meaning.
