"""Read-only cache diagnostics (xagent 0.11.0, D140, D142): how much of each model request's input the
provider's cache supplied, from the agent CLI's own per-request records.

These are observations, never causes. A **low-cache request** is one in which less than half of the
input was read from the cache (LOW_CACHE_SHARE), as the CLI's records report it; a **severely
low-cache** one, less than a tenth (SEVERE_SHARE). Neither is a confirmed cache failure: the records
do not say why little was cached. Next to each request the diagnostics list only facts the records show
(the conversation's first request; the first request after a new message to the agent; the time since
the previous request; a context compaction the CLI recorded; a smaller input than the previous
request's; the images added since the previous request; its place in a run of low-cache requests).

Nothing here changes token accounting: threshold tokens (tokens.py) keep counting every uncached input
token, and no figure here is subtracted from them. Each request's usage is normalised with the same
UsageSemantics as the run's accounting (tokens.normalise). The figures are operational observations,
not a subscription allowance or a cost.

A driver's request reader (Driver.read_requests) returns a READING in one provider-neutral shape:

    {"reader": "<name>/<version>", "source": str, "validated_cli_versions": [...],
     "status": "complete" | "partial" | "unknown", "requests": [REQUEST, ...],
     "unavailable": {field: reason}, "notes": [...]}

    REQUEST = {"seq": int (order in the conversation, from 1), "ref": str, "at": ISO time or None,
               "model": str or None, "turn": str or None, "usage": {the CLI's own counts} or None,
               "preceding_tools": [str] or None, "preceding_images": int or None,
               "preceding_user_input": bool or None, "after_compaction": bool or None,
               "in_run": bool or None}

"usage" holds only the request's integer counts under the CLI's own keys, so that the driver's
UsageSemantics applies to it. "preceding_*" describe what was added to the conversation between the
previous request and this one. None means not observable from this CLI's records (the reason is in
"unavailable"); a summary's image figures are then None too, never 0. in_run None: the reader could
not tell which requests belong to the run, and diagnostics() decides by time.

preceding_tools are the tools whose results the request received (the previous request's calls).
preceding_images counts the image items the CLI recorded in the conversation since the previous
request (agy: media items with an image mime_type on result steps; Codex: input_image items in tool
outputs and messages, D146). That an image was recorded in the history the request was built from is
observed; that the request itself carried it is not: neither CLI records the request it sends. A tool
call that views an image (Codex's view_image, agy's view_file) is a separate fact, an invocation: it
is seen in the CLI's event stream or among preceding_tools, and does not show that an image arrived.

Run start (D146): the run's first request is reported apart from the requests within the run: it is
either the conversation's first request (a new conversation, which no cache of the conversation can
serve) or the first after a pause in which the conversation waited (a continuation, typically after
coordination with Claude), with the length of that pause. Within-run figures leave it out.

Compaction (D144): when a run's request records exceed token_accounting's run figures by exactly one
request recorded immediately before a context compaction the CLI recorded, accounting_check names
that request (explained_by, kind compaction_request). Codex's exec stream leaves such a request out
of the totals it reports (observed on Codex CLI 0.178.0, and still absent from the conversation's
later totals); token_accounting stays as it is, and the difference is reported, not added.

The module is independent of the runner, so that a future DCGG Monitor can reuse it.
"""

from __future__ import annotations

import datetime as _dt
from typing import Any

from . import tokens

SCHEMA = "xagent.cache/1"
LOW_CACHE_SHARE = 0.5
SEVERE_SHARE = 0.1
MAX_LISTED = 20
MAX_TOOLS_LISTED = 10
DEFINITION = ("A low-cache request is a model request in which less than half of the input was read from the "
              "provider's cache (severely low-cache: less than a tenth), as the agent CLI's own records report it. "
              "It is an observation, not a confirmed cache failure, and no cause is attributed: the facts listed "
              "with it are what the records show. Nothing here is subtracted from threshold tokens, and none of "
              "it is a subscription allowance or a cost.")
NO_CAUSE = ("the CLI's records do not say why an input was or was not cached: no request is classified as a cache "
            "failure, and no cause is attributed")
SCOPE = "the agent's own conversation (its native subagents' requests are not read)"
COUNT_KEYS = ("input_total", "input_cached", "input_uncached", "output", "threshold_tokens")


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _time(value: Any) -> _dt.datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = _dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=_dt.timezone.utc)


def share(part: int | None, whole: int | None) -> float | None:
    """part / whole, rounded to four places; None when either is unknown or whole is 0."""
    if part is None or not whole:
        return None
    return round(part / whole, 4)


def figures(usage: dict | None, sem: tokens.UsageSemantics | None) -> dict:
    """A request's input_total, input_cached, input_uncached, output and threshold_tokens, by the
    driver's UsageSemantics; all None when the usage cannot be read or has no cached count (a missing
    cached count is not taken as 0 here, unlike for accounting: it would make the request look
    uncached)."""
    reading = tokens.normalise(usage, sem)
    if not reading or not reading.get("available") or not sem or not sem.cached \
            or _int((usage or {}).get(sem.cached)) is None:
        return {k: None for k in COUNT_KEYS}
    return {"input_total": reading["input_total"], "input_cached": reading["input_cached"],
            "input_uncached": reading["input_uncached"], "output": reading["output"],
            "threshold_tokens": reading["threshold_tokens"]}


def annotate(requests: list[dict], sem: tokens.UsageSemantics | None, run_started: str | None = None,
             run_ended: str | None = None) -> list[dict]:
    """Each request with its figures and what follows from its neighbours: cached_share, low_cache,
    severe, seconds_since_previous, input_change (from the previous request), first_in_conversation,
    first_in_run, low_cache_streak (its place in a run of consecutive low-cache requests) and
    next_cached_share (the following request's, if any). in_run is decided by time where the reader
    left it open: requests at or after run_started (and not after run_ended) belong to the run."""
    start, end = _time(run_started), _time(run_ended)
    rows: list[dict] = []
    previous: dict | None = None
    streak = 0
    seen_run = False
    for request in requests:
        row = {**request, **figures(request.get("usage"), sem)}
        row["cached_share"] = share(row["input_cached"], row["input_total"])
        row["low_cache"] = row["cached_share"] is not None and row["cached_share"] < LOW_CACHE_SHARE
        row["severe"] = row["cached_share"] is not None and row["cached_share"] < SEVERE_SHARE
        at, before = _time(row.get("at")), _time((previous or {}).get("at"))
        row["seconds_since_previous"] = round((at - before).total_seconds(), 1) if at and before else None
        prev_total = (previous or {}).get("input_total")
        row["input_change"] = (row["input_total"] - prev_total
                               if row["input_total"] is not None and prev_total is not None else None)
        row["first_in_conversation"] = previous is None
        if row.get("in_run") is None and start is not None:
            row["in_run"] = bool(at and at >= start and (end is None or at <= end))
        row["first_in_run"] = bool(row.get("in_run")) and not seen_run
        seen_run = seen_run or bool(row.get("in_run"))
        streak = streak + 1 if row["low_cache"] else 0
        row["low_cache_streak"] = streak
        if previous is not None:
            previous["next_cached_share"] = row["cached_share"]
            previous["next_after_compaction"] = row.get("after_compaction")
        row["next_cached_share"] = None
        row["next_after_compaction"] = None
        rows.append(row)
        previous = row
    return rows


def observed_context(row: dict) -> list[str]:
    """The facts the records show next to a request: never a cause."""
    facts = []
    if row.get("first_in_conversation"):
        facts.append("the conversation's first request")
    elif row.get("first_in_run") or row.get("preceding_user_input"):
        facts.append("the first request after a new message to the agent")
    if row.get("seconds_since_previous") is not None and not row.get("first_in_conversation"):
        facts.append(f"{row['seconds_since_previous']:g} s after the previous request")
    if row.get("after_compaction"):
        facts.append("after a context compaction recorded by the CLI")
    if row.get("input_change") is not None and row["input_change"] < 0:
        facts.append(f"input {-row['input_change']:,} tokens smaller than the previous request's")
    if row.get("preceding_images"):
        facts.append(f"{row['preceding_images']} image(s) added since the previous request")
    if row.get("low_cache_streak", 0) > 1:
        facts.append(f"low-cache request {row['low_cache_streak']} in a row")
    if row.get("next_cached_share") is not None:
        facts.append(f"the next request had {row['next_cached_share']:.0%} of its input cached")
    return facts


def summary(rows: list[dict]) -> dict:
    """Totals over requests: the provider-neutral run or conversation summary."""
    known = [r for r in rows if all(_int(r.get(k)) is not None for k in COUNT_KEYS)]
    totals = {k: sum(r[k] for r in known) for k in COUNT_KEYS}
    low = [r for r in known if r.get("low_cache")]
    low_uncached = sum(r["input_uncached"] for r in low)
    first = next((r for r in rows if r.get("first_in_conversation")), None)
    images = [r.get("preceding_images") for r in rows]
    images_known = bool(rows) and all(isinstance(i, int) and not isinstance(i, bool) for i in images)
    return {
        "requests": len(rows),
        "requests_with_usage": len(known),
        **totals,
        # token-weighted: cached input over all input, not an average of per-request shares
        "hit_rate": share(totals["input_cached"], totals["input_total"]),
        "low_cache_requests": len(low),
        "low_cache_input_uncached": low_uncached,
        "low_cache_share_of_uncached": share(low_uncached, totals["input_uncached"]),
        "severe_low_cache_requests": sum(1 for r in low if r.get("severe")),
        "no_cache_requests": sum(1 for r in known if r["input_total"] and not r["input_cached"]),
        "longest_low_cache_streak": max((r.get("low_cache_streak", 0) for r in known), default=0),
        # low-cache requests whose next request had at least half of its input cached again
        "recovered_next_request": sum(1 for r in low if (r.get("next_cached_share") or 0) >= LOW_CACHE_SHARE),
        "largest_input": max((r["input_total"] for r in known), default=None),
        "first_request_of_conversation": ({"included": True, "low_cache": bool(first.get("low_cache"))}
                                          if first is not None else {"included": False}),
        # None when the reader cannot observe images (never 0 for "not observable")
        "images_recorded": sum(images) if images_known else None,
        "requests_after_images": sum(1 for i in images if i) if images_known else None,
    }


def within(rows: list[dict]) -> dict:
    """A short summary of requests within a run: those after the run's first request."""
    s = summary(rows)
    keys = ("requests", "input_total", "input_uncached", "hit_rate", "low_cache_requests",
            "severe_low_cache_requests", "low_cache_input_uncached", "images_recorded", "requests_after_images")
    return {k: s[k] for k in keys}


def run_start(row: dict | None) -> dict | None:
    """The run's first request: a new conversation's first request, or the first after a pause in which
    the conversation waited (a continuation, typically after coordination with Claude)."""
    if row is None:
        return None
    return {"kind": "new_conversation" if row.get("first_in_conversation") else "resumed_conversation",
            "ref": row.get("ref"), "at": row.get("at"),
            "pause_seconds": None if row.get("first_in_conversation") else row.get("seconds_since_previous"),
            "input_total": row.get("input_total"), "input_uncached": row.get("input_uncached"),
            "cached_share": row.get("cached_share"), "low_cache": row.get("low_cache"), "severe": row.get("severe")}


def listed(row: dict) -> dict:
    keys = ("seq", "ref", "at", "model", "input_total", "input_cached", "input_uncached", "output", "cached_share",
            "seconds_since_previous", "input_change", "preceding_images", "after_compaction", "low_cache_streak",
            "next_cached_share")
    out = {k: row.get(k) for k in keys}
    tools = row.get("preceding_tools")
    if isinstance(tools, list) and len(tools) > MAX_TOOLS_LISTED:
        tools = tools[:MAX_TOOLS_LISTED] + [f"(+{len(tools) - MAX_TOOLS_LISTED} more)"]
    out["preceding_tools"] = tools
    out["observed"] = observed_context(row)
    return out


def compaction_explanation(diffs: dict, run_rows: list[dict]) -> dict | None:
    """The run's request that accounts exactly for every difference, if it was recorded immediately
    before a context compaction (D144): the request records exceed the run's figures by its counts."""
    for row in run_rows:
        if not row.get("next_after_compaction"):
            continue
        if all(isinstance(d.get("requests"), int) and isinstance(d.get("token_accounting"), int)
               and d["requests"] - d["token_accounting"] == row.get(k) for k, d in diffs.items()):
            return {"kind": "compaction_request", "seq": row.get("seq"), "ref": row.get("ref"), "at": row.get("at"),
                    **{k: row.get(k) for k in ("input_total", "input_cached", "input_uncached", "output")},
                    "detail": ("the difference is exactly this request, recorded immediately before a context "
                               "compaction the CLI recorded; the CLI's run totals leave it out (D144). "
                               "token_accounting is unchanged and is lower than the request records by these counts")}
    return None


def accounting_check(run: dict, run_figures: dict | None, run_rows: list[dict] | None = None) -> dict:
    """Whether the run's per-request records add up to token_accounting's run figures (they should:
    both come from the same CLI). A mismatch is reported, never corrected; one that a compaction
    request accounts for exactly carries explained_by and is reported separately."""
    if not run_figures or not run_figures.get("available"):
        return {"status": "not_checked", "detail": "this run's token_accounting figures are not available"}
    if not run.get("requests"):
        return {"status": "not_checked", "detail": "no request of this run was found in the CLI's records"}
    keys = ("input_uncached", "input_cached", "output", "threshold_tokens")
    diffs = {k: {"requests": run.get(k), "token_accounting": run_figures.get(k)} for k in keys
             if run_figures.get(k) is not None and run.get(k) != run_figures.get(k)}
    if not diffs:
        return {"status": "match", "detail": "the run's per-request records add up to token_accounting's run figures"}
    explained = compaction_explanation(diffs, run_rows or [])
    if explained:
        return {"status": "mismatch", "differences": diffs, "explained_by": explained,
                "detail": "the run's per-request records exceed token_accounting's run figures by exactly one "
                          "compaction request (D144); token_accounting is unchanged"}
    return {"status": "mismatch", "differences": diffs,
            "detail": "the run's per-request records do not add up to token_accounting's run figures (records may be "
                      "missing, or requests assigned to the wrong run, or the run's figure includes an earlier run "
                      "that recorded no usage); token_accounting is unchanged"}


def unavailable(reason: str, reader: str | None = None, source: str | None = None,
                notes: list[str] | None = None) -> dict:
    return {"schema": SCHEMA, "available": False, "reader": reader, "source": source, "reason": reason,
            "definition": DEFINITION, "notes": list(notes or [])}


def diagnostics(reading: dict | None, sem: tokens.UsageSemantics | None, *, run_started: str | None = None,
                run_ended: str | None = None, run_figures: dict | None = None) -> tuple[dict, list[dict]]:
    """The result's cache_diagnostics, and this run's annotated request rows (for cache_requests.jsonl)."""
    if reading is None:
        return unavailable("this agent's driver has no per-request reader"), []
    if sem is None or not sem.cached:
        return unavailable("this agent's usage semantics name no cached-input count", reading.get("reader"),
                           reading.get("source")), []
    if reading.get("status") == "unknown" or not reading.get("requests"):
        notes = list(reading.get("notes") or [])
        return unavailable("; ".join(notes) or "no model request was found in the CLI's records",
                           reading.get("reader"), reading.get("source"), notes), []
    by_reader = all(r.get("in_run") is not None for r in reading["requests"])
    rows = annotate(reading["requests"], sem, run_started, run_ended)
    run_rows = [r for r in rows if r.get("in_run")]
    run = summary(run_rows)
    notes = list(reading.get("notes") or [])
    if not run_rows:
        notes.append("no request of this run was found in the CLI's records")
    without = sum(1 for r in rows if r["input_total"] is None)
    if without:
        notes.append(f"{without} request(s) of the conversation have no readable input, cached or output count and "
                     "are left out of the totals")
    low_rows = [r for r in run_rows if r["low_cache"]]
    result = {
        "schema": SCHEMA, "available": True, "reader": reading.get("reader"), "source": reading.get("source"),
        "validated_cli_versions": reading.get("validated_cli_versions"), "status": reading.get("status"),
        "granularity": "request", "scope": SCOPE, "low_cache_share": LOW_CACHE_SHARE, "severe_share": SEVERE_SHARE,
        "run_requests": ({"basis": "the reader (the CLI's record of the run's position)"} if by_reader else
                         {"basis": "time", "from": run_started, "to": run_ended}),
        "definition": DEFINITION,
        "run": run, "conversation": summary(rows),
        "run_start": run_start(run_rows[0] if run_rows else None),
        "within_run": within(run_rows[1:]),
        "low_cache_requests": [listed(r) for r in low_rows[:MAX_LISTED]],
        "accounting_check": accounting_check(run, run_figures, run_rows),
        "unavailable": {"cause": NO_CAUSE, **dict(reading.get("unavailable") or {})},
        "notes": notes,
    }
    if len(low_rows) > MAX_LISTED:
        notes.append(f"only the first {MAX_LISTED} low-cache requests are listed; cache_requests.jsonl in the run "
                     "folder has every request of the run")
    return result, run_rows


def alert_context(diag: dict | None, figure: int) -> dict | None:
    """For a usage alert: how much of the conversation's uncached input came from low-cache requests.
    Not subtracted from anything; for Claude's review of the alert."""
    if not diag or not diag.get("available"):
        return None
    conv = diag.get("conversation") or {}
    tokens_low = conv.get("low_cache_input_uncached")
    if tokens_low is None:
        return None
    return {"low_cache_requests": conv.get("low_cache_requests"),
            "severe_low_cache_requests": conv.get("severe_low_cache_requests"),
            "low_cache_input_uncached": tokens_low, "share_of_threshold_tokens": share(tokens_low, figure),
            "hit_rate": conv.get("hit_rate"), "requests": conv.get("requests"), "scope": SCOPE}


def alert_sentence(ctx: dict | None) -> str:
    """One sentence for a usage alert's detail, or "" when there are no cache diagnostics."""
    if not ctx:
        return ""
    share_text = (f" ({ctx['share_of_threshold_tokens']:.1%} of the figure)"
                  if ctx.get("share_of_threshold_tokens") is not None else "")
    hit = f"; token-weighted cache hit rate {ctx['hit_rate']:.1%}" if ctx.get("hit_rate") is not None else ""
    return (f" Cache diagnostics ({ctx['scope']}): {ctx['low_cache_requests']} of {ctx['requests']} requests had less "
            f"than half of their input cached, with {ctx['low_cache_input_uncached']:,} uncached input tokens"
            f"{share_text}{hit}. Consider whether low cache use contributed materially; it is an observation, "
            "not a cause, and is not subtracted.")
