"""Scrutiny of what two or more positions take for granted, each held to the same standard as the others.

A disagreement is often not about what was said. It is about what each side assumes there is, what can be known of it, and
what would count as showing it. This contract has the premises of every side set out, the ones under those followed down, and
the standard of whoever raises the objection examined as closely as the claim that it is raised against.

The consumer brings the matter and the sides, and its own model does the reasoning. Milcah says what such an examination has
to contain (:func:`guide`), and checks what comes back (:func:`examine`). It can be carried on over several rounds, by
different models. The check is deterministic. It shows that the examination was made evenly and says what it left out. It
does not show that the conclusion is true.

What is refused, whoever is right:

- a side whose premises, standard or reasoning were not looked at;
- a premise called stated without the words that state it, and an inferred one that is put down to anybody as their belief;
- a premise that supports itself by way of others, unless that is said openly;
- a number in place of a reason, and a claim to be finished while branches are open;
- a conclusion that rests only on how many hold it, or on somebody's wish.
"""

from __future__ import annotations

import re

from milcah.consult import request_digest

CONTRACT = "milcah.scrutiny/1"
# What a premise is about. Taking one of these for another is among the commonest hidden steps.
ABOUT = {
    "existence": "what there is, or what sort of thing something is",
    "access": "what can be observed or reached at all, and by whom",
    "inference": "what may be concluded from something else",
    "method": "what a way of enquiring can establish, and what it cannot",
    "proof": "what follows within a formal system, given its axioms",
    "local support": "what has been observed to hold in some cases or conditions",
    "regional coherence": "what fits together across one field or body of thought",
    "global coherence": "what fits together across everything that is understood so far",
    "worth": "what is good, matters, or ought to be",
    "words": "what an expression means here",
}
ENDS = ("examined further", "rests here", "deferred", "repeats")
OUTCOMES = {
    "distinguished": "the sides were speaking of different things, and both may stand",
    "reconciled": "a fuller account holds what each side had right",
    "one side better supported": "on what was examined, and open to revision",
    "both undermined": "neither stands as it was put",
    "open": "it is not settled, and what remains is said",
}
SUPPORT = ("argument", "observation", "proof", "testimony", "coherence", "consensus", "preference")
NOT_ENOUGH = {"consensus", "preference"}  # they may be reported, and by themselves settle nothing
VECTOR = {
    "logic": "whether the steps follow, naming any fallacy and where it is",
    "assumptions": "how far what it assumes was brought into the open",
    "adequacy": "whether the reasons bear the weight put on them",
    "uncertainty": "what is not known, and what that affects",
    "confidence": "how firmly the conclusion can be held, and why no more and no less",
}
MAX_SIDES, MAX_PREMISES, MAX_DEPTH, MAX_TEXT = 6, 60, 6, 2000
_NUMBER = re.compile(r"^\W*(about |around |roughly |approximately )?[-+]?\d+([.,]\d+)?\s*(/\s*\d+|%|percent|out of \d+)?\W*$", re.IGNORECASE)
# A measured quantity is evidence and may be told. A number that stands for how sure or how good is made up.
_SURE = r"(sure|certain|confiden\w*|likel\w*|probab\w*|score\w*|rating)"
_SCORE = re.compile(rf"\d\s*(%|percent)?\s*{_SURE}\b|\b{_SURE}\W+(\w+\W+){{0,3}}?(0?\.\d+|\d+\s*(%|percent|/\s*\d+))|\b\d+\s*/\s*(5|10|100)\b", re.IGNORECASE)
PARTS = ("premises", "standards", "distinctions", "assessments")


def _words(value) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= MAX_TEXT and not _NUMBER.match(value)


def check_request(request) -> list[str]:
    """What is wrong with a request, as a list. Nothing is raised."""
    if not isinstance(request, dict):
        return ["The request must be an object."]
    errors = []
    if not _words(request.get("matter")):
        errors.append("matter must say in words what does not fit together.")
    sides = request.get("sides")
    if not isinstance(sides, list) or not 2 <= len(sides) <= MAX_SIDES:
        return [*errors, f"sides must be a list of 2 to {MAX_SIDES}. An objection is a side, and so is the answer a model gives from its own training."]
    seen = set()
    for number, side in enumerate(sides):
        if not isinstance(side, dict) or not isinstance(side.get("id"), str) or not side["id"] or side["id"] in seen:
            errors.append(f"sides[{number}] needs an id of its own.")
            continue
        seen.add(side["id"])
        if not _words(side.get("claims")):
            errors.append(f"{side['id']}: claims must say what this side holds, in its own words where there are any.")
        if side.get("holder") is not None and not _words(side["holder"]):
            errors.append(f"{side['id']}: holder names whose position it is, or is left out.")
    if type(depth := request.get("depth", 3)) is not int or not 1 <= depth <= MAX_DEPTH:
        errors.append(f"depth must be 1 to {MAX_DEPTH}.")
    return errors


def guide(request: dict, earlier: dict | None = None) -> dict:
    """What the examination of this matter has to contain, for the model that is to make it."""
    if errors := check_request(request):
        raise ValueError(" ".join(errors))
    held = examine(request, {}, earlier) if earlier else None
    return {
        "contract": CONTRACT, "request_digest": request_digest(request),
        "do": [
            "Set out what each side has to assume for its claim to hold, the side of whoever objects included. Look for what is unsaid.",
            "A premise is stated only if you can quote it from that side's claims. Any other is inferred. Say how sure you are that the claim needs it, "
            "and never that somebody believes it.",
            "Ask of each premise what it rests on in turn, until it rests on nothing further, repeats another, or is worth leaving for later. Say which and why.",
            "Name the standard by which each side judges, what that standard can and cannot establish, and what happens when it is applied to itself and to the others.",
            "Tell apart whatever was run together. That something was not observed, for one, is not that it cannot be, nor that it is not there.",
            "Judge the reasoning of every side by the same measures, in words. Give no scores.",
            "Then say how it comes out. If it stays open, say what would settle it.",
        ],
        "about": ABOUT, "ends": ENDS, "outcomes": OUTCOMES, "support": SUPPORT, "measures": VECTOR,
        "depth": request.get("depth", 3),
        "form": {
            "premises": [{"id": "p1", "under": "a side's id, or a premise's id", "says": "…", "about": "one of about", "basis": "stated | inferred", "quote": "for stated",
                          "how_sure": "for inferred: how sure it is that this is needed, and why", "otherwise": "what follows if it is not so",
                          "end": "one of ends", "because": "why it ends so, or what was found", "repeats": "a premise's id", "reopen_when": "for deferred"}],
            "standards": [{"side": "…", "standard": "…", "establishes": "…", "cannot": "…", "on_itself": "…", "on_the_others": "…"}],
            "distinctions": [{"between": ["…", "…"], "why": "…", "run_together_in": "a side's id, or left out"}],
            "assessments": [{"side": "…", **{name: "…" for name in VECTOR}}],
            "outcome": {"state": "one of outcomes", "account": "…", "support": [{"by": "one of support", "what": "…", "source": "where it comes from"}],
                        "remains": "what is open", "would_settle": "what would settle it"}},
        **({"so_far": held["judgement"], "still_to_do": held["missing"], "deferred": held["deferred"]} if held else {}),
    }


def _merge(earlier: dict | None, judgement: dict) -> dict:
    """An earlier round with this one laid over it. A row that is given again replaces the earlier row."""
    before, names = (earlier or {}).get("judgement") or {}, {"premises": "id", "standards": "side", "assessments": "side"}
    found = {}
    for part in PARTS:
        rows = {}
        for number, row in enumerate([*(before.get(part) or []), *(judgement.get(part) or [])]):
            key = row.get(names[part]) if part in names and isinstance(row, dict) else str(row.get("between")) if isinstance(row, dict) else number
            rows[str(key)] = row
        found[part] = list(rows.values())
    outcome = judgement.get("outcome") or before.get("outcome")
    return {**found, **({"outcome": outcome} if outcome else {})}


def _premises(rows, sides, depth) -> tuple[list[str], dict[str, tuple[str, int]]]:
    """Problems with the premises, and for each sound one the side that it is under and how deep."""
    errors, known = [], {row["id"]: row for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)}
    children = {row.get("under") for row in known.values()}
    placed: dict[str, tuple[str, int]] = {}
    if len(known) != len(rows):
        errors.append("Every premise needs an id.")
    if len(rows) > MAX_PREMISES:
        errors.append(f"At most {MAX_PREMISES} premises. Leave the least consequential for later.")
    if clash := set(known) & set(sides):
        errors.append(f"A premise cannot have the id of a side: {', '.join(sorted(clash))}.")
    for name, row in known.items():
        wrong, at, way = [], row.get("under"), [name]
        while at in known and at not in way:
            way.append(at)
            at = known[at].get("under")
        if at in way:
            wrong.append("it supports itself by way of others. End one of them with 'repeats' and say so")
        elif at not in sides:
            wrong.append("under must name a side, or a premise that leads to one")
        elif len(way) > depth:
            wrong.append(f"it is deeper than {depth}. Defer it")
        if not _words(row.get("says")):
            wrong.append("says must state it in words")
        if row.get("about") not in ABOUT:
            wrong.append("about must be one of: " + ", ".join(ABOUT))
        if row.get("held_by") or row.get("believed_by"):
            wrong.append("a premise is never put down to anybody as their belief")
        if row.get("basis") == "stated":
            if at in sides and (not _words(row.get("quote")) or row["quote"] not in sides[at]["claims"]):
                wrong.append("a stated premise needs its exact words from that side's claims. Otherwise it is inferred")
        elif row.get("basis") != "inferred":
            wrong.append("basis must be stated or inferred")
        elif not _words(row.get("how_sure")):
            wrong.append("an inferred premise needs how_sure, in words")
        if not _words(row.get("otherwise")):
            wrong.append("otherwise must say what follows if it is not so")
        end = row.get("end")
        if end not in ENDS:
            wrong.append("end must be one of: " + ", ".join(ENDS))
        elif end == "examined further" and name not in children:
            wrong.append("it is said to be examined further, and nothing is under it")
        elif end != "examined further" and not _words(row.get("because")):
            wrong.append("say why it ends here")
        elif end == "deferred" and not _words(row.get("reopen_when")):
            wrong.append("a deferred premise needs reopen_when")
        elif end == "repeats" and (row.get("repeats") not in known or row["repeats"] == name):
            wrong.append("repeats must name the other premise")
        errors += [f"{name}: {text}." for text in wrong]
        if not wrong:
            placed[name] = (at, len(way))
    return errors, placed


def _rows(rows, sides, wanted, what) -> tuple[list[str], set[str]]:
    errors, done = [], set()
    for row in rows:
        side = row.get("side") if isinstance(row, dict) else None
        if side not in sides:
            errors.append(f"Each row of {what} names a side.")
            continue
        lacking = [name for name in wanted if not _words(row.get(name)) or _SCORE.search(row[name])]
        if lacking:
            errors.append(f"{what} of {side}: {', '.join(lacking)} must be said in words, without scores.")
        else:
            done.add(side)
    return errors, done


def _outcome(outcome, missing, deferred) -> list[str]:
    if not isinstance(outcome, dict) or outcome.get("state") not in OUTCOMES:
        return ["outcome.state must be one of: " + ", ".join(OUTCOMES) + "."]
    errors, state = [], outcome["state"]
    if not _words(outcome.get("account")) or _SCORE.search(outcome["account"]):
        errors.append("outcome.account must say in words, without scores, how it comes out.")
    support = outcome.get("support") or []
    if not isinstance(support, list) or any(not isinstance(row, dict) or row.get("by") not in SUPPORT or not _words(row.get("what")) for row in support):
        return [*errors, "Each support says by which of these: " + ", ".join(SUPPORT) + ", and what."]
    if state != "open" and not {row["by"] for row in support} - NOT_ENOUGH:
        errors.append("A conclusion needs support other than how many hold it or what somebody would prefer.")
    if state != "open" and missing:
        errors.append("It cannot be concluded while a side has not been examined. Say 'open'.")
    if (state == "open" or deferred) and not _words(outcome.get("remains")):
        errors.append("remains must say what is still open.")
    if state == "open" and not _words(outcome.get("would_settle")):
        errors.append("would_settle must say what would settle it.")
    return errors


def examine(request: dict, judgement: dict, earlier: dict | None = None) -> dict:
    """Check one round of an examination, laid over what earlier rounds found.

    ``problems`` has to be put right first. ``missing`` is what no round has done yet, and is no fault in this one. It is
    ``finished`` when nothing is missing and an outcome is given. That it is finished is not that it is settled.
    """
    if errors := check_request(request):
        raise ValueError(" ".join(errors))
    digest = request_digest(request)
    if earlier and earlier.get("request_digest") != digest:
        raise ValueError("The earlier rounds were about another matter, or the sides have been worded anew. Begin again and cite them.")
    if not isinstance(judgement, dict) or set(judgement) - {*PARTS, "outcome"} or any(not isinstance(judgement.get(part) or [], list) for part in PARTS):
        return {"contract": CONTRACT, "request_digest": digest, "accepted": False, "problems": ["Give premises, standards, distinctions and assessments as lists, and an outcome."],
                "missing": [], "deferred": [], "finished": False, "judgement": (earlier or {}).get("judgement") or {}}
    sides = {side["id"]: side for side in request["sides"]}
    whole = _merge(earlier, judgement)
    problems, placed = _premises(whole["premises"], sides, request.get("depth", 3))
    wrong, standards = _rows(whole["standards"], sides, ("standard", "establishes", "cannot", "on_itself", "on_the_others"), "standards")
    problems += wrong
    wrong, assessed = _rows(whole["assessments"], sides, tuple(VECTOR), "assessments")
    problems += wrong
    for row in whole["distinctions"]:
        if not isinstance(row, dict) or not isinstance(row.get("between"), list) or len(row["between"]) != 2 or not all(map(_words, row["between"])) or not _words(row.get("why")):
            problems.append("A distinction is between two things, and says why.")
        elif row.get("run_together_in") is not None and row["run_together_in"] not in sides:
            problems.append("run_together_in names a side.")
    coverage = {name: {"premises": sum(side == name for side, _ in placed.values()), "deepest": max((deep for side, deep in placed.values() if side == name), default=0),
                       "standard": name in standards, "assessed": name in assessed} for name in sides}
    missing = [f"{name}: {what}" for name, row in coverage.items() for what, there in (
        ("what it takes for granted", row["premises"]), ("the standard it judges by", row["standard"]), ("how sound its reasoning is", row["assessed"])) if not there]
    deferred = [{"premise": row["id"], "says": row["says"], "reopen_when": row["reopen_when"]} for row in whole["premises"] if isinstance(row, dict) and row.get("id") in placed and row["end"] == "deferred"]
    if "outcome" in whole:
        problems += _outcome(whole["outcome"], missing, deferred)
    deepest = [row["deepest"] for row in coverage.values()]
    notes = []
    if max(deepest) - min(deepest) > 1 and not missing:
        least = [name for name, row in coverage.items() if row["deepest"] == min(deepest)]
        notes.append(f"What lies under {', '.join(least)} was followed less far than under the others. Say why, or go further.")
    support = whole["outcome"].get("support") if isinstance(whole.get("outcome"), dict) else None
    sources = {str(row["source"]) for row in support or [] if isinstance(row, dict) and row.get("source")} if isinstance(support, list) else ()
    return {
        "contract": CONTRACT, "request_digest": digest, "accepted": not problems, "problems": problems, "missing": missing, "deferred": deferred,
        "finished": not problems and not missing and "outcome" in whole, "coverage": coverage, "notes": notes,
        "distinct_sources": len(sources), "rounds": (earlier or {}).get("rounds", 0) + (not problems),
        "judgement": (earlier or {}).get("judgement") or {} if problems else whole,
        "standing": "an even examination of what was brought to it. It shows neither truth nor that anybody believes a premise",
    }
