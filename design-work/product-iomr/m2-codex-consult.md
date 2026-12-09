# Direct Codex consult/2 check

`PYTHONPATH=src python3 experiments/consult_live.py --provider codex --out /tmp/consult.jsonl`
runs through the caller's existing ChatGPT-authenticated Codex CLI. The four frozen
consult/2 cases were run once on GPT-6.2-Sol. All four passed the pre-existing relation
and bearing checks. The unrelated case returned no detected bearing. In the missing-ground
case the output separately recorded a missing prerequisite and an undermining report.
The consumer retained the original statements and kept the candidate proposed.
The recorded input and output are in `experiments/results/2026-12-09-consult2-codex.jsonl`.

The earlier [Opus trace](../../experiments/results/2026-12-09-consult2-live-fe8d1b3.jsonl)
at `fe8d1b3` contained two completed cases and six provider failures. Only the two completed cases support observations about cognition. The Codex
run uses the same four case descriptions and the precommitted scoring key. The larger
epistemic holdout remains a separate evaluation.

SCL revalidated pending proposal
`673742b083c656ae7cccd884a788fc8c51d031a8092a198c1189ccca8a28a8dc` with zero findings.
The Codex route exercises the existing caller-supplied-provider boundary. The proposal
already covers that boundary and the epistemic distinctions under test.
