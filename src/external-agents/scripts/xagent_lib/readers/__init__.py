"""Read-only, version-aware readers of the agent CLIs' own records of native subagents (H3, xagent
0.10.0): which descendants a conversation started, how they are related, their models and their token
usage. Kept independent of the runner so that a future DCGG Monitor can reuse them.

A reader starts from one conversation that xagent's own records tie to an authorised delegation and
follows only links the CLI recorded (a parent-child edge, a "created subagent" result); it never
lists or opens other conversations. It reads only the fields needed for relationships and accounting,
never message text, instructions, account identifiers or quota details, and writes nothing.

Every reader returns the same provider-neutral shape:

    {"reader": "<name>/<version>", "validated_cli_versions": [...], "status": STATUS, "root": id,
     "children": [CHILD, ...], "notes": [...]}

    CHILD = {"id", "parent_id", "depth", "kind", "name", "model", "effort", "usage", "usage_status",
             "usage_basis", "requests", "duplicate_records", "included_in_parent", "notes"}

status: "none" (no descendants recorded), "complete" (every descendant's usage read), "partial" (some
unknown, or activity the reader cannot account for) or "unknown" (the records could not be read).
usage is the descendant's cumulative usage object over its whole conversation, with the same keys as
the parent's usage object, so the driver's UsageSemantics applies to it; None when unknown.
included_in_parent: True for descendants whose usage the CLI already counts in the parent's figures
(they must not be added again).

codex_threads also reads a conversation's own (main-thread) model requests for the cache diagnostics
(0.11.0, cache.py): read_thread_requests, in the request shape documented there. agy's equivalent is
drivers/agy_transcript.read_requests, next to the transcript reading it shares its format with.
"""

NONE, COMPLETE, PARTIAL, UNKNOWN = "none", "complete", "partial", "unknown"
MAX_DEPTH = 6
MAX_CHILDREN = 200


def overall_status(children: list[dict], problems: bool) -> str:
    if not children:
        return PARTIAL if problems else NONE
    if problems or any(c["usage_status"] != COMPLETE for c in children if not c.get("included_in_parent")):
        return PARTIAL
    return COMPLETE
