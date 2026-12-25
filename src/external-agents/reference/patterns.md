# Collaboration patterns

Each pattern maps a natural-language request to roles, access and steps. Combine them as the task
needs. In every pattern you keep the user aligned and remain accountable for the delivery; the roles
below are production roles and confer no technical superiority.

Neon is the example throughout; every pattern applies in the same way to any registered agent (Codex
included), with the agent's own facts from `reference/agents/`. Involve only the agents the user names.

## Consult: "Ask Neon what it thinks about this proposal"

- Neon: consultant, `--access read-only`. Claude: owner of the proposal.
- Brief: the proposal (or the files where it is), the user's objective, the questions that matter, and
  "give your own assessment, including where you disagree".
- Then: report Neon's view faithfully, your own assessment of each point, where you agree and
  disagree and why. Change the proposal only where the evidence supports it.

## Parallel work: "You do A and tell Neon to do B"

- Neon: implementer of B, `develop`, usually **in the background**. Claude: implementer of A.
- Before starting, fix the boundary: the files or modules each of you owns, the interfaces between A
  and B, and who integrates (you, through Git). Put this in the brief.
- Start Neon first (background), then do A. Do not edit Neon's files while it runs.
- When it finishes: handle its result, integrate both parts, run the tests across the boundary, commit.

## Independent analysis: "Both of you analyse this independently"

- Neon: independent analyst, `read-only`. Claude: independent analyst.
- Independence is by procedure, not by sealing: write your own analysis (to a scratch file) **before**
  reading Neon's, and keep your conclusions, hypotheses and leanings out of the brief. Give Neon the
  same question, materials and constraints you used.
- Then compare: agreements, disagreements, what each saw that the other missed, and evidence for each
  side. Resolve what evidence or a test can resolve; present the rest to the user with both positions.

## Challenge: "Ask Neon to challenge your assumptions"

- Neon: critic, `read-only`. List your assumptions explicitly in the brief, with the reasoning and
  evidence behind each, and ask Neon to attack the weakest and propose tests.
- Then answer each challenge with evidence: accept, refute (with the test or reasoning) or mark as
  open. Report which assumptions changed.

## Neon leads: "Let Neon take technical leadership"

- Neon: technical lead, `develop`. It owns the technical approach and decisions. Claude: coordinator,
  infrastructure, integration and delivery accountability; reviewer only where accountability needs it.
- First run: ask for a plan (architecture, steps, risks, what it needs), status paused, unless the user
  has already agreed a plan. For complex work, show the plan to the user before substantial changes,
  as the common rules ask of whoever leads.
- Then: continue the conversation with "plan agreed" (and the user's changes, if any). Resolve its
  requirements promptly (directories, dependencies, environment, commits) and resume automatically.
- Where you disagree with a technical decision, argue it with evidence in a follow-up; the lead
  decides within the task, and significant unresolved disagreements go to the user.

## Neon implements, Claude reviews: "Let Neon implement it and you review it"

- Neon: implementer, `develop`. Claude: reviewer.
- Review the diff and run the tests yourself. Send findings in one follow-up (`continue`), each with
  evidence and severity. One reply round is the default; continue while exchanges are productive.
- Commit after the review, crediting Neon in the commit body.

## Reciprocal review: "Review Neon's implementation and discuss any disagreements"

- Either agent reviews the other's work; both may be reviewed. Use the same conversation for the
  discussion, so context is kept.
- For Neon reviewing your work: `read-only`, give it the diff or files and what you want checked.
- Disagreements: state the claim, the evidence and a test that would decide it; run the test where
  possible. Do not override Neon's conclusion merely because you coordinate; report what remains
  unresolved.

## Subagents: "Organise your respective subagents to complete this"

- The user's request permits you to use your own subagents (Agent tool) for your part. Tell Neon in
  the brief that it may organise its own subagents for its part and must report their work and changes
  as its own.
- Split the work as in parallel work; each agent coordinates its own subagents.

## Several external agents: "Have Neon and Codex both review it" or "Codex does B, Neon does C"

- One brief and one conversation per agent; each `run` is independent. For independent reviews or
  analyses, give both the same materials and question and keep each one's conclusions out of the
  other's brief.
- For parallel implementation, split files or modules among all agents, yourself included, and run the
  agents in the background. Integration and commits stay with you.
- Compare their results on evidence, as in independent analysis; neither agent's view outranks the
  other's.

## Negative: "Do not involve Neon" or no explicit request

- Do the task yourself. Do not invoke the adapter. You may mention once that Neon could help with a
  part, without invoking it.
