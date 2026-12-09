# Grounded links through the product path — evidence, 9 December 2026

Directive: `BUILD-NEXT.md` M1 tranche, P1 "grounded rational relationships"
(`8192a7e`, routed by `335dbfc`/`2ebb410`), items (1)–(3). This is evidence about
one model on a small synthetic holdout. It is not governed adoption, and it does
not claim the extractor is correct in general.

## What changed in the product (`8b7d897`)

Opt-in grounded extraction (`HoglahExtractor(grounded=True)`) now asks each unit
for a reply-local key, typed directed `depends_on` links (premise / warrant /
evidence), a `reconstructed` flag, the exact `source_quote`, and an
`occurrence` index for repeated quotations. The parser resolves keys to unit ids,
keeps unresolvable links in `unresolved_links`, resolves every quote to exact
segment offsets, marks a repeated quote without an occurrence as `ambiguous`
rather than guessing, and flags a reconstruction that claims a source quote. The
legacy prompt, parser and rule-based `depends_on` are unchanged.

## Holdout and route

`experiments/link_holdout.py`, case-set v1: eight one-paragraph raw texts with
expected structure fixed before any run — alternative-only grounds, joint
grounds, a missing ground, a transitive chain, a repeated verbatim quote, a
homonym, the joint case reordered and rephrased, and an implicit warrant.
The model sees only Milcah's own extraction prompt and the paragraph; the
`expect` block is used only by the scorer afterwards. Units are identified by
anchor phrases in their resolved source quote; reconstructed anchors match only
units marked reconstructed.

| Item | New | Baseline |
|---|---|---|
| Milcah source | `8b7d89727c18dd6c9921f5b70e738368507a4926` | `9a175aae103a462f6d08d9904811d5b54fa9fd8f` (exported with `git archive`) |
| Extraction prompt template sha256 | `1f899662…6905c9` | `5b18c252…819c44` |
| Path | `HoglahExtractor(grounded=True, per_segment=True)`, injected submit; placement not exercised | same |
| Model / route | `claude-opus-5-5`, isolated headless Claude Code CLI 2.1.340 (empty cwd, no tools/MCP/settings), existing login | same |
| Trials | 8 cases × 3 repeats = 24 calls | 24 calls |
| Errors | 0 | 0 |
| Cost (list-price equivalent, no separate charge) | $0.47 | $0.31 |

Raw prompts, raw responses, parsed units and scores for every call:
`experiments/results/2026-12-09-link-holdout-{new-8b7d897,baseline-9a175aa}.jsonl`
and `.summary.json`.

## Results (24 trials each)

| Measure | New | Baseline |
|---|---|---|
| Expected links recovered | **54/54** | 0/54 (prompt never asked for links) |
| Relation type correct, of recovered | 51/54 | — |
| False links between anchored units | **0** | 0 |
| Transitive shortcut (conclusion linked straight to the drill) | 0/3 | — |
| Joint/alternative ground structure | 9/9 | **9/9** |
| Homonym ("courier's identity was verified") left unlinked | 3/3 | 3/3 (no links at all) |
| Implicit warrant reconstructed, marked, and not quoted | 3/3 | 0/3 |
| Repeated quote resolved to the second occurrence | 0/3 (ambiguous 3/3) | 0/3 (no spans) |
| Unchecked digest kept out of the support groups | **0/3** | 3/3 |
| Unverified units / unresolved links | 0 / 0 | 0 / 0 |

Precision is reported only over links whose both ends are anchored units
(54 found, 0 false). The other 37 links in the new output touch units the model
worded itself — reconstructed bridging warrants ("If a drill restores every
file, the backup is usable") and relabelled observations ("The test passed
(second report)"). A manual audit (engineering judgement, not a rubric score)
found none that runs the wrong way or touches the homonym; the only questionable
ones are the missing-ground links below.

## Misses and what they show

1. **Grounds and links have no polarity (schema gap).** In the missing-ground
   case the model reasons correctly: it cites "The digest has not been checked"
   as the reason the release is *not* supported and reconstructs the step the
   argument smuggles in ("treats an unchecked digest as if it were a match").
   But neither `ground_groups` nor `depends_on` can say *undermines*, so the
   citation lands in a support group and a premise/evidence link. The baseline
   passes this check only because it lists less.
2. **Editorialised unit text (fidelity).** In the same case the model rewrote the
   author's conclusion as "The release can proceed. This is not supported: …".
   Extraction should keep the author's claim and put the assessment elsewhere.
3. **Occurrence form not used.** In the repeated-quote case the model clearly
   separates the two reports ("first report" / "second report") and reconstructs
   that the second one refers to the delivered bytes, but it never used the
   `{"quote", "occurrence"}` form. The parser correctly refused to guess; the
   offset stays ambiguous.
4. **Stated rule typed as premise.** All three relation misses label "Release
   needs both a signed receipt and a matching digest" `premise` instead of
   `warrant`. A stated general rule can be read as a major premise; the rubric
   was fixed in advance and the misses stand.
5. **Not reproduced: the earlier "no alternative groups" result.** The Codex run
   (`9a175aa`, gpt-6.2-sol) never produced alternative groups. On Opus the
   baseline prompt already produced correct joint and alternative groups 9/9 on
   these texts, so that gap looks model-specific, not a prompt limitation.

## Limitations

- Eight one-paragraph cases written by the same author as the rubric; one model;
  three repeats. Each text is a single segment, so cross-segment links (which
  per-segment extraction cannot elicit) are untested.
- Anchors decide which unit is which; units the model words very differently are
  "unanchored" and fall outside the precision figure.
- Placement is not exercised. Evidence-kind distinctions (observation /
  testimony / popularity) are covered by the scrutiny runs, not here.

## Proposed next steps

1. Add polarity (`supports` / `undermines`) to ground groups and links, and keep
   assessment out of unit text; re-run this holdout.
2. Make the occurrence form harder to skip (for example, number repeated
   sentences in the prompt), re-run the repeated-quote case.
3. The consumer contract for Abigail and Keturah (P1 item 4), built on these
   unit records.
4. Amend the SCL proposal (`bb70b6c…`) with this evidence through the service.
