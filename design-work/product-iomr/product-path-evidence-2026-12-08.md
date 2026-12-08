# Product extraction and placement evidence

The trial invokes Milcah's actual per-segment LLM extraction and placement,
using its injected submit seam. The model is gpt-6.2-sol at medium reasoning
via Codex CLI with the existing ChatGPT login. Each of the two runs records
four exact prompts and raw responses. The second input reorders and rephrases
the evidence. The scorer runs offline on persisted parsed units.

The baseline preserved typed conclusions and source segments but emitted no
explicit support links. It classified the reported, unwitnessed pass
differently after reordering. The opt-in grounded path retains source roles,
explicit versus reconstructed warrants, and verbatim groups of joint or
alternative evidence. Unmatched quotes remain unverified. Both live grounded
cases retained typed conclusions, explicit and reconstructed warrants,
testimony and popularity roles, and joint grounds. Neither returned
alternative support groups or explicit dependency links. The parser fixture
shows groups can be represented, without claiming the frontier run elicited
them. Exact segment and verbatim evidence are available; repeated quotes
still need disambiguating offsets or references for cross-product use.

Direct recorded observation, testimony and popularity remain distinct inputs.
The fixture preserves the report's own reliability caveat. Treating competent
examiner testimony as evidence conditional on reliability remains a policy
decision for the owner. Milcah's output reports evidence and placement, not
governed adoption.

```sh
PYTHONPATH=src python experiments/product_path_trial.py --model gpt-6.2-sol \
  --grounded /tmp/product-path.json
python experiments/score_product_path.py /tmp/product-path.json
python -m pytest -q
```

Model proposal revision
`bb70b6c76584343cc9dda332892a2d1917055be301acc908d95693f6a544f05b`
validated with zero findings on SCL main 43cc349. Approval remains pending.
