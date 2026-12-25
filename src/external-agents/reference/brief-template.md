# Brief template

The adapter puts the operating charter (the common rules, roles, reserved responsibilities, the
requirement tags and the reply format), the user's shared rules, if there are any, and an Environment
section (workspace, authorised directories, Git branch, project environments, interpreters, project
instruction files, provider limits) in front of every first brief. Do not repeat them; write only what is
specific to the task.

Write the brief in plain language. Keep it self-contained: the agent does not see this conversation.

```markdown
## Role
You are the <lead | implementer | reviewer | consultant | independent analyst | critic> for this task.
<Who else works on it and in what role, e.g. "Claude is implementing the CLI module at the same time.">

## Objective
<The user's objective, in the user's words where possible, and why it matters.>

## Task
<What to do. For a lead: the problem and constraints, not a solution. If this is one stage of a larger
piece of work (a planning round before implementation, say), name the stage and what comes after it,
so the agent can tag what only the later stage needs as `future`.>

## Scope and ownership
- You own: <files, modules or folders>.
- Do not edit: <files others are working on now>.
- Out of scope: <...>.

## Context
- Read first: <files, docs, issues>.
- Decisions already made: <...>. Constraints: <..., with anything that matters here from the user's
  global CLAUDE.md: the agent does not see it, only their shared rules>.

## Data
<"Only ordinary project files and synthetic data are involved." or the authorisation, quoted:
"The user authorised processing of <data> by <agent/provider> for <purpose>: '<user's words>'.">

## Plan
<"Propose a plan first and pause before substantial changes." or "The plan is agreed: <reference>.">

## Done when
<Definition of done, including the verification you expect: tests to add or run, checks, outputs.>
```

Optional sections, only when they apply:

- **Reassigned responsibility**: only if the user explicitly reassigned a reserved responsibility;
  quote the user's instruction.
- **Outstanding requirements**: at the start of a later stage, the earlier stage's future
  requirements: which were resolved, which remain open.
- **Authorised trade-offs**: only if the user has authorised accepting a specific quality or
  methodological trade-off; quote the user's instruction.
- **Subagents**: "You may organise your own subagents for this; report their work as yours."
- **Independence**: "Form your own view; Claude is analysing the same question separately." (Omit your
  own conclusions from the brief.)

Follow-up briefs (`continue`) state only what changed and what to do next. The adapter adds a note
that says why the conversation continues (`--purpose`) and that the charter still applies, and the shared
rules when they have changed. If a follow-up asks for something that needs the user's approval, say in it
that the user has given it, and quote them: asking alone is not an approval.
