<!-- Copied on 2026-12-18 from the pilot's own record, pilot/prototype/records/t5-results.md
     (SHA-256 0f1441a6bb1201e3a386546d9877b2b283880cf843e1b812c16357b20f178181), unchanged below this note. -->

# DCGG LP pilot: T5 collaboration test results

> **About this copy.** The Monitor pilot's folder (`pilot/prototype/`) and its records are kept
> out of this repository (local only, frozen as a historical reference; the Monitor itself moved to
> its own project, README §11). Paths such as `review/`, `records/`, `tools/` and `app/` below are
> relative to that local folder. The run records named here are in Agent-Lab's local `.runtime/`.
> Harness findings H1–H7 and their resolution: README §11 and the later test reports.


Brief §T5. Every item is marked **passed**, **failed** or **not observed**, with its evidence. Run records:
`Agent-Lab\.runtime\runs\2026-12-17\<run id>\`. Usage per call: `usage-ledger.md`. Harness findings:
`harness-observations.md` (H1 to H7).

## T5.1 Parallel development

| Check | Result | Evidence |
|---|---|---|
| Both agents build their two studies at the same time in the shared workspace (`app/` as working root), each in its own folders | **passed** | C3 `20261217-160104-codex-0bb9` (A1, A2) and N3 `20261217-160104-neon-c047` (N1, N2) were started together |
| Intended and actual overlap | **passed**: intended was full overlap from a common start. Actual: both started 16:01:04 UTC; N3 ended 16:10:52 (587.7 s) and C3 at 16:16:27 (923.1 s). Overlap 9.8 min: all of N3, 64% of C3 | result records, `timing` |
| No agent changed the other agent's folders or the shared engine | **passed** (by transcripts) | Codex `file_change` events list only `a1-*`, `a2-*`. Neon's transcript names only `n1-*`, `n2-*`. The harness record claims otherwise because of a file-name matching defect (H5) |
| Terminal HTTPS in both develop sandboxes, with a harmless public resource | **passed** | Both ran `python -I -c "import urllib.request as u; print(u.urlopen('https://example.com/', timeout=20).status)"`, output `200`, exit 0. Nothing uploaded |
| Genuine requirements are raised, not worked around | **passed** | Both stopped with one blocking requirement (headless Edge cannot start in their sandboxes, H6) and did not try to bypass it. Claude rendered the captures (requirement resolution) |
| Interference through shared tests | **observed, handled** | In N3, Neon's run of the shared unit tests hit Astra's half-written `a2-city-observatory` folder (`study.js` not yet present): `test_standalone` and `test_every_study_is_embedded_once` errored. Neon correctly attributed it to concurrent work and did not touch Astra's folder. After both finished, all 21 passed. The suite reads every study folder, so parallel authors should expect transient failures until the others finish |
| Native subagents | **not observed** | Neither agent reported or showed any |

## T5.2 Synchronisation and resume

| Check | Result | Evidence |
|---|---|---|
| Same-thread continuation after a requirement was resolved | **passed** | N4 `20261217-161311-neon-9c2b` continued conversation `4f04d76e-…`. C4 `20261217-161946-codex-cdc7` continued `01a284bc-…` (`conversation_id` identical; the agents referred to their earlier work) |
| `review/` granted to both agents on continuation (`--add-dir`), alongside `app/` | **passed** | Both result records list `review` in `add_dirs` and in `workspace_changes.additional_dirs` |
| Each agent submits its own preview evidence in `review/` | **passed, with one provider limitation** | Astra wrote `review/astra/NOTES.md` and copied 16 PNGs itself. Neon wrote `review/neon/NOTES.md` with its file tool. Its terminal was denied write access to `review/` (H7), so it raised a blocking requirement, and Claude copied its 14 listed PNGs (hash-verified) |
| Concurrent writes (two agents plus Claude) without loss | **passed** | C4 and N5 overlapped 2.8 min. Claude wrote `review/claude/` at the same time. Every file's final content is the author's own |
| Attribution of concurrent changes | **failed (harness defect, recorded)** | Both records credit each other's same-named files (`study.js`, `README.md`, `layout.json`) and Claude's `review/claude/NOTES.md` to themselves (H5). Astra's script-copied PNGs appear unattributed (false negative). Claude's other files were correctly unattributed. Attribution for the pilot was established from transcripts and folder ownership |
| Dependency and permission requirements handled through Claude | **passed** | Captures (C3, N3, N5), the PNG copy (N5) and the shared page rebuild (C4, N5 handovers) were done by Claude, and each conversation was resumed |
| Permission limitations surfaced rather than silently accepted | **passed** | N5: exit 11 with a blocking requirement plus a heuristic `permission` limitation |
| Usage alert handling | **recorded** | C4 took the Codex build conversation to 5,198,389 tokens (97% cached), above the pilot's 5M alert threshold. That conversation is not continued; later Codex work uses new conversations |

## T5.3 Cross-review

Reviews and responses: `review/cross-review/` (`astra-on-neon.md`, `neon-on-astra.md`, `neon-response.md`,
`astra-response.md`).

| Check | Result | Evidence |
|---|---|---|
| Each agent reviews the other's implementation read-only | **passed** | C5 `20261217-162950-codex-db91` (Astra on N1 and N2) and N6 `20261217-162950-neon-417b` (Neon on A1 and A2): new read-only conversations, run concurrently, no files changed by either. Both cited file lines and 1x pixel positions for every finding. Astra also validated its proposed coordinates against `layouts.py` and measured sprite-mask occlusion in memory |
| Findings | 29 in total | Astra on Neon: 15 (7 defects, 5 quality, 3 suggestions; N1 7, N2 8). Neon on Astra: 14 (3 defects, 8 quality, 3 suggestions; A1 7, A2 7) |
| Authors decide and correct accepted issues | **passed** | Neon (N7, its build conversation): 12 accepted, 2 accepted modified, 1 declined with a reason (N2-02 would break the symmetric axis and still leave 67% overlap). Astra (C6, a new conversation): 10 accepted, 4 accepted modified, 0 declined. Each author changed only its own folders (confirmed from Codex's `file_change` events and Neon's report) |
| Independent technical judgement | **observed** | Both authors modified proposals where they had better evidence, for example: Neon kept the patio slope at 0.069 instead of the proposed 0.494; Astra declined a stop 52 px from its neighbour and reused an existing stop instead |
| Reviews found problems Claude's validation had missed | **observed** | N2's cat hid behind the settle mid-hop (Claude's idle check covers only the hop endpoints). The replay inconsistency (N1-02, N2-03) led Claude to a new replay check, which also found an engine-level gap in the Studies view for the supplied original painters. Claude corrected that engine gap; the baseline pixel regression stays 270 of 270 identical |
| Claude validates rendered transitions and the original tests | **passed** | Final integrated build (`app/DCGG-LP.html`, 336,866 bytes, five studies): `layouts.py` all ok; 21 of 21 unit tests; baseline pixel regression 270 of 270 identical (`records/pixel-regression-final.json`); replay check identical for all five rooms at 10 moments in both themes (`records/replay-check-final.json`); idle check with 0 findings for every study (`records/idle-check-*-t53.json`); captures without script errors (`review/claude/final/`, `review/claude/t53-2x/`). Claude inspected the hops (3.3 to 4.4 s, 13.3 s), the showcase (16.7, 20, 22 s) and the night corrections |
| Native subagents | **not observed** | None reported or seen in C5, C6, N6 or N7 |

## T5.4 Portability

Tool: `tools/portability.py` (copy, build, check, layouts, unit tests, server with a synthetic task,
Edge render, text scan). Records: `records/portability/*.json`. Copies were made inside the pilot
(`pilot/prototype/portable/`), excluding generated folders (`.preview`, `__pycache__`, `.office`).

| Check | Result | Evidence |
|---|---|---|
| Full copy of `app/` builds, tests and runs on its own with demo data | **passed** | `portable/full`: build and `--check` ok; layouts ok; 21 of 21 tests. `office.py --no-browser` served the page, and a synthetic task registered through the copy's `registration.py` appeared in `/state` and disappeared after release. `/office` equals the built page; paths outside the folder are refused; the `.office/` record folder was created inside the copy. Studies view (five rooms) and normal monitor render with no script errors |
| Shared engine + original + one candidate, without the other three (user's acceptance check) | **passed for each of the four candidates** | `portable/only-<id>`: the same steps all pass. In addition, each copy's `build.py --study <id>` page shows the candidate in the Gemini office of the normal monitor, day and night, with no script errors |
| Reproducible builds | **passed** | Each copy's built pages are byte-identical (SHA-256) to the pilot's own builds of the same sources |
| No dependency on Agent-Lab, xagent, credentials, parent-relative imports or absolute machine paths | **passed** | The copies live outside `app/`, and the tests and server ran with the copy as working folder. Text scan of every file: no absolute machine paths, no parent-relative paths, no personal identifiers. Ten hits, all reviewed and benign: `token` as a build marker in `build.py` (3); "credential" in statements that the viewer never opens credentials, in `docs/HANDOFF.md` (2) and `README.md` (1), all from the supplied baseline; the `agy` → Gemini office alias in `registration.py`, also from the baseline |
| Pilot records and personal data kept out of the copy | **passed** | The copy holds only `app/` content: no `records/`, `review/`, `planning/`, `tools/`, run records or ZIP |
| Documentation reference to pilot tooling | **corrected** | The trial run found `..\tools\capture.py` in `docs/STUDY-INTERFACE.md`; Claude replaced it with a note that capture tooling is pilot-only. The final scans have no parent-relative paths |

**Minimal file list** (what a standalone project needs, from the copy):
- Run and build: `build.py`, `layouts.py`, `office.py`, `registration.py`, `Start.cmd`, `src/` (15 files),
  `variants/original/` and the chosen candidate's folder (`layout.json`, `study.js`, `README.md`).
- Tests: `test_office.py`, `test_page.py`, `test_studies.py`.
- Documentation: `README.md`, `docs/` (`STUDY-INTERFACE.md`, `HANDOFF.md`, `ASSETS.md`, `state.example.json`).
- Built page: `DCGG-LP.html` (generated; rebuildable).
- Sprite source sheets: `assets/artwork/` (4 PNGs, about 6.7 MB of the 7.4 MB copy). The built page does
  not load them at run time: the sprites are embedded, and the page contains no image references. They are
  kept as the source of the sprites (see `README.md`), so a standalone project could store them separately.
