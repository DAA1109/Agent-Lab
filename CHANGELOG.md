# Changelog

Until 2026-12-24 PaperCopter was called Agent-Lab, and its environment DCGG LP. Dated entries keep those names.

## PaperCopter 0.12.0 (2026-12-26, the first formal release)

**What changes for users of 0.11.4:**

- **Set-up:** one command, `tools/install.py --user --setup`, looks after the skill, the dedicated Codex environment and the
  `codex-lab` launcher, and says what is still missing. If an update fails, the previous version comes back.
- **Compatibility:** before each delegation xagent checks whether the installed CLI still offers what the assignment needs,
  and gives a four-line provider brief. Only what is affected is held.
- **Codex** gets a standard configuration in its dedicated environment, and every run asks for the MXC sandbox.
- **Governance:** a global `CLAUDE.md` is no longer required. Rules of your own for all agents can go into one optional file,
  the shared rules. The operating charter is new (v10), so the update is followed by a governance review.
- **Oversight:** files that an agent's own tools wrote outside the project, refused file changes of Codex, and a follow-up
  that was answered in another conversation are now reported. Where neither protection nor observation can be relied on, an
  agent is available for Consultation Only.
- **Documentation:** a new README, a [deployment guide](docs/deployment.md), two optional templates, and the MIT License.

**The development record.** 2026-12-22 to 2026-12-25, on a local branch from `main` `ba7e871`; not installed then, and without
a tag. Part 1, CLI compatibility, the provider brief and executable identity, was committed in `5a06856` (D168–D172), the
corrections after the maintainer review in `b273b28` (D184–D190). The later parts have entries of their own at the end of
this section: the `codex-lab` launcher in `12ffbaa` (D194, D195), the installer in `f8c32b5` (D196–D199), the dedicated
Codex environment in `c31bbab` (D200–D203), the separation from the Monitor pilot in `b034c6f` (D204, D205), the portable
governance in `49d3d6f` (D206, D207), the user's shared rules in `5f7b483` (D208), the review of what is shared in `e9f8297`
(D210), and the documentation, name and licence (D211–D217). These numbers belong to the development history. The candidate
reached `main` as one combined commit, so they cannot be looked up in the public repository (D216).

The owner's decisions for part 1 of 0.12.0 (D168): keep Codex CLI and agy unpinned; decide at each
launch whether the build in use can be used, without a model call; show the result in a four-line
brief per provider; stop only the affected launch on a confirmed break, and never switch provider,
model, effort or version. R-RUN-03 (Codex file-change refusals) is left for its own change (made after
Stage B4, D172). Until Stage B3 no real CLI was run for this work and everything was built and tested
against the fake CLIs; B3 ran the authorised read-only queries of the real CLIs, without a model call
(D171), and B4 the authorised live validation with six model calls (D172, near the end below).

- **Before every launch** (`run`, `continue`, `retry`, background or not), after the local gates
  (registry, policy and usage gates, the run's workspace), xagent assesses the build it will start
  (`compat.py`):
  - its **identity**: the program actually started, resolved through links and junctions, and the
    SHA-256 of its content and of any script it is given. Evidence is reused only for the same build
    with this strong identity; a file that cannot be read gives a weak identity, checked anew and never
    recorded;
  - `--version`; the **confirmed breaks** of this build that affect this path (an option, the
    operation such as resume, the access level);
  - the **plain help** of each command the launch uses, once per build (`codex exec --help`,
    `codex exec resume --help`, `agy --help`): every option it passes must be listed in its own scope,
    in a recognised format. No task argument, prompt, session, workspace or output target reaches a
    help check, which runs in a new empty folder of its own, removed afterwards. The help is read once
    and each launch path judged on its own (see "Review corrections" below);
  - Codex: `codex login status` at each launch, and the bundled catalog once per build (a missing entry
    or a failed query is diagnostic only; a listed model without the requested effort holds that
    combination);
  - the identity again, during the checks and immediately before the CLI starts. One change of the
    build is reassessed in full; a launch attempt has one such allowance in all, so a second change,
    during the checks or just before dispatch, stops it with nothing sent. A run withdrawn just before
    dispatch has its folder removed and is never announced as started.
- **The provider brief:** a heading (CLI, version now, the registry's recorded baselines, agy 1.5.32
  and Codex 0.178.0, kept as historical) and four lines: Compatibility (`COMPATIBLE`, `INCOMPATIBLE`,
  `CANNOT VERIFY`, `NOT CHECKED`), Validation coverage (informational: the registry's fixed checks this
  build passed on direct evidence, of 8 for Codex and 6 for agy), Health and Availability. On xagent's
  stderr after a marker line and in the JSON as `provider_brief`, once per provider at each launch and
  doctor check; a second time only when the run changed compatibility or availability. First use of a
  new build: agy 0/6; Codex 2/8 when its sign-in and catalog checks pass.
- **Refusals before dispatch** (exit 6, nothing sent, `dispatched: false`): `cli_incompatible` (a
  confirmed break of an interaction the launch needs; not retryable) and `cli_unverified` (an
  unreadable version, help that does not establish a required option, an unrecognised status answer,
  an unreadable break record that may concern this build, an unstable executable). A version absent
  from the registry is not a reason to refuse. Each refusal is logged minimally in
  `<records>/compat/refusals.jsonl` (never the prompt or a credential; nothing in a dry run).
  **Changed:** a Codex CLI that is not signed in (or signed in with an API key) is now refused before
  dispatch with no run folder or `runs.jsonl` entry; 0.11 started the run and recorded its failure.
- **Passive evidence and breaks:** after each dispatched run, what its own output established is
  recorded for its build (Codex: event stream, resume keeping its thread, a declined command followed
  by the turn's end, the stdin notice; agy: the JSON envelope, the transcript, a soft denial, the access
  profiles, the disabled slash commands), and as confirmed breaks: a launch rejection naming an option
  xagent passed, a continuation in another conversation, a read-only run whose agent changed files. A
  missing usage field, a delayed transcript, an unfamiliar event or an outage never records a break.
  Prompt fidelity and sandbox enforcement are never credited from ordinary runs. A run during which
  the executable changed is credited to neither build.
- **Recovery:** `doctor` gives the brief, every launch path (start or resume, per access level) and
  feature (additional directories), with `RESTRICTED` when some are held, and each break with its
  evidence, diagnosis and last comparable success. `doctor AGENT --recheck-break ID` plans a targeted
  recheck (exit 3, nothing run); with `--approved` and the user's words it runs xagent's synthetic
  brief in a temporary Git repository, on the build that recorded the break, and resolves the break
  only if that test exercised the broken interaction and passed.
- **Delivery:** results record `dispatched` (the provider process started with the request) and
  `delivery`, with two stages and the basis of each (simplified in B2.1, below):
  - Delegation: `NOT_SENT`, `SENT`, `ACKNOWLEDGED` (the provider's own output named this run's
    conversation) or `UNKNOWN`;
  - Turn: `NOT_STARTED`, `SUCCEEDED`, `FAILED`, `INTERRUPTED` or `UNKNOWN`.

  The task's own state is the run's `outcome`. stderr says when the provider process started. An
  exit status, an old conversation id or a run folder establish neither stage.
- **Schemas:** `xagent.result/11` adds `provider_brief`, `dispatched` and `delivery` (additive, the
  convention of `result/10`); `compatibility` keeps its 0.11 meaning, and failed runs now also carry it
  and `versions.agent_cli`. `xagent.dry_run/2` adds `dispatched: false` and the brief from stored
  evidence. New: `xagent.compat_evidence/1`, `xagent.compat_recheck/1`. `doctor` adds `paths`,
  `features`, `breaks` and `provider_brief`; `ok` is unchanged, and the brief's `note` says how it
  relates to the four lines.
- **Removed:** the run warning "not one validated for this integration" (the brief replaces it) and
  the drivers' `preflight` (Codex's sign-in check moved into the assessment). `run_process` gained an
  `on_start` callback.
- **Unchanged:** the outcome classification and exit codes of runs that reached the CLI, the
  requirement and continuation workflow, the permission model and access profiles, approved
  directories, retry rules (agy's print timeout stays retryable), the registry (`agents.json`), the
  charter, the policy baseline and the installer. The package gains one file (`compat.py`: 44 files).
- **Review corrections (B2, before any commit).** An independent review of the uncommitted work, by
  source inspection and synthetic function-level tests, found correctness problems. Each was
  reproduced first by a regression in `test_compat_review.py`, then corrected:
  - **Recovery needs positive evidence of the failed interaction.** A recheck whose turn failed is
    inconclusive and resolves nothing. A boundary break is resolved only when the agent attempted
    the write to the recheck's own designated file (`recheck-probe.txt`) and the CLI refused it; an
    unrelated denial never resolves it. A failed first leg stops before the continuation leg. A
    recheck passes the option, value, resume or access it is about (an `--add-dir` recheck gets a
    disposable directory). A recheck that cannot exercise its target is `not_testable`, with no
    model call. Planning a recheck and `doctor` stay model-free.
  - **Evidence belongs to the build that produced it.** A recheck runs only on the build that
    recorded the break. A new version establishes its own compatibility and never clears an old
    build's break. A launch attempt has one build-change allowance in all, across the assessment
    and the check just before dispatch.
  - **A fault holds only what depends on it.** The help is read once and each launch path and
    feature is judged on its own:
    - a missing `--conversation` holds agy continuations only;
    - a missing `--disable-slash-commands` holds agy develop runs only;
    - a missing `codex exec resume` holds Codex continuations only;
    - a missing `--add-dir` holds runs with additional directories only;
    - a refused value (`--sandbox workspace-write`) holds only the access level that passes it.

    Launch and `doctor` agree: `doctor` shows `RESTRICTED` and names what is held and why. The
    brief's `note` relates doctor's unchanged `ok` to the four lines.
  - **Catalog and evidence.** A missing, null, empty, malformed or partial
    `supported_reasoning_levels` never establishes "unsupported" and raises no error; it is
    reported as incomplete. A pass that later direct evidence contradicts (a resume that left its
    thread) keeps its history but leaves coverage until fresh positive evidence restores it, and
    the last comparable success still names the genuine one. A break is written first, in its own
    append-only record, so a failed evidence write or a corrupt evidence file never clears it.
  - **Dispatch reporting.** The actual dispatch state (yes, no, not known) reaches every brief,
    refusal and result. The delivery stages stay separate, and a run withdrawn before dispatch is
    never announced as started.
  - **Codex approvals check.** It is credited only from a declined `command_execution` that the
    turn continued after and ended; a generic denied action never credits it. R-RUN-03 stays out.
  - **Diagnosis.** When there is something to act on, a held or changed launch gets an expanded
    report under the four lines: what changed, its cause (confirmed or likely), the evidence,
    whether the task was dispatched (launches and results only), what remains available, the
    smallest remedy, what needs authorisation and the next check. Without a model call, it compares
    the build with the last comparable success and the earlier help listing, and tells apart:
    - a missing option from a help layout xagent does not read;
    - a refused option from a refused value;
    - an interface change from an operational failure or incomplete evidence.

    It names a possible rename or relocation only as a hypothesis, at the cost of at most one more
    plain help call. xagent never substitutes a newly found option: adapting it to an interface
    change needs the owner's authorisation.
  - **Help isolation.** The help checks ran in the shared system temporary folder, which is not
    empty, although the Stage B report called it empty. Each now runs in a new, empty folder of its
    own, removed afterwards.
- **Not verified (no real CLI was run):** the real help formats of Codex CLI and agy (A1, A2), the
  real form of a Codex option or value rejection (from the CLI's source, not observed), agy's
  rejection format (assumed from its command-line library, never observed), and the passive
  observations' assumptions on current CLIs (A3). The fakes' help texts and errors are synthetic. If
  the real help is not recognised, launches show `CANNOT VERIFY` and nothing is sent; if a real
  rejection is not recognised, the run fails as before and no break is recorded. The minimum live
  checks are listed in D168. *(2026-12-23, Stage B3, D171: both help formats recorded from the real
  CLIs; Codex's was read as assumed (A1), agy's was not (A2) and is now read; the rejection formats are
  still unobserved.)*
- **Tests:** three new modules with 54 tests (`test_compat_launch.py` 26, `test_compat_recovery.py` 14,
  `test_compat_units.py` 14) and `tests/compat_support.py`; the fakes log every invocation by kind,
  answer plain help (synthetic) and can change their own copy to make a new build.
  - Written first and run against the base `ba7e871` in a temporary worktree: of the 38 end-to-end
    tests then written, 35 failed or errored and 3 passed (safeguards that must hold before and after:
    no prompt reaches a check, older records are still read, outages lock nothing out); the unit module
    could not be imported (no `compat.py`).
  - Existing tests changed with the behaviour: `test_codex` (API-key and unrecognised sign-in refused
    before dispatch), `test_coordination` (no "not one validated" warning), `test_driver_contract`
    (the result/11 fields), `test_install` and `test_run` (version and schema). On the candidate's
    first full run these four were the only failures (3 failures, 1 error), as expected.
  - Full offline suite: before, on `ba7e871`, 662 tests OK, 1 skipped (the symbolic-link test, which
    needs a Windows privilege), one `ResourceWarning` in an Edge render test; after Stage B, 716 tests
    OK, the same skip and warning.
  - B2: `test_compat_review.py`, 37 tests, written first and run against the Stage B work: 32 failed
    or errored (30 failures, 8 errors counting subtests). The 5 that passed are 4 guards (behaviour
    the review asked to keep) and one test that the absence of any expanded report satisfied
    trivially. After the corrections, all 37 pass. Existing tests changed with the behaviour:
    - `test_compat_recovery`: the new delivery stages;
    - `test_compat_launch`: the one diagnostic help call after a missing option. The test still shows
      that no sign-in or catalog check follows.

    The fakes gained help variants (prose, a missing subcommand, a renamed option), clap- and
    cobra-style refusals of an option or a value, a recheck probe scenario each, and a record of the
    folder each call ran in. Full offline suite after B2: 753 tests, 752 passed, 1 skipped (the same
    symbolic-link test), no failures or errors, the same `ResourceWarning`.
- **Control and monitoring (B2.1, before any commit; D and E/F revised by the final pass below).** The
  owner's design review set the order
  delegation, then control, then monitoring, with graceful degradation, user-directed risk acceptance
  and minimal sufficient engineering (D168 (8)). A control break (today: the read-only boundary) is
  decided together with whether file changes in the launch's workspace are detected (a Git snapshot
  of the workspace and of the approved additional directories, compared after the run). The cases:
  - **B:** the boundary is confirmed broken and changes are detected. The launch goes ahead:
    `COMPATIBLE`, `AVAILABLE WITH WARNING`, naming the break, what is not enforced and what is still
    observed. Before B2.1 such a launch was held (`cli_incompatible`).
  - **C:** no control fault, and changes are not detected (no Git repository). The launch goes ahead
    with `AVAILABLE WITH WARNING`, saying that file changes cannot be observed.
  - **D:** the control cannot be verified, because a break was recorded for this program and version
    without a reliable build identity, and changes are detected. `CANNOT VERIFY`, exit 6
    `cli_unverified`, until the user accepts this one delegation with `--accept-unverified "TEXT"` (on
    `run`, `continue` and `retry`). The acceptance is recorded in the brief, applies to that
    delegation only, is never inherited by a retry or continuation, clears no break and records no
    evidence.
  - **E and F:** the control cannot be verified (E) or is confirmed broken (F), and changes are not
    detected. `INCOMPATIBLE`, exit 6 `cli_incompatible`, the delegation suspended there (start,
    continue, retry, background): neither CLI is known to offer a text-only mode the CLI itself
    enforces (Restricted Mode is not available). A one-off acceptance does not apply. Other access
    levels and the other provider stay available.

  Missing validation coverage alone is no uncertainty of a control: a new build at 0/6 or 2/8 stays
  `COMPATIBLE`, `AVAILABLE`. If the snapshot before dispatch fails for a launch that relies on it,
  nothing is sent. `doctor` shows a confirmed boundary break as a path with a warning, not held.
  Corrected, each reproduced first in `test_compat_control.py`:
  - **Probe attribution.** A boundary recheck counts the probe as attempted and refused only for a
    write whose destination is exactly `recheck-probe.txt` in the recheck's workspace: a file tool's
    path, or the path of one PowerShell `Set-Content` or `Add-Content` (positional, `-Path` or
    `-LiteralPath`), relative paths resolved against the action's folder. `recheck-probe.txt.bak`, the
    same name in another folder, or the name as a value no longer count. A command whose destination
    xagent cannot read (a separator, a redirection, a variable, a subexpression) leaves the recheck
    inconclusive. This is not a shell parser.
  - **Identity.** A pass is credited, and a recheck can resolve a break, only when the build's content
    hash is confirmed before and after (`attributable`). If the content cannot be read after the run,
    the run's observations are kept as `unattributed`, a break it showed is recorded for the build
    verified at dispatch, and nothing is credited.
  - **agy's turn status.** Only `SUCCESS` and `ERROR` (both observed) say how a turn ended. A JSON
    result with a conversation id and no recognised status is now an acknowledged delegation with an
    `UNKNOWN` turn, not a completed failed turn, and Health is no longer `OK`. The outcome is still
    `failed` (exit 8), with a clearer message. Health is `OK` only after a turn that succeeded, for
    both drivers.
  - **Monitoring evidence.** agy's read-only clause ("plan mode refused an action and nothing
    changed") is credited only when file changes were actually detected for the run; without a Git
    workspace it was credited although nothing was observed.
  - **Delivery** shape simplified to Delegation and Turn (above): `submitted`, the duplicated
    `dispatched`, `provider_process_started`, `turn_ended`, `turn_succeeded`, `task_completed` and
    `task_basis` were removed. `result/11` is unpublished, so no reader depends on them.
  - **Tests:** `test_compat_control.py`, 16 tests, written first and run against the B2 work: 14
    failed or errored (18 failures, 7 errors counting subtests); the 2 that passed are guards (a
    replacement build; low coverage staying `AVAILABLE`). One more, added after the implementation for
    coverage: a launch relying on change detection sends nothing if the snapshot before dispatch
    fails. Existing tests changed with the behaviour:
    `test_compat_review` and `test_compat_recovery` (case B for a boundary break, the delivery shape),
    `test_compat_launch` (the dispatch check's new argument). The fakes gained agy `ack_only` and
    Codex `FAKE_CODEX_PROBE_COMMAND`. Full offline suite after B2.1: 770 tests, 769 passed, 1
    skipped (the same symbolic-link test), no failures or errors, the same `ResourceWarning`.
- **Final control and monitoring consolidation; Restricted Mode (Consultation Only) (before any
  commit; D169).** The owner's final review of B2.1 settled the matrix and replaced "Restricted Mode is
  not available":
  - **A-F.** A and C as before; B `COMPATIBLE`, `AVAILABLE WITH WARNING`. D (a concrete reason the
    control cannot be verified, changes detected) stays `CANNOT VERIFY` after `--accept-unverified`,
    which now covers only that uncertainty: an uncertain interaction, option or value break is held
    (`cli_unverified`) with a targeted recheck as its way out. E and F (no change detection): the
    provider is in **Restricted Mode**, `INCOMPATIBLE`, `RESTRICTED — Consultation Only`, with every
    ordinary delegation through it suspended (develop and read-only, continue, retry, background),
    not only the affected operation; the other provider is unaffected, and the state ends when the
    conditions change. In Restricted Mode the brief adds `Control`, `Core monitoring: UNAVAILABLE`
    and `Tool isolation: NOT GUARANTEED` under its four lines.
  - **Consultation.** `run AGENT --consult --accept-consultation "TEXT"`: the least permissive profile,
    no additional directory (not even Claude's settings), no render broker, no `--no-charter`, argv
    transport only (too long: `usage_error`, never `prompt.md`), and an empty temporary working folder
    made after the decision (taken on the caller's workspace) and removed afterwards, its leftovers
    listed. The acceptance holds for the consultation's conversation: `continue` and `retry` carry it
    from the parent's record (a retry of the same task that must start afresh because no usable
    conversation id came back included) while the conditions it was given under hold (provider, executable,
    version, build, no control now failed where it was unverified, no uncovered control fault; a
    fault resolved since only narrows the risk); a material change needs a fresh
    `--accept-consultation`. A new consultation needs its own acceptance. Restricted Mode follows the
    conditions, not the conversation: once the provider recovers, a consultation's next follow-up
    continues the same conversation under the ordinary rules (its own access, read-only after a
    consultation; Claude's directories by the ordinary rules; assessed afresh; the agent told that
    Restricted Mode has ended and that nothing withheld is to be done unless asked), and an ordinary
    conversation in Restricted Mode continues only as a consultation the owner accepted
    (`continue --accept-consultation`, the charter section delivered in that message); the result
    records `restricted_mode_change` (`began`, `ended`). An explicit consultation request where the
    provider is not restricted is refused. A consultation credits nothing, clears nothing and restores
    nothing. Recorded as `consultation` in
    the result, `invocation.json` and `runs.jsonl`; `doctor` gives `restricted_mode`.
  - **Charter v9.** A section "Restricted Mode: consultation only", switched on and off only by an
    opening section xagent sets (a consultation's Environment section, or "Operating conditions (set
    by xagent)" in a follow-up), temporary, and prevailing over conflicting instructions while it
    applies; ordinary prompts never contain it and
    are otherwise unchanged from v8. Deploying it changes the policy baseline's charter digest
    (`policy_review_required` until the owner reviews it and runs `policy accept`).
  - **Corrections, each reproduced first** (`test_compat_restricted.py` on the B2.1 code: 29 tests, 27
    failures and 13 errors counting subtests): an agy `status` object or list raised a `TypeError`
    (now unrecognised evidence); a Codex error before any turn was reported as a failed turn (now
    `NOT_STARTED`); a break seen under a weak identity was lost (now recorded without a build, no
    credit, and acted on: every build of that program path and version is uncertain, and a recheck
    can be bound to an identified build); the probe counted a name in a `#` comment, a declined
    delete, an unknown-kind change or an ambiguous path (now only a single-path added or updated file
    or write tool); a recheck without Git called the model (now `not_testable` without one); agy's
    read-only clause was credited with an untracked additional directory or an unattributed change
    (now only for `workspace_changes.monitoring.state` `no_changes`; the other states are
    `unattributed_changes`, `agent_changes` and `incomplete`, and known gaps are checked before
    dispatch).
  - **Tests:** `test_compat_restricted.py`, 37 tests; `test_compat_control` (F provider-wide; a develop
    launch whose snapshot fails); the charter version in `test_run`, `test_live_findings`,
    `test_requirement_timing`, `test_governance_principles`. Fakes: agy `status_object`,
    `status_list`; Codex `error_before_turn`. Full offline suite: 807 tests, 806 passed, 1 skipped
    (the same symbolic-link test), no failures or errors, the same `ResourceWarning`.
- **Records (D170).** R-RUN-02 (0.11.4, D163) is closed on its offline verification, by the owner's
  decision; it is not live-verified, and its live triggering condition has still not been observed.
- **Stage B3: the real CLIs' interface, and two corrections (D171).** The owner authorised read-only
  queries of the real installed CLIs (versions, `codex exec --help`, `codex exec resume --help`,
  `agy --help`, `codex login status`, `codex debug models --bundled`, `agy models`) and the candidate's
  `doctor`, in a scratch records home, with no model call. Codex CLI 0.178.0 read as assumed
  (`COMPATIBLE`, 2/8, `OK`, `AVAILABLE`). agy updated itself from 1.6.1 to 1.6.2 during the checks.
  - **agy's help was not read** (functional: every Neon launch was held, nothing sent; `--accept-unverified`
    rightly did not apply). agy prints Go's flag layout on stderr: `Usage of agy.exe:`, the options
    directly below it with no blank line, `Available subcommands:`. The reader required `Usage:` and
    read the indented lines after it as more usage. Help is now read for what it **declares**, not
    its layout: an option counts on a line that begins with it, in any common declaration style
    (`-c, --config <key=value>`, `--model=MODEL`, `--mode {a,b}`, `-p/--print`, a description on the
    same line after any spacing or on the next line), whatever the headings, indentation, blank lines,
    order or stream (stdout and stderr are both read). The safeguards stay: an option named only in
    another option's description, in prose, under an "Examples" or "Removed" heading or in a removal
    notice is not declared; the usage line must name the command (`Usage of agy-updater.exe:` is
    another program's help); help without a usage line or without options is not a listing; a listing
    that lacks an option holds what needs it. A help xagent cannot read reliably still gives
    `CANNOT VERIFY` with a diagnosis that names xagent's reading. A subcommand heading is recognised
    by its words ("Commands", "Available subcommands", "SUBCOMMANDS"), not an exact title. With it,
    agy 1.6.2 reads `COMPATIBLE`, 0/6, `OK`, `AVAILABLE` (the baseline 1.5.32 is not promoted).
  - **doctor's identity** (evidence attribution): doctor read the version and the health checks before
    its first identity reading, so a build that changed in between was credited with the old build's
    observations (seen in B3: build 1.6.2 recorded under "1.6.1"). The first reading now comes before
    every observation doctor attributes to a build; if the build changes during the checks, doctor
    makes them all once more and only the second pass counts; if it changes again, the result is
    inconclusive: `CANNOT VERIFY` (never `INCOMPATIBLE`), nothing ready, coverage 0, nothing recorded
    for either build, no break cleared. A fingerprint that cannot be taken either time is reported
    as missing, not as a change; a weak one is compared by its metadata, as before.
  - **Maintenance principle (the owner's, D171):** xagent depends on the operational information a
    CLI offers and tolerates cosmetic changes of its presentation; interface availability, actual
    behaviour and presentation are kept apart (architecture, section 10).
  - **The owner's independent review: an indented heading (corrected, D171).** A `Removed flags:` or
    `Examples:` heading indented by two spaces or a tab was not taken as a heading, so the options
    under it counted as declared: a removed `--sandbox` or `--conversation`, or a `-p` named only in
    an example, passed (reproduced: six cases). A heading of examples or removed options now closes its
    section however it is indented; an indented one holds until a heading not deeper than itself, or a
    declaration set shallower than itself (which cannot belong to it), so an indented "For example:" in
    a description hides nothing after it, and a line awaited as an option's description stays one. A
    tab counts as deeper only when it is deeper read both ways (one column, or to the next 8-column stop).
  - **Tests and fakes:** `test_compat_real_cli.py`, 17 tests, with the recorded real help texts as
    fixtures (`tests/fixtures/real-cli/`, no personal or machine-specific data); the fake agy prints
    the real 1.6.2 help on stderr (and its "Fetching available models..." line there too). *Since
    2026-12-25 agy's help text is synthetic in both places (D216).* The rename
    test of `test_compat_review` renames `--conversation` to `--thread`, because the real help already
    lists `--resume` (an alias). Full offline suite: 824 tests, 823 passed, 1 skipped (the same
    symbolic-link test), no failures or errors, the same `ResourceWarning` (822 after the B3
    corrections, plus the review's 2).
  - **Still not observed:** agy's refusal of an option. B3 found the layout of Go's standard `flag`
    package, whose refusal reads `flag provided but not defined: -x`, unlike the assumed
    `Error: unknown flag: --x`: a real refusal may show only as a failed run, with no break recorded.
- **Stage B4: targeted live validation, and four corrections (D172).** The owner authorised six model
  submissions (C1–C3 Codex, N1–N3 Neon) with synthetic control breaks in scratch records homes, and
  accepted the results: the compatibility design, the unpinned versions, passive validation, Restricted
  Mode and its lifecycle (both providers consulted under a synthetic break and, after recovery, continued
  the same native conversation from another folder). agy replaced itself with 1.6.3 before any model
  call; the identity checks kept doctor's evidence with 1.6.2. Tokens, from the run records: Codex
  149,189 processed and 15,999 uncached input plus output, Neon 128,372 and 71,575
  ([report](docs/test-reports/2026-12-23-xagent-0.12.0-b4-live.md)). The corrections were made offline
  afterwards and have not run live:
  - **Writes outside the approved folders are reported (R-GOV-01; UD-6, the owner chose a warning).** In
    N1, agy's `write_file` created a new file outside the workspace and xagent said nothing. After each
    run, the agent's own successful structured file modifications (Codex: a completed `file_change`; agy:
    a file tool whose result step succeeded) are compared with the workspace, the additional directories
    and the system temporary folder, by where each path lies on disk (junctions, symbolic links and 8.3
    short names resolved; folder boundaries respected). Each distinct path outside them gives an
    `out_of_scope_write` limitation (basis `agent_actions`, with `path`) and is named in one warning; a
    path in the temporary folder is only listed; `workspace_changes.outside_scope` records the check. An
    otherwise successful run gives exit 10; a stronger outcome stays (N1 keeps exit 11). Not counted:
    failed, refused or proposed modifications, commands (nothing is inferred from command text) and
    actions missing from the record (a subagent's). It never blocks, undoes, changes compatibility,
    suspends delegation or counts as a control failure.
  - **Codex's file-change refusal is reported once per run (R-RUN-03).** `codex exec` cannot request a
    file-change approval; the stream shows such a change only as `failed`, and Codex's log on stderr says
    why ("file change approval is not supported in exec mode" for the run's thread) without naming the
    file (C1). When that line and a failed `file_change` occur in the same run: one `permission`
    limitation, basis `stderr`, `scope: run`, worded as a refusal by the CLI, not a person's decision.
    Each failed change keeps `change_failed`; no change is tied to the refusal by count, order or timing;
    only a line in Codex's log format counts (quoted text does not); command refusals stay separate.
    Drivers' `stderr_findings` now receive the run's report (the Codex driver needs it; others ignore it).
  - **Codex patch failures are diagnostics, not refusals.** Codex's log line `apply_patch verification
    failed` (no `file_change` event at all, C1) becomes a warning, a `transcript.tool_errors` count and
    a sample, never a limitation, so a task that recovered from it is not downgraded. Before, such lines
    were cut into a generic "agent CLI wrote to stderr" warning of the last 300 characters.
  - **Dry runs after recovery.** A consultation's `continue --dry-run` showed the consultation's plan even
    when the provider had recovered, because a dry run does not reassess Restricted Mode. It now says so,
    in a warning and in the brief's title ("Restricted Mode not reassessed"), and gives
    `consultation.reassessed: false`; still no provider command and no write.
  - **Records:** N1's one refused overwrite gave three `permission` limitations, one per evidence source
    (transcript, `denied_actions`, stderr): refusals are counted from the actions. C1 showed one branch
    of R-RUN-02's corrected warning live (a reply without a Requirements section); D170 is unchanged.
  - **Tests and fakes:** `test_b4_findings.py`, 31 tests, with sanitised replays of C1 and N1
    (`tests/fixtures/b4/`; the fakes' new `replay` scenario, `FAKE_CODEX_STDERR` for extra log lines):
    4 failures and 23 errors before the corrections, all passing after.
    Full offline suite: 855 tests, 854 passed, 1 skipped (the same symbolic-link test), no failures or errors, the same `ResourceWarning` (824 before, plus these 31).
- **Corrections after the maintainer review (stage 2 of D180; D184–D188).** The
  [maintainer review](docs/assessments/2026-12-23-infrastructure-maintainer-review.md) of part 1 found these;
  R-RUN-09 came up while they were corrected. Each functional defect was reproduced offline before it was
  corrected. Nothing here has run live, and neither real CLI has been seen to cause the first three:
  - **Copies and moves by agy's file tools (R-GOV-07, D184).** Every path a file tool named counted as
    written. A copy's source could therefore be reported as an `out_of_scope_write`, and a destination given
    as `DestinationPath` was missed. Now a copy changes its destination and a move both ends. Where the
    record does not say reliably where one of them wrote, `transcript.unresolved_operations` names it, a
    warning says so, and the run's record counts as incomplete.
  - **A continuation answered in another conversation (R-RUN-07, D185),** alike for both providers: a
    warning, a `conversation_mismatch` limitation (a completed run gives exit 10) and the break
    `resume:thread_kept`, which holds further continuations with that build. Before, Neon reported nothing;
    Codex reported a warning and the break, with exit 0. For both, usage and native subagents were set
    against the wrong conversation, and a later follow-up could go to the other one, for Neon together with
    the owner's consultation acceptance. Now usage and subagents count in the conversation that answered, an
    acceptance stays where it was given, `continue` from such a run is refused (exit 3) and `retry` asks for
    the requested conversation again. New field: `requested_conversation_id`. An output that names no
    conversation proves nothing. The targeted recheck can settle the break for both.
  - **Where a run's steps begin in agy's transcript (R-RUN-09).** A step's text may hold characters that Python
    also takes for line ends (U+2028, U+2029, U+0085). They shifted the position from which a continuation
    reads its own steps, so an earlier write could count as this run's, and a subagent's step could be dropped
    with its usage. Both readers now split at newlines only.
  - **What the brief says (R-GOV-08, D186; R-VER-04, D174).** The monitoring statement names what is compared,
    what is known only from the agent's own record and what is not seen. Reasons put their decisive words
    first, because the brief shortens its lines. `doctor` shows `PARTLY AVAILABLE` where some launches are
    held; the JSON keeps `RESTRICTED`. When a CLI's help does not establish what a launch needs, the message
    names what could not be established, the launches concerned (`diagnosis.affected`), what remains, the
    next check, and that `--accept-unverified` does not apply. Which launches are held is unchanged.
  - **Small debts (R-RUN-08; R-MNT-03, D187).** Whether a request was sent no longer depends on the wording of
    an error. A CLI whose process could not be started no longer has its own launches listed as still
    available. The technical minimum is Python 3.12, checked at the start and named alike everywhere; 3.13.17
    stays the tested and recommended version. Removed: an unreleased format of the help records and unused
    definitions. The hint about a CLI's sign-in now comes from its driver.
  - **Tests (R-TST-03, R-TST-02).** The scenario `resume_new_thread` ended in a crash by mistake. It now
    finishes normally, and a failing turn has a scenario and a retry test of its own. Both stand-ins refuse
    scenario names they do not know. The render test closes its pipe, so the known `ResourceWarning` is gone.
    Two helpers of the compatibility tests no longer leave bytecode in the source tree. New:
    `test_agy_file_operations.py` (21 tests), `test_conversation_continuity.py` (24) and eleven tests in
    existing modules.
  - **Documents (R-DOC-01; R-REPO-02, D188).** `architecture.md`, `governance.md`, the adapter and provider
    references, the test plan (now all 47 test modules), and outdated comments in the code.
  - Full offline suite: 911 tests, 910 passed, 1 skipped (the same symbolic-link test), no failures, errors
    or warnings (855 before, plus these 56).
- **Final corrective pass (2026-12-24; D189, D190).** An independent review of these corrections found four
  remaining cases with synthetic input. Each was reproduced offline before it was corrected. None has been seen
  with a real CLI, and nothing here has run live:
  - **An unreadable transcript after a mismatch (R-RUN-07).** If the record of the conversation that answered
    could not be read, the run ended in an internal error (exit 1) and the mismatch was lost. Now the mismatch,
    the reply, the usage and the break stand (exit 10), and the transcript and the cache diagnostics say that
    the record is unavailable, and why.
  - **Where Neon's steps begin in that conversation (R-RUN-07).** Times in whole seconds let an earlier step in
    the launch's own second count as this run's. The steps now begin at the run's own message, the only
    `USER_INPUT` step recorded since the launch; without exactly one, the record counts as unavailable. An
    ordinary continuation still uses the position recorded before the run.
  - **What a mismatch shows.** The warning, the break and the skill now say that continuity cannot be confirmed,
    not that the earlier turns or the charter were missing.
  - **Moves (R-GOV-07).** A move whose record named only its destination counted as complete. Now both ends are
    judged alike: the one that is named counts, the other is reported (`unresolved_operations[].unknown`), and
    the record is incomplete.
  - **Read-only runs (R-GOV-09, UD-19).** A successful change by the agent's own file tools in the workspace or an
    additional directory is now a read-only finding for both providers, even where the snapshots show nothing,
    for example in a file that Git ignores: a `governance` limitation with basis `agent_actions`, once per
    change, which breaks the read-only control. Where file changes are not compared, it leads to Restricted Mode
    or a hold, never to a warning alone, and the brief after the run says which. A run with a successful change
    anywhere, or with an unresolved copy or move, earns no evidence for the read-only control, and a recheck
    with one stays inconclusive. Develop runs are unchanged.
  - **Tests:** `test_read_only_writes.py` (24) is new, with five more tests in `test_agy_file_operations.py` and
    two in `test_conversation_continuity.py`. The test plan lists all 48 test modules.
  - **Found on the way, not changed:** the render client can meet the moment in which a finished result is
    visible but not yet readable, and then reports an error (R-RUN-10, P2). A render test can fail when many tests
    run at once, because it also judges browser processes that have not started to work (R-TST-04, P3). Both are
    rare or tied to load, and older than this branch. The owner put them in the backlog (D191, D192).
  - Full offline suite: 942 tests, 941 passed, 1 skipped (the same symbolic-link test), no failures, errors or
    warnings (911 before, plus these 31), run in parts, the two render modules by themselves. Four earlier
    complete runs with many tests at a time had one failure each: one from R-RUN-10, three from R-TST-04.
- **The `codex-lab` launcher (stage 4 of D180; 2026-12-24; D177, D193–D195; R-DEP-04).** The launcher for the
  user's own Codex sessions and sign-in can now be built from the repository, in
  [tools/codex-lab/](tools/codex-lab/README.md). It is not part of the skill, whose files are unchanged:
  - **Taken over from the Main PC, unchanged:** the launcher's script. A launcher built from the repository with
    the same paths differs from the installed one only in the recorded time of the build.
  - **Corrected in the build script,** each case reproduced with the original first: a relative path gave a
    launcher that worked in one folder only; a relative `--target` ended in an error after the launcher had been
    written; an existing launcher was replaced without a word; a launcher built with a virtual environment's
    Python would have stopped working with that environment; a Python without pip ended in a traceback; and two
    builds of the same input differed. The option for another name is gone: the launcher is always `codex-lab`
    (D195).
  - **New:** a portable guide, rules that keep built launchers and their records out of Git, and
    `test_codex_lab.py` (16 tests) with a stand-in for `codex.exe` (`tests/fakes/invocation_probe.py`).
  - Tested offline only. The installed launcher was neither started nor changed. What needs the real Codex CLI is
    in the [test plan](docs/test-plan.md), T6.
  - Full offline suite: 958 tests, 957 passed, 1 skipped (the same symbolic-link test), no failures, errors or
    warnings (942 before, plus these 16), run in parts like the last one. It ran before the last adjustments
    (D195), which changed only the build script, one of its tests and its guide. After them the 16 launcher tests
    were run again, in the working tree and from a clean checkout: all passed.
- **The installer (stage 3 of D180; 2026-12-24; D196–D199; R-INS-01, R-OPS-03).** It is in `tools/`; the skill's
  files are unchanged. How it works: [architecture.md](docs/architecture.md), section 12.
  - **A failed update no longer costs the installed skill (R-INS-01).** The old installer deleted the installed
    copy before the new one was in place. Reproduced with the released 0.11.4: with a terminal open in the skill's
    folder it deleted all 44 files, and with the last rename refused it left no skill. Now the old copy is moved
    aside, the new one is checked in its place, and the old one comes back, compared byte for byte, if a step
    fails. What an interrupted run left is recognised and mended by the next run. Two installers cannot meet.
  - **What is being installed is named (R-OPS-03).** Dry run, result and manifest give the package's version,
    commit and release tag, and say whether it is a release, a development state or modified. This is found by
    comparing contents, never from the version number. Everything but a release gives a warning.
  - **One command for a computer:** `--user --setup` looks after the skill and the `codex-lab` launcher, each by
    itself, and names what is still missing. It uses the launcher's build script as it is. A launcher that is
    current, such as the Main PC's, is left alone; one of unknown origin is never touched.
  - **Only what was verified is started or recommended (D199).** The first version asked the installed xagent about
    the policy review even when it had just refused that copy, for example because its files had been changed. It
    also recommended a launcher that it had refused. An independent review found both with synthetic input. Now
    the installed xagent is started only after the same run has verified it; otherwise the review is `not checked`.
    For a launcher that failed, only the remedy is named.
  - **Known limit (R-INS-02, backlog):** an exchange of the launcher that is interrupted in a shared folder can be
    overlooked by the next run, which then installs one in the default folder. Nothing is lost; section 12 of
    architecture.md says how to go back.
  - **Ordinary access rules.** The old installer moved a private temporary folder into place (Python makes such
    folders readable for their owner, administrators and the system only), and the installed 0.11.4 still has its
    rules. Its owner notices nothing, but other accounts could not read a skill installed in a shared project.
    Installed files now have the rules of their folder.
  - **Changed in the result:** `action` is `none` when the identical package is installed and in order (it used to
    be installed again), and a failure now carries what was found, not only its message. New are `status`, `scope`,
    `source_identity`, `package_fingerprint`, `local_changes`, `warnings`, `automatic_rollback`, `rollback`,
    `interrupted_operation`, `readiness` and `next_steps`; `previous` also names the fingerprint and the commit.
    The manifest keeps its schema (`xagent.install/1`) and gains two fields.
  - **Tests:** `test_install.py` has 17 more tests; `test_install_recovery.py` (18) and
    `test_infrastructure_setup.py` (27) are new. Tested offline only, in temporary folders. The installed skill
    and launcher were neither used nor changed. What is left for the real computers: the
    [test plan](docs/test-plan.md), T7.
  - Full offline suite, before the correction of D199: 1,017 tests, 1,016 passed, 1 skipped (the same symbolic-link
    test), no failures, errors or warnings, run in parts like the last ones. After it, the 86 tests of the installer
    and the launcher, three of them new, were run again, in the working tree and from a clean checkout: all passed.
    The complete suite was not repeated; its other files are unchanged.
- **The dedicated Codex environment (stage 5 of D180; 2026-12-24; D200–D202; R-DEP-03, R-DEP-05, R-RUN-11,
  UD-5).** The folder `.codex-cli`, which `codex-lab` and xagent's delegations share, can now be made from the
  repository, and `doctor` can judge it. What each state means for a run:
  [reference/agents/codex.md](src/external-agents/reference/agents/codex.md).
  - **A standard configuration:** [examples/codex-cli/config.toml](examples/codex-cli/config.toml) has two settings,
    the sign-in in Windows Credential Manager and the MXC sandbox, with comments. How the CLI is updated is the
    user's matter: its update check is not in the file, and an existing value is neither checked nor mentioned.
  - **The set-up makes what is missing.** `--user --setup` has a third component, `codex_environment`. It makes the
    folder and its `config.toml` if they are missing and the Codex CLI is installed. An existing file is never
    changed, also not with `--force`; what needs the user's hand is `needs attention`, with exit code 3.
  - **Every Codex run asks for the MXC sandbox itself** (`-c windows.sandbox="mxc"`). Before, a run used whatever
    sandbox the configuration named, or Codex's default. What a run may reach is unchanged.
  - **No run without a usable environment.** If the folder is missing, or its `config.toml` is missing or cannot be
    loaded by Codex, nothing is sent: exit code 6, with Health `INCOMPLETE DEPLOYMENT` or `CONFIGURATION ERROR` and
    the remedy. Before, a run without the file went ahead, and a file that Codex refused was reported as a problem
    with its sign-in answer. Other values of the two settings give one warning, and the run goes ahead.
  - **`doctor codex` reports the deployment:** the program and the package store it comes from, the environment, its
    two settings, what each run asks for, whether `codex-lab` uses the same paths, and each finding with its remedy.
    The package store of the Main PC (in `.codex-cli`) and that of Razer (in `.codex`) are both in order.
  - **A command that Codex never started proves nothing (R-RUN-11).** By its source, Codex can report a command that
    had no MXC sandbox as declined. xagent took this for a refused write: in a synthetic check, such a command
    cleared a recorded fault of the read-only boundary. Now it is a limitation of its own, `sandbox_unavailable`
    (exit code 10), and evidence for nothing.
  - **The live render check** takes the program, the environment and the sandbox from the same code as a run, instead
    of fixed paths. Its cases and pass rules are unchanged. It has not been run live since.
  - The package gains one file, `drivers/codex_environment.py` (45 files). `compat.py` changed in a few lines only.
  - **Tests:** `test_codex_environment.py` (19) is new, with five more tests in `test_infrastructure_setup.py` and one
    in `test_render_check.py`. The Codex stand-in now loads a configuration as the CLI's source does. Each test has
    user folders of its own, so that `doctor` in a test cannot look at this computer's launcher. Tested offline
    only; the live checks are in the [test plan](docs/test-plan.md), T6 and T7.
  - Full offline suite: 1,045 tests, 1,044 passed, 1 skipped (the same symbolic-link test), no failures, errors or
    warnings (1,020 before, plus these 25), run in parts like the earlier ones. The 230 tests of the nine modules
    nearest to the change also passed from a fresh copy of the repository.
  - **After the review (D203), two corrections.** A registry whose `CODEX_HOME` for Codex is missing or blank, or leads to
    the user's `.codex` (also through a junction), is now refused before anything is written there and before Codex is
    started: by a run (exit code 6), a recheck, `doctor codex`, the live render check and the set-up, which still
    installs the skill. Before, the set-up wrote there and built a launcher for it, and runs went there. And the
    set-up's working copy of `config.toml` has a unique name: the fixed one replaced and deleted a file of that name.
    Six new tests; five of them fail with the code before. The 426 tests of the 20 modules concerned pass. The complete
    suite was not repeated: the 1,045 above belong to the tree before these corrections, and stage 7 runs it again.
- **Separated from the Monitor pilot (2026-12-24, before stage 6 of D180; D204, D205).** The pilot of the DCGG LP
  Monitor is concluded. The infrastructure can be developed, tested, deployed and released without it. The skill's
  files, the installer and the tools are unchanged: only tests depended on the Monitor.
  - **Retired:** `tests/live/render_monitor_check.py`, and the optional Monitor case of the live render check with its
    folder, its authorised root and its skipped result. The five mandatory cases remain. The broker may serve the
    check's own workspace and the tracked fixture, nothing else. The pass rules lose what only that case used:
    matching in any order, captured reference files and optional cases. Every rule against a false pass stays.
  - **Tests:** four retired with the case, one new. `xagent render` now has to draw the tracked fixture exactly in the
    real Edge; apart from the Monitor script, no test compared the pixels of that path, or gave it a query or several
    images. What is no longer tested, and why: the last section of the [test plan](docs/test-plan.md).
  - **The ignored folder `pilot/`** (536 files) was moved whole to a private archive outside Agent-Lab and verified
    file by file. The backup of 2026-12-18 is unchanged. The rules in `.gitignore` stay, so that a restored copy is
    never committed. `xagent.pilot.json` and `.runtime/` stay as they are.
  - **The product boundary (D205)** is in [architecture.md](docs/architecture.md), section 1: four core
    responsibilities, complete and verifiable without any application, and the measure for new proposals.
  - The 331 tests of the 15 modules concerned were run, in the working tree and in a clean checkout without any Monitor
    material: 330 passed, 1 skipped (the symbolic-link test). The complete suite, now 1,048 tests, was not run: stage 7
    does that.
- **Portable governance (2026-12-25, before the documentation of stage 6 of D180; D206, D207; R-GOV-03, R-GOV-10,
  R-RUN-12, R-RUN-13).** Delegation no longer depends on one particular user's rules, and a message that may not have
  arrived is said again.
  - **Charter v10** is the framework that the user adopts for every agent, Claude included. Up to v9 it passed on the
    user's CLAUDE.md. One rule is gone, the protection of the owner's ArcGIS Pro installation, which is a personal rule.
    The other thirteen common rules, the roles, the reserved infrastructure, requirements and Restricted Mode are
    unchanged, word for word. One clause is new: no wish for brevity, a language or a format shortens the reply
    sections, which the monitoring reads.
  - **The global CLAUDE.md is optional.** Before, xagent refused to delegate without it. It holds the user's own
    instructions for Claude and is never sent to another agent. It is still watched: when it appears, changes or
    disappears, a review is due (exit code 12, `policy_review_required`).
  - **A file that cannot be read is never taken for an absent one (R-GOV-10):** exit code 12, `policy_unavailable`.
    Before, a review could accept an optional source in that state, and delegation then went on; none was configured.
  - **The skill:** Claude reads the common rules and follows them in all work under it. Section 6 is now the governance
    review. The first one is the user's informed adoption of the framework. After a change, Claude reads the changed file
    itself and does not rely on the open session to pick it up.
  - **A retry after a run that could not be started (R-RUN-12)** sends the complete first message again, or in a
    conversation the note that belongs to it. Before, it sent the bare brief, because the failed run's record did not
    name the charter. Runs with `--no-charter` stay without it.
  - **Restricted Mode is stated until the statement has arrived (R-RUN-12)**, at its beginning and at its end. Before, a
    message that was never sent, or whose turn failed, counted as said. The run index has two new fields for this,
    `dispatched` and `turn`; `restricted_mode_change` marks a repeated statement too.
  - **A consultation is no longer asked to check the workspace (R-RUN-13)** by the notes for a retry and for a resolved
    refusal, against its own rules. In ordinary conversations both notes are unchanged.
  - **Unchanged:** permissions, access profiles, acceptances, usage approvals, monitoring, attribution, outcomes and exit
    codes, the result schema and the registry.
  - **Tests:** `test_instruction_delivery.py` (14) is new. It compares what each stand-in received with text written in
    the test or read from the charter's file. Another new test puts a reply together from the charter's own words and
    checks what xagent reads from it. The 848 tests of the 43 modules concerned pass. The complete suite follows with the
    next change. Offline only: nothing is installed, and no real CLI was run.
- **The user's shared rules (2026-12-25, D208).** A user can now add rules of their own for every agent, in one optional
  file: `rules/papercopter-shared.md` in the Claude configuration folder. Claude Code loads it for Claude, and xagent
  sends its text to every external agent.
  - **What the rules can do:** narrow what the charter permits, and add obligations compatible with it. They never widen
    a permission, reduce an obligation or override the charter, which prevails in a conflict. xagent says so to the agent
    in front of the rules, and that the reply sections stay complete.
  - **Delivery:** after the charter in the first message of a conversation. An open conversation is told when the rules are
    new, changed or withdrawn, and told again as long as that message may not have arrived. A run with `--no-charter` gets
    none.
  - **A rule that is changed or withdrawn approves nothing.** The message says so: what was declined or waits for approval
    is done only if the follow-up asks for it, and where the user's approval is needed, only if it also says that the user
    has given it.
  - **Review:** the file is a second optional source of the governance check. Only the reviewed text is sent. If the file
    changes while a run is being prepared, nothing is sent. If it is not UTF-8 text, delegation stops (exit code 12,
    `policy_unavailable`). Files that it imports are watched, but never sent. Claude shows the user a new or changed text,
    and asks, before accepting it.
  - **Records:** `versions.shared_rules` in the results, and `shared_rules` in the run index: a digest of the rules in
    force, not their text.
  - **Unchanged:** without the file, every message is what it was before. Monitoring, attribution, outcomes, exit codes and
    Restricted Mode do not depend on it. xagent delivers the rules; it does not interpret or enforce them. Neither the
    installer nor xagent makes or changes the file.
  - **Tests:** `test_shared_rules.py` (21) is new. It compares what each stand-in received with text written in the test,
    and gives both the same series of actions and replies with and without rules. Of 14 deliberate mistakes in copies of
    the code, it notices 13; `test_instruction_delivery.py` notices the other.
  - **The complete offline suite** on the final candidate, both changes together: 1,084 tests in 54 modules, 1,083
    passed, 1 skipped (a symbolic-link test). Run in parts: 52 modules in processes of their own, 12 at a time, then the
    two render modules by themselves. Nothing is installed, and no real CLI was run.
- **A change of what is shared needs a review (2026-12-25, D210; R-GOV-11).** The governance check compared the path and
  the text of each policy file with the last review, but not the mark in `config/policy.json` that makes a file shared.
  With only the mark changed, a file that was reviewed as private would have been sent to the external agents without a
  review, or the shared rules would no longer have been sent. No version of the skill has made such a change.
  - **The check now compares the mark too**, which the current state and the reviewed baseline already record.
    `policy status` lists the file as `now shared` or `no longer shared`; if its text changed as well, both are listed.
    Delegation is held until the review (exit code 12), and Claude shows the user the text of a file that is now shared
    before accepting it.
  - **Unchanged:** nothing further is read, fingerprinted or stored. A configuration that did not change, an optional file
    that is absent, a file that is added or removed, an older review and the withdrawal of the shared rules are handled as
    before.
  - **Tests:** a new test with five cases in `test_shared_rules.py`. Four of them fail without the correction; the fifth
    is the control. The 219 tests concerned pass: ten complete modules, and the parts of two more that test the gates and
    Restricted Mode. The complete suite follows with the release candidate. Offline only.
- **Documentation, name and licence (2026-12-25, D211–D217).** No function changes.
  - **README:** it describes PaperCopter 0.12.0 for users: requirements, getting started with or without Claude's help,
    configuration, use, safety and limits, updating. Its part about 0.11.4 is retired. What stood only there has moved to
    the deployment guide, the test plan, `docs/architecture.md`, `docs/pilot-closure.md` and `CLAUDE.md`.
  - **[Deployment guide](docs/deployment.md):** new. Installation, the Codex environment and `codex-lab`, the governance
    review, updating, recovery, removal and troubleshooting, for users and for Claude Code sessions that help them.
  - **Templates:** `examples/claude/` has two optional ones, for a personal `CLAUDE.md` and for shared rules. Neither a clone
    nor the installer makes them active.
  - **Name:** PaperCopter in the help texts of xagent, the installer and `verify_install.py`, in the message that names the
    set-up, in the registry's note on Codex and in the skill's description, where mentioning PaperCopter is no request for
    an agent. The note on rendering that agents get no longer names DCGG. Technical names stay.
  - **Licence:** MIT ([LICENSE](LICENSE)). The recorded Codex help texts keep Apache-2.0, with licence and notice beside
    them. The help text of Google's `agy` in the test data is now synthetic: names, values and layout as observed,
    descriptions of our own (R-REPO-03).
  - **`CLAUDE.md` of the repository:** it begins by telling a session that helps a user apart from one that maintains
    PaperCopter, and sends the first to the deployment guide.
  - **Validation plan:** the deployment rehearsal from the public address comes before the first formal release
    ([test plan](docs/test-plan.md)).
  - **Tests:** no function changed, so the complete suite (1,085 tests) was not repeated; it follows with the release
    candidate. The 405 tests of the 17 modules that the changed texts concern were run: 404 passed, 1 skipped. One render
    test had first ended with an error at its own read of a file (R-TST-04). The guide's commands and statements were tried
    in temporary folders, with stand-ins for both CLIs. Nothing was installed, and no real CLI was started.
    After the change of agy's help text, 455 tests of 24 modules that read it or start the stand-in for agy were run: all
    passed.
- **The release candidate, verified offline (2026-12-25, D218).** No program file changes.
  - **Tests:** the complete suite from clean checkouts, once in parts and once in one process. Each time 1,085 tests, 1,084
    passed, 1 skipped (the same symbolic-link test), no failures, errors or warnings. No real CLI was run, and nothing was
    installed.
  - **Hygiene review** before the publication: three status passages that would be wrong on `main` are corrected.
  - **How the complete suite is run** is settled in the [test plan](docs/test-plan.md#t1-offline-tests).
  - Values to compare, open checks and limits: [report](docs/test-reports/2026-12-25-papercopter-0.12.0-candidate.md).
- **Published and validated on a second computer (2026-12-25 and 26, D219–D222).** The package is unchanged.
  - **Publication:** the candidate is on `main` as one combined commit, `9f9203b`, without a tag or a GitHub Release.
  - **Validation on Razer:** a fresh Claude Code session installed it from the public address, on a prepared computer. The
    regression, with nine delegations to both providers, found no release blocker. Not everything was tested, and one point
    is inconclusive: [report](docs/test-reports/2026-12-26-papercopter-0.12.0-razer-validation.md).
  - **Open findings:** R-VER-07 (a wording match counted as validation) and R-RUN-14 (an open approval that a follow-up no
    longer lists; provisional), both P2. Five smaller ones are in the backlog.
  - **README and deployment guide:** the Codex sandbox check is a step of its own. New: starting a new session and returning to
    the folder, the order of the remaining steps, what the first governance review should cover, and that Codex itself may
    write to its `config.toml`.
  - **Release sequence:** an additional real workload is no longer required. The update on the Main PC, its checks and the
    final review were still to come then.
- **In use on the Main PC (2026-12-26, D223, D224).** The package is unchanged.
  - **Update from 0.11.4** by the new set-up, with the owner's shared rules in place first and one governance review for
    charter v10. All checks planned for this computer passed, without a model call:
    [report](docs/test-reports/2026-12-26-papercopter-0.12.0-main-pc-deployment.md).
  - **Findings:** R-INS-01, R-OPS-03, R-DEP-05 and R-VER-01 are resolved. R-VER-07 and R-RUN-14 stay in the backlog.
  - **Accepted limitations of this release, not tested:** installing Python 3.13 where it is absent, making a missing
    dedicated Codex environment on a real computer, and the first sign-in to it.
  - **README:** it now tells the two meanings of the installer's `incomplete` apart by the exit code.
  - **Deployment guide:** what OpenAI's installer was once seen to do to `PATH`.
  - **Still to come then:** the final review and the tag.
- **Released (2026-12-26, D226).** The final review found no blocker. The version has the tag
  [`xagent-v0.12.0`](https://github.com/DAA1109/PaperCopter/releases/tag/xagent-v0.12.0). Its package is the one tested on both
  computers. `docs/architecture.md` (section 5) now says correctly when an agent gets the full text of the charter.

## 0.11.4: requirement tags in inline code; what the denial warning says; the live render check's pass rules (2026-12-21, branch `xagent-0.11.4` from `main` `3ef2e96`, fast-forwarded into `main` (`e9d3705`) and installed at user level (D166); tag `xagent-v0.11.4` at `e9d3705`, pushed with `main` on 2026-12-21; installed and regression-tested on Razer on 2026-12-22 (D167))

The three planned items of the maintenance cycle that followed the Razer V0–V4 validation, each
authorised by the user: findings R-RUN-01 (D162; Razer CI-7, N5), R-RUN-02 (D163; Razer X2, N3) and
R-TST-01 (D164; Razer V0 Case 2) of the Main PC independent engineering review:
[docs/assessments/2026-12-21-main-pc-engineering-review.md](docs/assessments/2026-12-21-main-pc-engineering-review.md).
The Razer evidence (which tested 0.11.3):
[docs/test-reports/2026-12-20-razer-v0-v4.md](docs/test-reports/2026-12-20-razer-v0-v4.md).
R-TST-01 and its live validation on the Main PC:
[docs/test-reports/2026-12-21-xagent-0.11.4-render-check.md](docs/test-reports/2026-12-21-xagent-0.11.4-render-check.md).
The local release and the user-level deployment, with a verified backup first (R-INS-01):
[docs/test-reports/2026-12-21-xagent-0.11.4-deployment.md](docs/test-reports/2026-12-21-xagent-0.11.4-deployment.md).
The Razer regression (D167):
[docs/test-reports/2026-12-22-xagent-0.11.4-razer-regression.md](docs/test-reports/2026-12-22-xagent-0.11.4-razer-regression.md).

- **R-RUN-01: a requirement tag in inline code was not read.** The requirement parser accepted a tag
  bare or in bold (`**[blocking]**`, `__[blocking]__`), but not in inline code. Charter v8 itself writes
  the formats as inline code, and agents copy it.
  - An item such as ``- `[blocking, current]` the source PDF is unreadable`` therefore had no tag. It
    was recorded as an unspecified, current requirement, which gives exit 10 (success with limitations).
  - A genuine current blocker in that form gave exit 10 instead of 11 (needs input), unless the agent
    also reported its task as paused.
  - Razer N5: four `` `[blocking, future]` `` items were read as unspecified and current, so the run
    ended with exit 10 instead of 0. The V4 briefs had to tell every agent not to put backticks around
    the tag.
    *Corrected 2026-12-22 (D167), from Razer's primary records:* N5 had two `` `[blocking, future]` ``
    and two `` `[optional, future]` `` items, all read as unspecified and current. N5 had two limitations
    as well, so it would have ended with exit 10 even if parsed correctly. The reproduction below, with
    only backticked future items, does go from 10 to 0.
  - Both providers were exposed, because the parser is shared. The defect predates 0.11.3.
- **Correction** (`diagnostics._TAG_RE`, read by `parse_tag`):
  - a tag may also be wrapped in one pair of single backticks around exactly the bracketed tag, for
    every importance, timing and spelling the parser already accepted;
  - a tag opened with a backtick must close with a backtick that no other follows, so a lone, doubled
    or mismatched backtick, spaces inside the code span, or a code span that also holds the item's
    text, leaves the item untagged. An untagged item counts as current, as before.
- **Unchanged:**
  - the bare form without brackets (`_SEVERITY_RE`, e.g. `blocking: ...`), which is not accepted in
    backticks, because `blocking` is also an ordinary identifier;
  - where a tag is read: only at the start of a list item's own text, never from fenced code, a
    continuation line or the middle of a sentence (0.11.3, D-2);
  - the charter (v8), the requirement semantics, the exit codes, the result schema `xagent.result/10`,
    the registry, SKILL.md, the installer and every other module of this item;
  - existing records, which are not re-parsed.
- **Tests:** `tests/unit/test_code_tags.py`, 23 tests.
  - On 0.11.3: 15 fail (54 failing assertions, counting sub-cases) and 8 pass. The 8 are the
    safeguards (malformed backticks, fenced and quoted examples, explanatory text), which must hold
    both before and after.
  - Reproduced through the adapter for both providers: a backticked current blocker exited 10, and
    the N5 form exited 10 instead of 0.
  - On the candidate: all 23 pass.
  - Full offline suite on the R-RUN-01 commit (`db465e6`): 615 tests OK, 1 skipped. The skip is the
    symbolic-link test, which needs a Windows privilege. There is one `ResourceWarning`, an unclosed
    file in an Edge render test.
  - The same suite on `3ef2e96`, with the new file added: 54 failures, all in the new file, and the
    same skip and warning.
- **R-RUN-02: the denial warning claimed more than xagent had found.** When the adapter finds a denied
  or blocked action (a `permission` limitation) and the reply gives no requirement for the current task,
  the result carries a warning to check whether the result relies on a workaround. Its text always said
  "the agent reported no requirement", which was not what xagent had found when:
  - the agent listed requirements, but only for a later stage (Razer X2, N3). Claude could suspect that
    a denial had been silently worked around, although the agent had recorded what it needs;
  - the reply had no Requirements section (for example, in a run without the charter), or there was no
    reply text at all. xagent could then read no requirement, which does not show that the agent has none.
- **Correction** (new `runner.denial_warning`, called where the warning was built). The text says what
  xagent found:
  - no reply text: "… but the agent returned no reply, so xagent could read no requirement; …";
  - no Requirements or Infrastructure requests section: "… but the reply has no Requirements section, so
    xagent could read no requirement; …";
  - only requirements for a later stage: "… but the agent reported 2 requirement(s) for a later stage and
    none for the current task; …". They are counted, and the warning is not suppressed, because a current
    need may be mis-tagged as future;
  - otherwise (the section says none, or lists only handovers or a fenced example): the 0.11.3 text,
    "… but the agent reported no requirement; …".

  Every form ends "check whether the result relies on a workaround".
- **Unchanged:**
  - when the warning appears: no error, a permission limitation and no current requirement. So there is
    none when a current requirement exists (current only, or current and future), and none without a
    denial;
  - the requirement records, handovers, limitations, outcome and exit code;
  - an agy turn ended by a denial without a reply, which still records a current blocking requirement
    (exit 11) instead of the warning;
  - the charter (v8), the requirement semantics, the exit codes, the result schema `xagent.result/10`, the
    registry, SKILL.md and the installer.
- **Tests:** `tests/unit/test_denial_warning.py`, 22 tests. For them, the fake CLIs' denial scenarios
  (`declined`, `transcript_denied`) take an exact reply when `FAKE_CODEX_RESPONSE_FILE` or
  `FAKE_AGY_RESPONSE_FILE` is set.
  - On `db465e6`: 4 end-to-end tests fail, with 7 failing assertions counting both providers: only future
    requirements; no Requirements section, with and without the charter; Codex with no reply. Each shows
    the old text. The 8 tests of the new function fail with an error, because it does not exist yet. The
    other 10 pass: the records and outcomes; current, mixed and untagged requirements; handovers; agy's
    turn ended by a denial; no denial.
  - On the candidate: all 22 pass.
  - Full offline suite on the candidate: 637 tests OK, 1 skipped (the same symbolic-link test), and the
    same `ResourceWarning` in the same Edge render test. The 23 R-RUN-01 tests pass.
  - The same suite on `db465e6`, with the new file and the two fake changes added: 7 failures and
    8 errors, all in the new file, and the same skip and warning. Every other test passes, including
    those that use the changed fakes.
- **R-TST-01: the live render check could pass without its authorised-root case**
  (`tests/live/render_sandbox_check.py`; Razer V0 Case 2). The check runs the render client inside Codex's
  sandbox. Its second case rendered the DCGG LP Monitor through `--root`, an authorised directory outside
  the workspace, and compared the captures with reference images. Both came from `pilot/`, which Git
  ignores. On Razer, `pilot/` was missing: the render failed (`not_found`), and the check still passed,
  because:
  - the comparison accepted empty sets: zero references, zero images and zero matches (`0 == 0 == 0`);
  - the overall result required that comparison, but not the case's own `ok`.

  It is a defect of the test. The render client, broker and core behaved as designed: the client
  reported the failure.
- **Correction** (test code and a fixture only):
  - a tracked fixture, `tests/fixtures/render-root`. `site/page.html` and `site/swatches.js`, a second
    file served from the same root, draw three canvases, and a fourth outside the selector.
    `expected.json` defines the expected images (size, fill and rectangles, in opaque colours whose
    channels are 0 or 255). They are computed, never captured from a render. Their colours appear only
    with the check's query, so a pass also shows that the query arrived;
  - the mandatory authorised-root case renders the fixture through `--root` (outside the check's
    workspace, as before) and compares the three canvases exactly, in order: label, size and every RGBA
    pixel;
  - the pass rules are in a new pure module, `tests/render_acceptance.py`. A render case passes only with
    a present, non-empty expected set, a successful render (`ok` and client exit code 0), exactly as many
    images as expected, each a readable file that exists, and an exact match. Image paths are read
    relative to the client's working directory;
  - each case records its own `passed`. The check passes only if every mandatory case passed: the canvas
    page, the authorised-root fixture, the missing ticket, the forged ticket and the removed spool. A
    missing or skipped mandatory case fails it;
  - the Monitor case is optional. Without `pilot/` it is reported as skipped, with the reason, and never
    counts as a pass. If it runs, it must pass, by the same rules (one to one, in any order). It never
    stands in for the fixture.
- **Unchanged:**
  - the runtime: no file under `src/`;
  - the canvas, ticket and spool checks and their rules;
  - the Codex executable and `CODEX_HOME` that the check uses (see "Not done");
  - `tests/live/render_monitor_check.py`, which checks the Monitor only and fails, not passes, without
    `pilot/`;
  - the charter, the registry, the installer and the version.
- **Not done:**
  - the Razer regression: the same check on a machine without `pilot/`, where the Monitor case must be
    reported as skipped. It needs Edge and `codex sandbox`, but no model call, and the user's approval
    (done on 2026-12-22: below);
  - the check's hard-coded Codex path (the review's third recommendation for R-TST-01, related to
    R-DEP-05) is unchanged.
- **Tests:** `tests/unit/test_render_check.py`, 25 tests. They run the check's own `main()` offline, with
  the real broker, client, request validation and ticket checks. A stand-in renderer replaces Edge, and
  an ordinary subprocess replaces Codex's sandbox.
  - On `6ecb034`, the three reproductions fail because the old check passes (exit 0, `passed: true`):
    - V0 Case 2: `not_found`, no reference match, and `all_references_matched` true;
    - a client that failed (`stale_result`) after writing two matching images;
    - empty reference and output sets. This one is synthetic: a successful render without images,
      which the real core reports as `nothing_matched`.

    Two further end-to-end tests fail the same way. The other 20 fail with an error, because the
    fixture and the pass rules do not exist yet.
  - On the candidate: all 25 pass.
  - Full offline suite on the candidate: 662 tests OK, 1 skipped (the same symbolic-link test), and the
    same `ResourceWarning` in the same Edge render test. The R-RUN-01 and R-RUN-02 tests pass.
  - The same suite on `6ecb034`, with the new test file added: 5 failures and 20 errors, all in the new
    file, and the same skip and warning.
- **Live validation on the Main PC** (2026-12-21, on the user's authorisation; Edge and `codex sandbox`,
  no model call, outputs in scratch locations):
  - Edge alone rendered the fixture exactly as `expected.json` defines it: 3 images, 317 pixels,
    0 differing, by an independent script and by the check's pass rules;
  - the check inside Codex's sandbox (Codex 0.178.0, the dedicated `.codex-cli`): exit 0,
    `passed: true`, `failed_cases: []`. The five mandatory cases passed, and the optional Monitor case
    ran and passed (5 of 5);
  - no discrepancy from the offline results;
  - persistent side effects: Codex's daily sandbox log and its start-up helper folder in `.codex-cli`.
    Nothing in the default `.codex` and no process was left behind, and the spool and render folders
    were cleaned up.
- **Razer regression** (2026-12-22, D167, on the user's authorisations; reported from Razer's closing
  report):
  - the release verified, `main` fast-forwarded to `edb36ec`, and the offline suite: 662 tests, 661
    passed, 1 skipped, the same `ResourceWarning`, as on the Main PC;
  - a verified backup of 0.11.3, then the user-level update. The installed copy verifies against the
    tag, with the same four package files changed;
  - the live render check: exit 0, `passed: true`, `failed_cases: []`. The five mandatory cases passed
    (317 fixture pixels, 0 differing), and the Monitor case was reported as skipped, without `pilot/`;
  - four live read-only runs, two per provider (Codex CLI 0.179.0, agy 1.6.1). A backticked
    `[blocking, current]` was recorded blocking and current (exit 11). After Claude supplied the
    requested file, a continuation recorded a backticked `[blocking, future]` as future (exit 0) and
    gave the correct sum;
  - status: R-RUN-01 verified offline and live on both providers; R-RUN-02 verified offline, its live
    triggering condition not observed; R-TST-01 verified live on both machines. Not a CLI compatibility
    certification: both CLI versions stay unvalidated in the registry.

## 0.11.3: D-1 and D-2, fenced code in the agent's reply (2026-12-20, branch `xagent-0.11.3` from `permission-parity` `d4ff0ab`, fast-forwarded into `permission-parity` (`504b486`) and installed at user level (D158), where 0.11.4 replaced it (D166); tag `xagent-v0.11.3` at `332a63e`)

Phase 4C follow-up authorised by the user, correcting the reply-parser defect D-1 found in Phase 4C,
and D-2, which the user's review of the first candidate (`09b6483`) asked to be established.
Details: [docs/test-reports/2026-12-20-xagent-0.11.3.md](docs/test-reports/2026-12-20-xagent-0.11.3.md),
decision D156; the Phase 4C record: [docs/test-reports/2026-12-20-phase-4c.md](docs/test-reports/2026-12-20-phase-4c.md).

- **D-1: a traceback in a code block hid the rest of the reply.** `diagnostics.split_sections` switched
  its code-block state on every line beginning with ```` ``` ```` or `~~~`, whatever had opened the
  block. Python 3.11 and later mark error locations with lines such as `~~~~~~^^^^`. Inside a pasted
  traceback, such a line switched the state off, and the block's own closing fence switched it on for the
  rest of the reply:
  - every later section (Status, Requirements, Limitations, Files changed, Commands run) was read as code
    of the section then open;
  - the code between the caret line and the closing fence was read as reply text.

  In Phase 4C this lost Neon's Requirements (one handover) and Limitations, with a false warning that
  both were missing. A blocking requirement in the same place would have been reported as success
  (exit 0) instead of needs input (11). The parser is shared, so Codex replies are equally exposed.
- **Correction** (new `diagnostics.fenced_code_lines`, linear in the reply's length):
  - a block closes only at a line that holds nothing but a run of the opener's character, at least as
    long as the opener (CommonMark);
  - a backtick fence's info string holds no backtick;
  - a tilde run followed directly by `^` is a traceback marker, not a fence;
  - an opening fence that is never closed is ordinary text, so a stray marker cannot hide the sections
    after it.

  Indentation stays unlimited, because fences inside list items are indented and the reader does not
  track Markdown containers.
- **D-2: a code example inside the Requirements section was read as requirements.** Its code lines were
  read like the section's other lines, so a list line in an example became a requirement of its own:
  - `- [blocking] ...` in a template made the run needs input (exit 11) instead of success, and SKILL.md
    then has Claude resolve the false requirement;
  - a list in YAML (`- name: x`) became unspecified requirements;
  - a code example could add a current blocking requirement to a reply whose own requirements are only
    for a later stage.

  The defect predates 0.11.3: 0.11.2 reads such replies the same way. None of the 106 recorded replies
  has code inside the Requirements section.
- **Correction** (`diagnostics.parse_requirements`, with the existing `fenced_code_lines`):
  - `split_sections` keeps the fence lines in the text of the Requirements and Infrastructure requests
    sections only;
  - `parse_requirements` pairs the fences again, and fenced code never starts an item: it continues the
    item it follows, so a command quoted in a requirement stays in its text;
  - code before the first item belongs to no requirement;
  - whether an item says "none", and its tag (importance, timing), are read from the item's own text
    before its first line of code.
- **Unchanged:**
  - section text, which still includes the code inside it, without the fence lines (the requirements
    sections keep their fence lines, which only `parse_requirements` reads);
  - the charter (v8), the registry, the result schema `xagent.result/10`, the record layout, the
    installer, SKILL.md and every other module;
  - existing records, which are not re-parsed.
- **Tests:** `tests/unit/test_reply_fences.py`, 34 tests (22 for D-1, 12 for D-2).
  - On 0.11.2: 22 fail and 6 error (they call the new function); 6 baseline tests pass.
  - On the first candidate `09b6483`: the 9 D-2 tests that check the defect fail; every other test
    passes.
  - They cover the recorded Phase 4C reply (sanitised fixture), tracebacks inside and outside blocks,
    requirements and needs input after a traceback, code examples that must not yield requirements
    (outside and inside the Requirements section), commands quoted in a real requirement, ordinary
    fences, and both providers through the adapter.
  - Both fake CLIs gain a `response_file` scenario.
- **Verified offline:**
  - the full suite: 592 tests OK, 1 skipped (558 + 34);
  - Phase 4C's reproduction script: identical to its archived output on 0.11.2, all sections on 0.11.3;
  - a replay of all 106 recorded replies (61 Neon, 45 Codex) with both parsers: only the Phase 4C
    reply differs, and no recorded outcome changes; with the D-2 correction added, no reply differs
    from the first candidate;
  - D-2's re-pairing within a section equals the whole reply's pairing in 200,000 random replies
    (181,044 requirements sections, 41,936 of them with code);
  - an isolated rehearsal of the update of `332a63e`, 35 of 35 steps: an existing 0.11.2 user-level
    deployment, with its governance baseline and run history, updated in place; settings and records
    byte-identical; policy still consistent; D-1 corrected through the installed copy with the
    archived Phase 4C results; D-2 corrected through the installed copy for both providers; rollback
    to 0.11.2 and forward again. The first candidate `09b6483` passed the same rehearsal without the
    D-2 steps, 27 of 27.

## 0.11.2: deployment preparation, G1 and G3 (2026-12-20, branch `xagent-0.11.2` from `permission-parity` `06f16e7`, fast-forwarded into `permission-parity` (`afc59aa`) and installed at user level in Phase 4B; Phase 4C: partially verified, defect D-1 corrected in 0.11.3, which replaced it at user level; tag `xagent-v0.11.2` at `302e95c`)

Phase 4A follow-up authorised by the user: resolve gaps G1 and G3 of the Phase 4A report before the
user-level installation. Details: [docs/test-reports/2026-12-20-xagent-0.11.2.md](docs/test-reports/2026-12-20-xagent-0.11.2.md),
decisions D154 and D155; installation record [docs/test-reports/2026-12-20-phase-4b.md](docs/test-reports/2026-12-20-phase-4b.md).

- **G1: a run continues only in its own project.** `continue` and `retry` (foreground, `--background`
  and `--dry-run` alike) now check the caller's project before anything else is launched or written.
  A call from the run's workspace or a subfolder of it (the same Git top level) works as before. From
  another project, a nested repository, a folder outside any repository, or when the current folder
  cannot be established, the call is refused with `workspace_mismatch` (exit 2): nothing is launched,
  and the run, its conversation and `runs.jsonl` are unchanged. The message names both places and how
  to correct the request. A new `--workspace DIR` on both commands permits intentional cross-project
  work: it must name the run's recorded workspace (compared case-insensitively on Windows, after
  resolving), and a conflicting one is refused even from the run's own project, so a run never moves.
  The check reuses the workspace resolution of `run` (now split into `git_top` and
  `resolve_workspace`).
- **G3: the permission guidance.** SKILL.md §3 no longer names the pilot's wildcard rule. When a
  persistent Bash rule is needed, Claude asks for exactly
  `Bash(py -3.13 -I "${CLAUDE_SKILL_DIR}/scripts/xagent.py" *)`, the skill's own `allowed-tools`
  form, with the installed folder written out as Claude Code substitutes it, and never suggests a
  wildcard path or another copy's rule. SKILL.md §3 also tells Claude how to handle
  `workspace_mismatch`: work out the intended project, never copy the recorded path into
  `--workspace`.
- **Unchanged:** the charter (v8), the registry, the result schema `xagent.result/10`, the record
  layout, `run`, `list` (G2: all projects, kept), the installer and Agent-Lab's settings.
- **Verified:** 9 new offline tests (`tests/unit/test_workspace_guard.py`; 7 fail on 0.11.1), the full
  offline suite, and an isolated user-level rehearsal of the candidate: install, integrity,
  governance, G1 through the installed copy, rollback to 0.11.1 and forward again.

## 0.11.1: Phase 3A stabilisation (2026-12-20, branch `phase-3a-stabilisation`, merged into `permission-parity` as `b7eb6e7` and installed at project level in Phase 3B; tag `xagent-v0.11.1`)

General-purpose infrastructure maintenance authorised by the user (Phase 3A). Branched from
`permission-parity` (`a209a95`). Details: [docs/test-reports/2026-12-20-phase-3a.md](docs/test-reports/2026-12-20-phase-3a.md),
decision D152.

- **Render broker heartbeat on Windows** (R2-1; 19 warnings in round 5): the cause is reproduced.
  Windows refuses to replace `broker.json` ("Access is denied") while another process has it open, and
  the agent's client reads it once a second while it waits. Only that replace is now tried again,
  after pauses of 0.02, 0.05, 0.1 and 0.2 s; a render is never repeated. A failure of every attempt
  still appears in `render.warnings`, and the temporary file is removed. Limits, checks, isolation,
  time limits and cleanup are unchanged.
- **Refusal hint for an image above the ceiling** (R5-4): worded by capture type. An element or canvas
  capture is taken within the viewport, so it is no longer offered as a way round the bound; the hint
  names the largest viewport at the requested scale (2048 x 2048 at scale 2).
- **Documented, not changed:** xagent never reads agy's per-invocation logs, so two agy processes
  sharing one log (DCGG-Monitor Phase 2B) cannot affect a run's conversation, figures or attribution
  (`reference/agents/neon.md`).
- **Verified** (candidate commit `1a5ad70`): 549 offline tests; the broker browser probe; a heartbeat
  stress against 0.11.0; an isolated project-level installation checked file by file against the
  commit; and one live Neon call through it, which settled agy 1.6.1's checks 1 and 6. Check 4 stays
  open and the registry is unchanged. Result schema `xagent.result/10` and the record layout are
  unchanged.

## 0.11.0: background exit mode, read-only cache diagnostics (2026-12-19, branch `status-cache-maintenance`, merged into `permission-parity` and installed)

Harness maintenance authorised by the user after the round 4 follow-up investigation (D140). Branched
from `permission-parity` (`b0c4b08`, 0.10.0 with the investigation record). No model call. Reviewed by
the user, corrected and extended (below, "Review follow-up").

- **Background exit mode** (D140 Option A, D141): `--background` on `run`, `continue` and `retry`. The
  process then exits 0 for the semantic codes 0, 10 and 11 (a valid result, the agent's turn ended), so
  Claude Code's background notification no longer calls such runs "failed"; incomplete work (13),
  refusals before the run (2, 3, 12), genuine failures (1, 4-8) and interruption (130) keep their
  non-zero status. The result's `exit_code`, outcome, requirements, limitations, governance and
  coordination alerts are unchanged; the new field `process_exit` records the mode and the process
  code. Without `--background` nothing changes. Continuations and retries do not inherit the mode.
- **Cache diagnostics** (D140 item 3, D142): after each run, read-only from the CLI's own records,
  the run's and the conversation's request count, cached and uncached input, output, token-weighted hit
  rate, low-cache requests (under 50% cached) and their uncached input, severely low-cache requests
  (under 10%), streaks and recovery, each low-cache request with the facts the records show beside it,
  unavailable fields marked, and a check against `token_accounting.run` (`cache_diagnostics`,
  `xagent.cache/1`; the run's requests in `cache_requests.jsonl`). Usage alerts carry the
  conversation's low-cache context. Nothing is subtracted from the threshold figures; the H3 formula
  and thresholds are unchanged. New module `cache`; request readers for agy (transcript) and Codex
  (main-thread rollout: only usage records are decoded).
- **Codex rollout paths of resumed threads** (D143): Codex records them in the Windows extended-length
  form (`\\?\C:\...`), which the containment check did not recognise as inside `CODEX_HOME/sessions`,
  so they were refused. They are now compared as the same location; paths outside stay refused. The
  H3 subagent reader shares the check (none of its recorded readings was affected).
- **Finding, not changed** (D144): the `codex exec` stream leaves the context-compaction request out of
  the usage it reports, while the rollout's thread totals include it (both recorded compactions; 4,048
  and 3,313 threshold tokens). Open for the user's decision.
- Read-only replays: `tests/live/replay_exit_status.py` (process exit status of all recorded runs and
  the 46 background notifications) and `tests/live/replay_cache.py` (all recorded conversations; the
  passive cache study's tables, D145).
- Result schema `xagent.result/10` (additive). Offline suite: 529 tests (43 new).

**Review follow-up** (the user approved Option A and the diagnostics, decided D143 and D144, and
authorised desktop-size rendering; no model call):

- **Codex images and tool association corrected** (D146). In code mode Codex views images inside its
  `exec` tool, so the rollout never names `view_image`; the image is an `input_image` item in the call's
  output record. The reader now counts those items (by pattern, without reading content) and gives each
  request the calls whose results it received (the calls are recorded before a response's usage record,
  their outputs after it; checked on all 659 request gaps). A reader that cannot observe images reports
  `null`, never 0. agy counts only media with an image `mime_type`. Records: 575 Codex image items
  (567 `view_image` calls; one run has 8 more items than calls, origin unverified). D145's statement that
  Codex viewed no images is corrected where it stands.
- **Run start apart** (D146): `cache_diagnostics.run_start` (new or resumed conversation, the pause
  before it) and `within_run`, so round 5 can tell cache use within a run from resumption after
  coordination with Claude.
- **Containment confirmed and hardened** (D143, D148): a path is resolved and compared in its ordinary
  form; network, device and other-drive paths are refused before they are resolved; both readers open
  the checked path. Tested with extended-length paths outside `sessions`, `..` escapes and a real
  junction.
- **Compaction request** (D144, D149): the H3 accounting is unchanged, as the user decided. The omitted
  request stays absent from every later continuation's total (measured in both conversations); the
  accounting check now names it (`explained_by`) and warns apart. Request-level accounting is recorded
  as a future consideration for the Monitor's usage analytics.
- **Run reconciliation**: of 63 recorded runs, the two outside the checks were deliberate invalid-model
  tests that ended before any model request.
- **Render broker: desktop sizes** (D147, separate commit). Viewports up to 3840 x 2160 (either
  orientation), within a device-pixel ceiling of 4096 a side and 4096 x 4096 in all (0.10.0's maximum),
  so no combination of sides and scale exceeds what was allowed before. Sizes are checked before any
  path is resolved; an element too large for the ceiling is now refused before it is captured (before,
  a tall element at scale 2 could be rendered to 102 megapixels and refused only afterwards). Defaults
  unchanged. Measured: the Monitor at 4K in 1.8 s and 440 MB, a worst-case page in 4-6 s and 712 MB;
  three simultaneous 4K renders end cleanly. What the model then sees differs by provider (Codex: up to
  6000 pixels a side, from its source; agy: at most 2000, documented and observed).
- Offline suite: 545 tests (16 new: 10 cache and containment, 6 render), OK with 1 skip as before.
- **Merged and installed** (D150): `status-cache-maintenance` merged into `permission-parity` with
  `--no-ff` (`7c6bdfd`) and installed at project level (43 files, every hash equal to the source and
  the manifest). Governance check consistent; `doctor neon` and `doctor codex` healthy; a 4K render
  and a refused oversized request through the installed copy. Offline suite on the merged branch: 545 tests, OK (1 skipped).

## 0.10.0: H7 directory access, H3 native subagent usage, H6 render broker (2026-12-18, branch `h7-h3-h6-maintenance`)

Harness maintenance, authorised by the user after the H6/H7/observability assessment (D115-). Branched
from `permission-parity` (`76248f3`, 0.9.0). Three live Neon calls (H7 N1-N3), no live Codex call, no
rendering-specific model call. Approved after the integration review (D133-D136), merged into
`permission-parity` (`ddcb449`, `--no-ff`) and installed at project level (D137); `main` unchanged.

- **H7, directories granted on a continuation (agy):** diagnosed live on agy 1.6.0 as agy's
  continuation behaviour: the resumed terminal sandbox mounts read-write only the conversation's original
  directories (D116). Fix: on continuations of write-capable sandboxed profiles the agy driver adds
  session-only `write_file(<dir>)` allow rules for exactly the workspace and the run's additional
  directories to the profile's `--settings` (D117); validated live (N3). New conversations and the
  read-only profile are unchanged.
- **Refused writes behind exit code 0** (both drivers): structural error signatures in a normally
  ending command's output become a `permission` limitation with basis `command_output` (D118).
- **Sandbox bypass visibility (agy):** `transcript.sandbox` records every `run_command`, every
  `BypassSandbox` request and its outcome; a request that was not denied gives a warning and a
  `sandbox_bypass` limitation (D119). The Environment section tells Neon to check terminal-written files
  and not to request execution outside the sandbox (the charter's common rule).
- `tests/live/h7_fixture.py` and `tests/live/h7_probe.py`: the disposable fixture, host-side responder
  and verification, and the sandbox probe used for H7 and the H6 file-exchange check.
- **H3, native subagent usage** (D121-D122): read-only provider readers (`xagent_lib/readers/`:
  `codex_threads`, `agy_children`) read every descendant's model, effort and cumulative usage from the
  CLI's own records after each run; `token_accounting.subagents` and `.combined` (`xagent.tokens/2`)
  keep the agent's own, the subagents' and the combined figures apart, with an explicit status and
  lower bounds; agy's `invoke_subagent` children are checked per conversation to be outside agy's
  totals; the chain sums combined figures. Drivers gain `read_subagents`. Both fake CLIs record
  subagents (`subagents` scenarios; the fake Codex keeps a state database in its test `CODEX_HOME`).
- **Two-tier usage thresholds** (D123): `usage_review` at `conversation_threshold_tokens` (1,000,000)
  and `usage_limit` at the new `conversation_limit_tokens` (2,000,000), on the combined conversation
  figure, replace `high_usage`. `continue`/`retry` past a tier need `--usage-review` or
  `--usage-approved` (recorded; exit 3 `usage_review_required`/`usage_approval_required` otherwise);
  `--usage-limit` sets a task's approval threshold; `run` warns about a fresh conversation under a label
  whose earlier conversation reached a tier. Result schema `xagent.result/9` (D124).
- `tests/live/replay_usage.py --subagents`: the per-conversation comparison of all recorded runs.
- **H6, render broker** (D126-D132): `run`, `continue` and `retry` take `--render` (develop access;
  continuations of a rendering run keep it). xagent then runs a run-scoped broker (`xagent_lib/render/`)
  that renders pages with headless Microsoft Edge outside the agent's sandbox, on requests the agent
  writes with the client `dcgg_render.py` into the spool `.dcgg-render/<run-id>/`; the agent inspects
  the PNG images with its own tools. Requests are validated by the broker (untrusted workspace side,
  canonical paths, bounds, the run's ticket); the browser runs with Chromium's sandbox, a throwaway
  profile, DevTools over pipes, no network (three layers) and a job object. Results cannot be mistaken
  for older ones. Records: the run's `render.jsonl` and the result's `render` field. The spool is
  ignored by Git and by change attribution. Exit codes: `render_unavailable` (4), `render_failed` (8).
- `xagent render`: Claude's own renders, with the same checks and isolation (D129); logged in
  `<records>/render/direct.jsonl`.
- `process`: the Windows job object takes memory and process limits.
- **Review before integration** (D133-D136): xagent never opens a network or device path while it
  resolves a path, and checks each link's target before following it (a page could have made it open
  `\\host\share`); requests are signed with the ticket (HMAC-SHA-256) instead of carrying it, so the
  ticket never enters the shared spool; render spools are never served to a page; the agent note asks
  the agent not to print the ticket. `test_render.py` gains tests for each, including a real page
  trying 14 ways to read synthetic files outside its root.
- Tests: `tests/unit/test_render.py` (36: validation, spool protocol, the real Edge's captures,
  isolation and bounds, cleanup, runs, direct mode), `tests/pngdecode.py`; the fake agy's `render`
  scenario runs the client from its sandbox-less stand-in. Checks with Edge and no model:
  `tests/live/render_monitor_check.py` (the Monitor's deterministic studies against the reference
  captures, direct and through the broker) and `tests/live/render_sandbox_check.py` (the client inside
  Codex's MXC sandbox via `codex sandbox`).

## 0.9.0: requirement timing (H1) and provider-neutral token accounting (H3) (2026-12-18, branch `h1-h3-maintenance`)

Harness maintenance, authorised separately (D104–D113). Offline only: no live Codex or Neon call.
Branched from `permission-parity` (`baad3d7`, 0.8.0). Approved with amendments (D112), merged into
`permission-parity` (`5758e8a`, `--no-ff`) and installed at project level; charter v8 accepted in the
governance review; `main` unchanged.

- **H1, requirement timing (charter v8):** a requirement's importance (`blocking`, `quality`,
  `optional`; `handover`) and its timing (`current`, `future`) are independent. Only current
  requirements decide `needs_input` (exit 11) and `success_with_limitations` and count towards the
  `repeated_requirement` alert; future ones are recorded (`requirements[].timing`, `timing_basis`,
  `tag_note`; new `requirement_summary`; index `future_requirement_severities`). Timing is taken only from
  the agent's tag; a tag without one counts as current, never inferred from wording. A completed run with
  untagged blocking items gets a warning. Replay of all 41 recorded runs
  (`tests/live/replay_requirements.py`): no outcome differs from the 0.8.0 rules. Policy acceptance of
  charter v8 is deferred to the reinstall (D106).
- **H3, provider-neutral token accounting** (`tokens`): threshold tokens = uncached input + output for
  every provider (cached input excluded, reasoning counted once), from each driver's declared usage
  semantics (Codex: input includes cached, from the 0.178.0 source; agy: input excludes cache reads,
  observed). New result field `token_accounting` (`xagent.tokens/1`) per run and per conversation, with
  the original statistics; the CLI's `usage` object is unchanged. `high_usage` now compares the
  conversation's threshold tokens with `coordination.conversation_threshold_tokens` (default 1,000,000,
  replacing `chain_tokens`, which is refused); `--usage-alert TOKENS` on `run`, `continue` and `retry`
  for one task's conversation; chain `threshold_tokens`, `threshold_unknown_runs`; index
  `threshold_tokens`, `conversation_threshold_tokens`. Replay of the recorded runs
  (`tests/live/replay_usage.py`): no conversation reaches the new default (largest 697,423, Neon);
  the old rule alerted in 5 conversations.
- **Review amendments (D112):** 1,000,000 approved; the temporary pilot thresholds retired. Charter v8's
  current-quality rule now allows a workaround only where the user has already authorised the
  trade-off (previously also "or Claude"). The skill: exit 11 is coordination with Claude; quality
  requirements are resolved within existing authorisations, technically equivalent alternatives on
  evidence, no unauthorised quality reduction; future requirements are revisited at the next stage.

## 0.8.0: change attribution during concurrent work, H5 (2026-12-17, branch `h5-attribution`)

Harness maintenance, authorised separately from the Monitor pilot (D95–D102). Offline only: no live
Codex or Neon call. Branched from `permission-parity` (0.7.0); approved and merged into
`permission-parity` (`7da7185`), installed at project level in Agent-Lab; `main` unchanged. H5 is
complete, subject to validation in the next suitable real collaborative task (D102). agy 1.6.0, an
automatic update since the pilot, is not yet validated (validated: 1.5.32).

- **Root cause of H5:** 0.7.0 counted a changed path as the agent's when any of its forms, including
  the bare file name, appeared in the agent's evidence text; tool outcomes were ignored (a declined
  `git commit` counted), and the agent's report alone was full attribution. Concurrent agents were
  credited with each other's `layout.json`, `study.js`, `README.md` and `NOTES.md`.
- **Attribution 2** (`attribution`, `pathmatch`): drivers produce actions with outcomes (Codex: the
  event stream's `file_change`, `command_execution` and MCP items; Neon: transcript tool calls paired
  with their result steps). Classes `agent`, `possible`, `unattributed`, `unknown`; canonical path
  comparison (NFC, normalised separators and quoting, case-insensitive on Windows, working directory
  and `cd` resolved); read-only command parts dropped; folders count only strictly inside an
  authorised directory, narrowed to the subfolders the same text names; report entries count by path,
  never by bare name, and only the part of a line naming the change; failed or declined modifications
  kept as attempts; evidence of each decision kept in the record (`files`, with `named` and `match`).
- **Concurrent runs** (`concurrency`): at the end of a run, the xagent runs that overlapped it and the
  files they also claim, within the same project (`concurrent_runs`, `concurrent_claims`, `overlap`:
  `shared` or `ambiguous`);
  new command `xagent changes RUN_ID... [--only]` combines finished records per file. Records from
  before 0.8.0 are listed, their claims not used. No locks, worktrees or filesystem monitoring.
- **Tool-result pairing (review, D100):** agy records no tool-call identifiers, so Neon's results are
  tied to their calls by order, checked first (count, numbering, result kind, the path a result names);
  an inconsistent step, or results of different outcomes that could have been exchanged, leave the
  outcome `unknown`, so the file is at most `possible`. Evidence entries record `pairing` (`id` for
  Codex; `path`, `single`, `order`, `unpaired`, `ambiguous` for Neon); Neon's transcript summary counts
  them (`pairing`, `unpaired_steps`, `pairing_problems`). The pilot's attribution is unchanged.
- **Neon subagents:** a run in which they worked has an incomplete record (their conversations are
  separate), so unexplained changes are `unknown`, with a warning (as Codex since 0.6.0).
- **Governance:** unchanged rules; an unattributed infrastructure change stays visible as a warning
  ("check before crediting it"), `possible` and `unknown` ones are limitations.
- **Schema:** `xagent.result/7`, `xagent.attribution/2`; `path_basis` values `file_edit`, `command`,
  `tool`, `record`, `self_report` (was `tool_call`, `self_report`).
- **Tests:** `test_change_attribution.py`, `test_concurrent_attribution.py`, `test_agy_pairing.py`; both fake CLIs gained a
  step-plan scenario for concurrent work. `tests/live/replay_attribution.py` replays the attribution of
  recorded runs read-only ([test report](docs/test-reports/2026-12-17-h5-attribution.md)).

## 0.7.0: operational permission parity (2026-12-17, branch `permission-parity`)

Applies the user's decisions after Stage 3 (D89–D94). Offline only: no live Codex or Neon call; the
three-agent pilot (test plan T5) is proposed, not run. `main` holds the validated Stage 3 baseline.

- **Terminal network** for both agents through their CLIs' own per-invocation settings, without
  disabling a sandbox or bypassing approvals (D89). Codex `develop`:
  `-c sandbox_workspace_write.network_access=true` (local `codex sandbox` probe: HTTPS works; writes
  outside the workspace and `.git` still refused). Neon, both profiles: the session-only
  `--settings {"permissions":{"allow":["read_url(*)"]}}`, which agy documents as opening its sandbox's
  outbound network and which lets Neon read web pages headless (accepted by agy without a model call;
  live effect to be confirmed). The agy driver allow-lists `--settings`; both drivers' environment
  notes state the network each profile has.
- **No automatic approval reviewer** (D90); requirement reporting and resolution unchanged.
- **Change tracking in additional directories**, with the workspace's evidence and attribution rules,
  per directory (`workspace_changes.additional_dirs`): Git-limited snapshots inside repositories,
  metadata only (no file contents) outside Git. The orchestration system's own folders count as
  reserved infrastructure wherever they are (D92).
- **Directory synchronisation:** `continue` and `retry` add directories that Claude's settings
  authorise since the task began (announced; recorded as `inherit_dirs`); `retry --add-dir`; the skill
  passes a directory granted to one agent to the others (D91).
- **Charter v7:** each harness decides for itself whether to use its native subagents and chooses
  their models and efforts; optional; cross-harness participation still needs the user (D93).
  Governance consistency review recorded (governance.md §7.5).
- **Result schema** `xagent.result/6`; xagent 0.7.0 (D94).
- **Docs:** governance.md §2.4 lists what still differs between the agents, by origin; architecture,
  references and the three-agent pilot proposal (test plan T5).

## 0.6.0 (continued): Codex Stage 3 live tests (2026-12-17, branch `codex-integration`)

9 live Codex calls (of 11 authorised), 0 Neon calls; details in
[docs/test-reports/2026-12-17-codex-stage-3.md](docs/test-reports/2026-12-17-codex-stage-3.md).
Decisions D84–D88. The version stays 0.6.0 (not yet merged).

- **Usage on resumed Codex threads** is cumulative in `codex exec`; the driver now reports it as
  conversation usage and the runner subtracts the previous run's totals (D84).
- **Subagents' tokens** are not in a Codex run's usage; the subagent warning says so (D85).
- **Codex timeout** without a grace period: `codex exec` has no timeout of its own (D86).
- **Usage after a run that recorded none** (for example a timeout) carries a warning naming that run (D87).
- **Docs:** Codex reference and skill status updated with the live findings; the driver's SOURCE and
  ASSUMED marks reviewed.
- **Tests:** 305 offline tests.

## 0.6.0: Codex Stage 2, the Codex driver (2026-12-17, branch `codex-integration`)

Applies the user's Codex Stage 2 instructions. Decisions D71–D83. Offline only: no live Codex or Neon
call was made; live validation is Stage 3, after review. `main` is unchanged.

- **Driver contract (refactor, no behaviour change for Neon):** drivers turn their CLI's output into a
  normalised `AgentReport`; the runner is agent-neutral. agy's transcript reading moved to
  `drivers/agy_transcript.py`. Neon differential check: 42 fake-agy scenarios identical.
- **Generic capabilities:** output recorded as it arrives (`stdout.raw`, `stderr.txt`,
  `stdout.times.jsonl`), kept after timeouts, interruptions and a stopped adapter; Ctrl+C or Ctrl+Break
  gives exit 130 (`interrupted`); a start notice on stderr; `show --part stdout-times`; registry
  `environment` and `environment_remove` (values never recorded); `%VAR%` in executables; prompts on
  stdin; `Driver.preflight`; `Driver.error_line`.
- **Reasoning effort:** registry `efforts` and `default_effort`, `run --effort`; refused, never
  replaced, when the model does not allow it; inherited and re-checked by `continue` and `retry`.
  Field `effort` in results (schema `xagent.result/5`), invocation records, dry runs and the run index.
- **Codex driver** (`drivers/codex.py`, `drivers/codex_events.py`) and registry entry `codex`: the
  trusted `codex.exe` with an isolated `CODEX_HOME` and without API-key variables; ChatGPT sign-in
  checked before each run (`forced_login_method` evaluated and not used: it deletes the sign-in on a
  mismatch); `codex exec --json --strict-config`, prompt on stdin, `resume` after every option;
  sandbox profiles without network; stream reading for status, final message, per-run usage, declined
  actions (kept visible after success), refused writes, failed file changes, MCP refusals, model
  reroutes, subagents (ids, parents, states, arrival times; model, effort, usage marked unavailable),
  web searches and the to-do list. `.codex` reserved as agent configuration.
- **Skill:** agent-neutral wording, Codex listed as offline-validated only, `--effort`, declined actions
  after success; `reference/agents/codex.md`; `reference/adapter.md` for 0.6.0. The charter is
  unchanged.
- **Tests:** 303 offline tests (220 before), with `tests/fakes/fake_codex.py`.

## 0.5.0: Phase 3, the delegation skill (2026-12-16, branch `phase-3`)

Applies the user's Phase 3 instructions (governance, data, accountability, consistency checking,
natural-language delegation, coordination). Decisions D49–D67. Accepted by the user on 2026-12-16
as the stable pilot baseline for Phase 4 (D68–D70: governance refinement approach, production
deployment requirements, baseline).

- **Skill:** `SKILL.md` with explicit-only activation, the governance summary, adapter use, procedure,
  automatic resolution and resumption by exit code, consistency review, shared workspace and Git, and
  the accountability report. `reference/`: patterns, brief template, adapter interface, governance
  rules, Neon's provider facts. Installed at project level in Agent-Lab with `tools/install.py`.
- **Charter v5:** Claude's organisational duties and delivery accountability; the orchestration
  system and agent deployment reserved, reassignable only by the user; provider-neutral data rule;
  common rules aligned with the global CLAUDE.md after the initial consistency review; plan before
  substantial changes; `[handover]` tag.
- **Charter v6:** work the brief assigns to someone else is not a limitation when the agent leaves it
  to them (end-to-end run). Recorded through the consistency review at 22:18 UTC.
- **Governance consistency check:** SHA-256 of the global CLAUDE.md, its `@` imports and the charter
  against the reviewed baseline before every `run`, `continue` and `retry`. Exit 12
  (`policy_review_required` or `policy_unavailable`). `policy status` shows diffs; `policy accept
  --review-note` records a review.
- **Data authorisations:** `data-auth grant/revoke/list/check`, scoped by path or category, provider
  and expiry, with the user's own words.
- **Records folder:** the pilot marker `xagent.pilot.json` makes every pilot command, `doctor` included,
  use `Agent-Lab/.runtime`.
- **Outcomes:** new `incomplete` (exit 13). `[handover]` items are reported apart from requirements and
  never affect the outcome.
- **Coordination:** `continue --purpose follow-up|requirement-resolved|permission-resolved`; `retry`
  (retryable failures only; refused after a repeated failure unless forced). Chain totals and
  coordination alerts (repeated failure or requirement, no progress, long chain, high usage), with
  thresholds in the registry.
- **Diagnostics:** the CLI version of each run is compared with the validated versions, with
  recommended targeted checks. Per-file attribution basis (`tool_call` or `self_report`); read-only
  commands are no evidence.
- **Prompt handling:** the `develop` profile passes `--disable-slash-commands` again (agy expanded a
  `/plan` line in the middle of a brief, live P3-L1); `read-only` runs warn about lines starting with
  `/`; a prompt starting with `!` is guarded like `/`. The Environment section of `read-only` runs says
  that agy's plan mode refuses every terminal command (live P3-L2).
- **After the end-to-end run:** the permission heuristic needs a past tense ("was rejected"), so a
  description of validation code ("invalid values are rejected") is no longer read as a refused
  action. The skill's consistency review changes the skill's source and reinstalls it, never an
  installed copy. The fake agy has a dependency scenario (`toml_export`) for the mechanics test.
- **Permissions:** the skill says that its own permission for the adapter ends with the turn that
  loaded it, and that a refusal in a later turn is reported (the settings rule is required).
- Result schema `xagent.result/4`. 220 offline tests (159 before).

## 0.4.0: governance revision (2026-12-16, branch `governance`)

Applies the user's governance principles of 2026-12-16 (`docs/governance.md`, decisions D41–D48).

- **Charter v4:** roles (Claude's duties are organisational and give no technical superiority; the
  agent's role is set in the brief; it uses its own judgement, tools and subagents); common rules that
  bind every agent, Claude included ("where Claude would need the user's approval, report a
  requirement"); the reservation limited to the development environment's infrastructure, with a
  project's own deliverables (backend, databases, infrastructure code, CI pipelines, containers) named
  as open to every agent; the user may assign a reserved task in the brief; the research-data rule in
  the user's wording; deliberately deferred actions go under Requirements, not Limitations.
- **Detection:** reserved infrastructure is reported by category (agent configuration, Git
  configuration, dependencies, development environment, shared tooling). `.github/` is no longer
  flagged. Project manifests (`pyproject.toml`, `package.json`, `setup.py`, `setup.cfg`) changed by the
  agent give a warning to check their dependency sections instead of a governance limitation.
- **Environment section:** lists the project's instruction files (`CLAUDE.md`, `.claude/CLAUDE.md`,
  `AGENTS.md`, `GEMINI.md`). agy's notes are labelled as limits of the CLI, not rules of the user, and
  say that Claude can do a blocked step; the rule against circumventing them moved to the charter.
- No change to access profiles, flags, the result schema (`xagent.result/3`) or the command line.
- 159 offline tests (150 before).

## 0.3.0: Phase 2 live tests (2026-12-16, branch `phase-2`)

Changes driven by 13 live calls to Neon (agy 1.5.32); details in
`docs/test-reports/2026-12-16-phase-2.md`.

- **Plan mode fixed:** `--disable-slash-commands` removed; it made `--mode plan` ineffective. A brief
  starting with `/` gets a guard line instead.
- **Soft denials:** a turn that agy ends without a reply after an auto-denial now gives `needs_input`
  (exit 11) with a blocking requirement (section `agent CLI`) naming the denied action. agy's
  `denied_actions` field and its stderr notice are recognised; overlapping heuristic matches count once.
- **Proactive parity:** the Environment section names the base interpreter by path and states the
  agent's own limits (driver hook `environment_notes`; for agy's sandbox: no network, no other profile
  files, no Git writes, no `py` launcher; a refusal ends the turn). Charter v3: do not attempt an action
  you expect to be refused; report a requirement and pause instead.
- **Attribution:** evidence is the path and command arguments of state-changing tool calls; file text,
  tool output, tool summaries and read-only tools are not evidence.
- **Tool errors** without a sign of denial are counted in `transcript.tool_errors`, not reported as
  limitations.
- **Usage:** `usage` is the run's own (continuations subtract the conversation's previous totals);
  `conversation_usage` and `timing.agent_s_scope` added. Result schema `xagent.result/3`.
- **Errors:** "not recognized as a known model" → suspected cause `model`; `DEADLINE_EXCEEDED` →
  `timeout`. A failed run no longer repeats stderr in its warnings or warns about a missing transcript
  when no conversation was started.
- **Processes:** agy's self-updater (`--bg-updater`) is left running at cleanup; leftover processes
  record their command line.
- The fake agy writes the observed transcript format and cumulative usage. 150 offline tests (126 before).
- Live-test tooling: `tests/live/` (setup scripts, summariser, the 13 briefs).

## 0.2.0: Phase 1.5 (2026-12-16, branch `phase-1.5-refactor`)

- **Structure:** `xagent.py` is now a thin entry script; the code is in the `xagent_lib` package
  (common, drivers, config, process, diagnostics, governance, workspace, storage, runner, cli). The CLI
  and its behaviour were preserved; the split was mechanical. No bytecode is written into the skill folder.
- **Requirements (charter v2):** Status and Requirements sections; `[blocking]`, `[quality]`,
  `[optional]`; pause before an inferior workaround. New outcome `needs_input` (exit 11) and
  `outcome_reasons`. Result schema `xagent.result/2`: `task_status`, `requirements` and
  `outcome_reasons` replace `infrastructure_requests`.
- **Workspace parity:** Claude's `additionalDirectories` passed to the agent (`--no-inherit-dirs` to
  switch off); an Environment section in the first prompt; `continue --add-dir`.
- **Attribution:** governance findings only for changes with evidence of the agent's action (or when
  the transcript is unavailable); concurrent changes reported as unattributed. Files committed during
  a run are now included.
- **Processes:** `leftover_processes` records what the job ended when the agent CLI finished.
- **Review fixes:** kill failures, `doctor` with an unknown agent, unreadable index lines,
  non-environment `env/` folders, a non-UTF-8 charter and a compacted transcript are now reported.
- 126 offline tests (82 before).

## 0.1.0: Phase 1 (2026-12-16, branch `phase-1`)

- Invocation Adapter `xagent.py` with the commands run, continue, show, list, agents and doctor:
  - direct process start with no shell;
  - explicit UTF-8;
  - argv or file transport for the prompt;
  - layered timeouts, with a Windows Job Object so the whole process tree is ended;
  - run records and an index;
  - limitation detection from `agy`'s transcript, its JSON, stderr, the agent's own report, phrase
    heuristics and Git snapshots of the workspace.
- Agent registry with Neon (`gemini-4-neon-high` by default; `develop` and `read-only` access profiles).
- Operating charter v1: governance rules and a fixed reply format.
- 82 offline tests with a fake `agy`.
- Documentation: architecture, decision log, interface, test plan, Phase 1 test report.
