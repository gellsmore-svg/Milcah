# Scrutiny of premises

`milcah.scrutiny` is for a disagreement that does not come from what was said, but from what each side takes for granted.
The consumer brings the matter and two to six sides, and its own model does the reasoning. Milcah calls no model here.

```python
from milcah.scrutiny import examine, guide

request = {"matter": "...", "depth": 3, "sides": [
    {"id": "claim", "holder": "...", "claims": "their words"},
    {"id": "objection", "claims": "the answer a model gives from its own training"}]}
asked = guide(request)                      # what to work out, and in what form
first = examine(request, judgement)         # what is wrong, missing or deferred
later = examine(request, more, first)       # another round, by any model, laid over the first
```

An objection is a side. So is the usual answer of a language model, which has premises of its own that were never stated.

## What an examination contains

- **Premises** under every side, each followed down until it rests, repeats another, or is deferred. Each says what it is
  about: what there is, what can be observed or reached, what can be inferred, what a method can establish, what is proved within a formal
  system, what has local support, what coheres across a field or across everything, what matters, or what a word means.
- **Standards**: by what each side judges, what that can and cannot establish, and what happens when it is applied to
  itself and to the others.
- **Distinctions** between things that were run together.
- **Assessments** of logic, assumptions, adequacy, uncertainty and confidence, in words.
- **An outcome**, which may be that it is open, with what would settle it.

## What `examine` refuses

- a conclusion while the premises, standard or reasoning of any side are unexamined;
- a premise called stated without its exact words, or an inferred one put down to somebody as their belief;
- a circle that is not owned up to;
- a score in place of a reason. A measured quantity is evidence, and is allowed;
- a conclusion that rests only on consensus or preference.

It remarks, without refusing, when one side was followed much less far than another. `distinct_sources` counts the different
sources that were named. Several rounds by one model, or by models trained alike, are not independent evidence, and nothing
here counts them as such.

The check shows that the examination was even and what it left out. It does not show that the conclusion is true, that the
premises were well chosen, or that repeated rounds converge on anything.
