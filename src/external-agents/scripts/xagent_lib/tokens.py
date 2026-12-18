"""Provider-neutral token accounting (H3, xagent 0.9.0).

One threshold metric for every provider:

    threshold_tokens = uncached input tokens + output tokens

Cached input (cache reads) is left out: it is the conversation's history read again from the
provider's cache, which grows with every turn of a long conversation and made the old figure
(input + output, cached input included for Codex but not for agy) neither comparable between
providers nor a measure of new work. Output includes reasoning ("thinking") tokens; they are added
only where a provider reports them outside its output figure.

Each driver declares how its CLI reports usage (UsageSemantics); normalise() turns a usage
object into the same fields for every provider, keeping the CLI's original object unchanged in the
record. threshold_tokens is an operational alert metric for runaway, looping or unexpectedly heavy
work. It is not a financial cost and not the consumption of a subscription quota: providers meter
those in their own ways, which xagent cannot see.

Native subagents (xagent 0.10.0): neither CLI's own figures include the native subagents an agent
starts (Codex: spawned threads; agy: invoke_subagent children). Their usage is read from the CLI's
records after each run (readers/), normalised with the same semantics, and kept apart: "run" and
"conversation" stay the agent's own (parent) figures, "subagents" holds each descendant's figures,
and "combined" adds them. The thresholds apply to the combined conversation figure. When a
descendant's usage could not be read, combined is a lower bound (complete False).
"""

from __future__ import annotations

from dataclasses import dataclass

TOKENS_SCHEMA = "xagent.tokens/2"
METRIC = ("threshold_tokens = uncached input + output tokens (cached input excluded; reasoning counted once): "
          "an operational alert metric, not a financial cost or subscription quota consumption")


@dataclass(frozen=True)
class UsageSemantics:
    """How an agent CLI's usage object is to be read.

    input, output: keys of the input and output counts. input_includes_cached: whether the
    input count already contains the cached part (cached is then subtracted from it) or excludes
    it (it is then added to the total, never subtracted again). cache_write: tokens written to the
    cache, part of the uncached input. reasoning_in_output: whether the reasoning count is part of
    the output count (True), separate from it (False), or unknown (None: counted in addition, so
    that the metric errs on the high side). basis: where these semantics come from.
    """
    input: str
    output: str
    input_includes_cached: bool
    cached: str | None = None
    cache_write: str | None = None
    reasoning: str | None = None
    reasoning_in_output: bool | None = None
    total: str | None = None
    basis: str = ""

    def describe(self) -> dict:
        return {"input": self.input, "output": self.output, "cached": self.cached,
                "input_includes_cached": self.input_includes_cached, "cache_write": self.cache_write,
                "reasoning": self.reasoning, "reasoning_in_output": self.reasoning_in_output,
                "provider_total": self.total, "basis": self.basis}


def _count(usage: dict, key: str | None) -> int | None:
    if not key:
        return None
    value = usage.get(key)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def normalise(usage: dict | None, sem: UsageSemantics | None) -> dict | None:
    """The provider-neutral reading of a usage object, or None when there is none to read.

    Returns {available, input_total, input_uncached, input_cached, cache_write, output, reasoning,
    reasoning_in_output, processed_total, threshold_tokens, notes}. available is False (and the
    counts None) when the input or output count is missing or negative; notes say what was assumed.
    """
    if not isinstance(usage, dict) or sem is None:
        return None
    notes: list[str] = []
    inp, out = _count(usage, sem.input), _count(usage, sem.output)
    if inp is None or out is None or inp < 0 or out < 0:
        return {"available": False, "input_total": None, "input_uncached": None, "input_cached": None,
                "cache_write": None, "output": None, "reasoning": None, "reasoning_in_output": None,
                "processed_total": None, "threshold_tokens": None,
                "notes": [f"the usage object has no valid {sem.input!r} and {sem.output!r} counts"]}
    cached = _count(usage, sem.cached)
    if sem.cached and cached is None:
        notes.append(f"no {sem.cached!r} count: cached input taken as 0")
    cached = max(cached or 0, 0)
    if sem.input_includes_cached:
        if cached > inp:
            notes.append(f"cached input ({cached}) exceeds input ({inp}), contrary to the provider's semantics: "
                         "the input counted as uncached")
            uncached, total_in, cached = inp, inp, 0
        else:
            uncached, total_in = inp - cached, inp
    else:
        uncached, total_in = inp, inp + cached
    reasoning = _count(usage, sem.reasoning)
    in_output = sem.reasoning_in_output if reasoning is not None else None
    separate = 0
    if reasoning is not None and reasoning > 0:
        if in_output is None:
            notes.append("whether reasoning tokens are part of the output count is unknown: added to it")
            separate = reasoning
        elif in_output and reasoning > out:
            notes.append(f"reasoning ({reasoning}) exceeds output ({out}), so it cannot be part of it here: "
                         "added to it")
            in_output, separate = False, reasoning
        elif not in_output:
            separate = reasoning
    out_total = out + separate
    provider_total = _count(usage, sem.total)
    if provider_total is not None and provider_total != total_in + out_total \
            and provider_total != inp + out:
        notes.append(f"the CLI's own total ({provider_total}) matches neither input + output nor the "
                     "processed total; kept in the original usage object")
    return {"available": True, "input_total": total_in, "input_uncached": uncached, "input_cached": cached,
            "cache_write": _count(usage, sem.cache_write), "output": out, "reasoning": reasoning,
            "reasoning_in_output": in_output, "processed_total": total_in + out_total,
            "threshold_tokens": uncached + out_total, "notes": notes}


FIGURES = ("input_total", "input_uncached", "input_cached", "cache_write", "output", "reasoning",
           "processed_total", "threshold_tokens")
# Counts a provider may not report at all: their sum leaves out readings without them.
OPTIONAL_FIGURES = {"cache_write", "reasoning"}


def add(first: dict | None, second: dict | None) -> dict | None:
    """The sum of two normalised readings (None unless both are available): used when an agent
    CLI's conversation totals go down, so that its new count is taken to start again from zero."""
    if not (first and second and first.get("available") and second.get("available")):
        return None
    out = {k: (None if first.get(k) is None or second.get(k) is None else first[k] + second[k]) for k in FIGURES}
    return {"available": True, **out, "reasoning_in_output": second.get("reasoning_in_output"), "notes": []}


def total(readings: list[dict]) -> dict:
    """The sum of available normalised readings (all zero for none). An optional count (cache
    writes, reasoning) is the sum of the readings that report it, None when none does."""
    readings = [r for r in readings if r and r.get("available")]
    out: dict = {"available": True}
    for k in FIGURES:
        known = [r[k] for r in readings if r.get(k) is not None]
        out[k] = sum(known) if known else (None if k in OPTIONAL_FIGURES else 0)
    return out


def difference(now: dict, before: dict) -> dict:
    """now minus before, count by count (None where either lacks the count)."""
    out: dict = {"available": True}
    for k in FIGURES:
        out[k] = None if now.get(k) is None or before.get(k) is None else now[k] - before[k]
    return out


SUBAGENT_FIELDS = ("id", "parent_id", "depth", "kind", "name", "name_basis", "type", "model", "models",
                   "model_requested", "effort", "agent_path", "thread_source", "edge_status", "cli_version", "ref",
                   "usage_status", "usage_basis", "requests", "duplicate_records", "included_in_parent",
                   "provider_tokens_used", "notes")


def subagent_accounting(sem: UsageSemantics, reading: dict, previous: dict | None, continued: bool) -> dict:
    """Each native subagent's figures, their sums for the run and the conversation, and the reading's
    status (readers/__init__.py).

    reading: a reader's result. previous: the conversation's last recorded subagent figures
    ({"run_id", "children": {id: cumulative usage object}}, storage.conversation_subagents) or None.
    A subagent's usage is cumulative over its own conversation, so its share of this run is its
    figure now minus its figure after the previous run (all of it if it is new). Subagents whose usage
    the CLI already counts in the parent's figures (included_in_parent) are listed, not added.
    """
    notes = list(reading.get("notes") or [])
    before_map = (previous or {}).get("children") or {}
    unrecorded = continued and previous is None
    children, run_parts, conversation_parts = [], [], []
    for child in reading.get("children") or []:
        entry = {k: child[k] for k in SUBAGENT_FIELDS if k in child}
        entry["usage"] = child.get("usage")   # the CLI's own figures, cumulative over the subagent's conversation
        now = normalise(child.get("usage"), sem)
        entry["cumulative"] = now if now and now["available"] else None
        entry["run"], entry["run_basis"] = None, None
        if entry["cumulative"] is not None:
            before = normalise(before_map.get(child.get("id")), sem) if child.get("id") in before_map else None
            if before and before["available"] and now["threshold_tokens"] >= before["threshold_tokens"]:
                entry["run"] = difference(now, before)
                entry["run_basis"] = f"its figure now minus its figure after run {previous['run_id']}"
            elif before and before["available"]:
                entry["run"], entry["run_basis"] = now, "all of it: its figure went down since the last reading"
            else:
                entry["run"] = now
                entry["run_basis"] = ("all of it: first read in this run, so it may include work done in earlier "
                                      "runs of the conversation (they recorded no subagents)" if unrecorded
                                      else "all of it: started in this run")
            if not child.get("included_in_parent"):
                run_parts.append(entry["run"])
                conversation_parts.append(now)
        children.append(entry)
    if unrecorded and children:
        notes.append("earlier runs of this conversation recorded no subagent figures (xagent before 0.10.0, or the "
                     "records could not be read then): this run's subagent share may include earlier work")
    counted = [c for c in children if not c.get("included_in_parent")]
    return {"reader": reading.get("reader"), "validated_cli_versions": reading.get("validated_cli_versions"),
            "status": reading.get("status"), "count": len(children),
            "counted": sum(1 for c in counted if c["cumulative"] is not None),
            "unknown_usage": sum(1 for c in counted if c["cumulative"] is None),
            "children_in_provider_totals": reading.get("children_in_provider_totals"),
            "previous_run_id": (previous or {}).get("run_id"),
            "run": total(run_parts), "conversation": total(conversation_parts),
            "children": children, "notes": notes}


def combine(parent_run: dict | None, parent_conversation: dict | None, subagents: dict | None,
            conversation_id: str | None) -> dict:
    """The agent's own figures plus its native subagents': what the thresholds apply to."""
    if subagents is not None:
        status = subagents.get("status") or "unknown"
    else:
        status = "not_read"
    children_known = status in ("none", "complete")

    def one(parent: dict | None, part: str) -> dict | None:
        if not parent or not parent.get("available"):
            return None
        added = (subagents or {}).get(part) or total([])
        figures = total([parent, added])
        return {**figures, "parent_threshold_tokens": parent["threshold_tokens"],
                "subagent_threshold_tokens": added["threshold_tokens"]}

    run = one(parent_run, "run")
    conversation = one(parent_conversation, "conversation")
    if run is not None:
        run["complete"] = children_known
    if conversation is not None:
        conversation["complete"] = bool(parent_conversation.get("complete")) and children_known
    notes = []
    if status in ("partial", "unknown"):
        notes.append(f"the subagent reading is {status}: the combined figures are lower bounds")
    elif status == "not_read" and conversation_id:
        notes.append("the native subagents' records were not read: the combined figures are the agent's own")
    return {"run": run, "conversation": conversation, "subagent_status": status,
            "lower_bound": not children_known or (conversation is not None and not conversation["complete"]),
            "notes": notes}


def accounting(sem: UsageSemantics | None, *, run_id: str, usage: dict | None, conversation_usage: dict | None,
               usage_scope: str, continued: bool, previous: dict | None, alert: dict, limit: dict | None = None,
               subagent_reading: dict | None = None, previous_subagents: dict | None = None,
               conversation_id: str | None = None, gate: dict | None = None) -> dict:
    """The result's token_accounting: this run's figures and the conversation's, the agent's own
    (run, conversation), its native subagents' (subagents) and both together (combined).

    usage is the run's own usage as the runner determined it (for a continuation, the CLI's
    conversation totals minus those after the previous run; None when unknown); conversation_usage
    the CLI's cumulative totals; previous the conversation's last recorded totals
    ({"run_id", "usage", "unreported_runs"}, storage.conversation_totals) or None. alert and limit:
    the review and approval thresholds in force, {"tokens", "source"[, "set_in_run"]}.
    subagent_reading: the driver's reading of the conversation's native subagents (None: not read);
    previous_subagents: their figures after the conversation's previous run (subagent_accounting).
    gate: the usage check made before the run (a continuation's), recorded as it was.
    """
    notes: list[str] = []
    base = {"schema": TOKENS_SCHEMA, "metric": METRIC, "alert": alert, "limit": limit, "gate": gate}
    if sem is None:
        return {**base, "semantics": None, "run": None, "run_basis": "unavailable", "conversation": None,
                "subagents": None, "combined": None,
                "notes": ["this agent's driver declares no usage semantics: usage is recorded as reported, "
                          "without threshold tokens"]}
    run = normalise(usage, sem)
    if run is None or not run["available"]:
        run_basis = "unavailable"
        notes.append("this run's own usage is unknown" + (": " + "; ".join(run["notes"]) if run else ""))
    else:
        run_basis = "difference" if usage_scope == "conversation" and continued else "reported"
    conversation = None
    if usage_scope == "conversation":
        now = normalise(conversation_usage, sem)
        before = normalise((previous or {}).get("usage"), sem) if continued else None
        if now and now["available"]:
            if before and before["available"] and now["threshold_tokens"] < before["threshold_tokens"]:
                conversation = {**add(before, now), "complete": True,
                                "basis": f"restarted: the totals after run {previous['run_id']} plus the CLI's new totals"}
                notes.append("the agent CLI's conversation totals went down: taken to restart from zero, so its new "
                             "totals are added to the earlier ones (this may overcount)")
            else:
                conversation = {**now, "complete": True, "basis": "agent CLI totals"}
        elif before and before["available"]:
            conversation = {**before, "complete": False, "basis": f"last known, after run {previous['run_id']}",
                            "unreported_runs": list(previous.get("unreported_runs") or []) + [run_id]}
            notes.append("this run reported no usage: the conversation's figure is the last known one, without "
                         "this run's tokens; the agent CLI's next totals for the conversation will include them")
        else:
            notes.append("no usage is known for this conversation")
    else:
        conversation = ({**run, "complete": not continued, "basis": "this run (the CLI reports usage per run)"}
                        if run and run["available"] and not continued else None)
        if continued:
            notes.append("this agent CLI reports usage per run: the conversation's figure is not kept")
    subagents = (subagent_accounting(sem, subagent_reading, previous_subagents, continued)
                 if subagent_reading is not None else None)
    combined = combine(run if run and run["available"] else None, conversation, subagents, conversation_id)
    return {**base, "semantics": sem.describe(), "run": run, "run_basis": run_basis,
            "conversation": conversation, "subagents": subagents, "combined": combined, "notes": notes}
