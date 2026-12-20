"""Fenced code in the agent's reply (0.11.3, Phase 4C finding D-1).

xagent 0.11.2 switched its code-block state on every line that began with ``` or ~~~, whatever had opened
the block. Python 3.11 and later mark error locations in tracebacks with lines such as "~~~~~~^^^^". A
traceback pasted in a fenced block therefore switched the state off at its caret line, and the block's
real closing fence switched it on again for the rest of the reply: the Requirements, Limitations and
Open questions sections were read as code of the Commands run section (Neon's run
20261220-042923-neon-61a4, kept here, sanitised, as tests/fixtures/d1-phase4c-neon-reply.md). Between
the caret line and the closing fence, the code was read as reply text.
"""

from __future__ import annotations

import unittest

from tests.helpers import ROOT, Sandbox, import_lib

diagnostics = import_lib("diagnostics")
runner = import_lib("runner")

FENCE, CODE = "fence", "code"   # diagnostics.FENCE and CODE (literal, so the file also loads on 0.11.2)
PHASE_4C_REPLY = ROOT / "tests" / "fixtures" / "d1-phase4c-neon-reply.md"

TRACEBACK = ("Traceback (most recent call last):\n"
             '  File "x.py", line 1, in <module>\n'
             "    __import__(name)\n"
             "    ~~~~~~~~~~^^^^^^\n"
             "ModuleNotFoundError: No module named 'csvsum'\n")
BLOCKING = "- [blocking] read access to data/golden/: the expected outputs are there."


def indent(text: str, n: int) -> str:
    return "".join((" " * n + line if line else line) + "\n" for line in text.splitlines())


def fenced(text: str, opener: str = "```text", closer: str = "```", n: int = 2) -> str:
    return indent(f"{opener}\n{text}{closer}", n)


def reply(commands: str = "none", requirements: str = "none", limitations: str = "none",
          summary: str = "Done.", status: str = "completed") -> str:
    return (f"## Status\n{status}\n\n## Summary\n{summary}\n\n## Files changed\nnone\n\n"
            f"## Commands run\n{commands}\n\n## Requirements\n{requirements}\n\n"
            f"## Limitations\n{limitations}\n\n## Open questions\nnone\n")


def traceback_command() -> str:
    return "- `python -m unittest` failed as expected:\n" + fenced(TRACEBACK)


def analyse(text: str) -> dict:
    """What the runner takes from a reply (runner.execute), and the outcome it decides from it."""
    sections, prose = diagnostics.split_sections(text)
    status, detail = diagnostics.parse_status(sections.get("Status"))
    reqs = (diagnostics.parse_requirements(sections.get("Requirements"), "Requirements")
            + diagnostics.parse_requirements(sections.get("Infrastructure requests"), "Infrastructure requests"))
    handovers = [r for r in reqs if r["severity"] == "handover"]
    reqs = [r for r in reqs if r["severity"] != "handover"]
    limitations = diagnostics.heuristic_findings(prose, "response text")
    if diagnostics.meaningful(sections.get("Limitations")):
        limitations.append({"kind": "self_reported", "basis": "agent_report", "detail": "x"})
    return {"sections": sections, "prose": prose, "requirements": reqs, "handovers": handovers,
            "limitations": limitations, "warnings": runner.reply_warnings(sections, status, detail, reqs),
            "outcome": runner.decide_outcome(None, status, reqs, limitations)[:2]}


class Phase4CReplyTests(unittest.TestCase):
    """The reply that showed the defect, as recorded (personal paths replaced)."""

    def setUp(self):
        self.text = PHASE_4C_REPLY.read_text(encoding="utf-8")

    def test_every_section_of_the_recorded_reply_is_found(self):
        a = analyse(self.text)
        self.assertEqual(set(a["sections"]), {"Status", "Summary", "Files changed", "Commands run",
                                              "Requirements", "Limitations", "Open questions"})
        self.assertEqual([h["severity"] for h in a["handovers"]], ["handover"])
        self.assertIn("Review and commit", a["handovers"][0]["text"])
        self.assertEqual(a["warnings"], [])          # 0.11.2: "the reply lacks ... Requirements, Limitations"
        self.assertEqual((a["requirements"], a["limitations"], a["outcome"]), ([], [], ("success", 0)))

    def test_later_sections_are_not_read_as_commands_run(self):
        commands = analyse(self.text)["sections"]["Commands run"]
        self.assertIn("ModuleNotFoundError: No module named 'csvsum'", commands)  # code stays in its section
        self.assertIn("git status -u", commands)                                    # the items after the block
        self.assertNotIn("[handover]", commands)     # 0.11.2: read as a command naming both test files

    def test_the_caret_line_is_code_of_the_block(self):
        lines = self.text.splitlines()
        marks = diagnostics.fenced_code_lines(lines)
        caret = next(i for i, line in enumerate(lines) if "~~~~^^^^" in line)
        opener = next(i for i, line in enumerate(lines) if line.strip() == "```text")
        closer = max(i for i, line in enumerate(lines) if line.strip() == "```")
        self.assertLess(opener, caret)
        self.assertLess(caret, closer)
        self.assertEqual((marks[opener], marks[caret], marks[closer]), (FENCE, CODE, FENCE))
        self.assertEqual(set(marks[opener + 1:closer]), {CODE})
        self.assertEqual(set(marks[:opener]) | set(marks[closer + 1:]), {None})


class TracebackTests(unittest.TestCase):
    def test_caret_line_inside_a_backtick_block(self):
        # The Phase 4C reproduction (evidence/tools/repro_fence_defect.py, synthetic case).
        a = analyse(reply(traceback_command(), requirements="- [blocking] Claude must grant directory X."))
        self.assertIn("Requirements", a["sections"])
        self.assertIn("Limitations", a["sections"])
        self.assertEqual([r["severity"] for r in a["requirements"]], ["blocking"])

    def test_caret_line_inside_a_tilde_block(self):
        # "~~~~~~~~~~^^^^^^" has the opener's character and enough of it, but other text after it.
        commands = "- the test run failed:\n" + fenced(TRACEBACK, "~~~text", "~~~")
        a = analyse(reply(commands, requirements=BLOCKING))
        self.assertEqual([r["severity"] for r in a["requirements"]], ["blocking"])
        self.assertIn("ModuleNotFoundError", a["sections"]["Commands run"])

    def test_requirements_after_a_traceback_give_needs_input(self):
        a = analyse(reply(traceback_command(), requirements=BLOCKING))
        self.assertEqual(a["outcome"], ("needs_input", 11))   # 0.11.2: ("success", 0)
        self.assertEqual(a["requirements"][0]["timing"], "current")
        # The pasted traceback changes nothing: the same reply without it gives the same result
        # (including the warning about a blocking requirement without a timing after "completed").
        plain = analyse(reply(requirements=BLOCKING))
        self.assertEqual([a[k] for k in ("requirements", "limitations", "warnings", "outcome")],
                         [plain[k] for k in ("requirements", "limitations", "warnings", "outcome")])

    def test_paused_status_and_limitations_after_a_traceback(self):
        text = ("## Commands run\n" + traceback_command() + "\n## Status\npaused: waiting for the data.\n\n"
                "## Requirements\nnone\n\n## Limitations\n- The CLI tests were not run.\n")
        a = analyse(text)
        self.assertEqual(a["outcome"], ("needs_input", 11))
        self.assertEqual([l["kind"] for l in a["limitations"]], ["self_reported"])

    def test_several_tracebacks_and_caret_forms(self):
        carets = ("    ~~~~^^^^~~~~\n", "    ^^^^^^^^^^\n", "    ~~~^^^\n", "        ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^\n")
        commands = "".join(f"- run {i}:\n" + fenced(TRACEBACK.replace("    ~~~~~~~~~~^^^^^^\n", c))
                           for i, c in enumerate(carets))
        a = analyse(reply(commands, requirements=BLOCKING))
        self.assertEqual(a["outcome"], ("needs_input", 11))
        self.assertEqual(a["sections"]["Commands run"].count("ModuleNotFoundError"), 4)

    def test_a_traceback_outside_any_block(self):
        # Pasted without a fence, in a list item: the caret line is not a fence of its own.
        commands = "- `python -m unittest` failed:\n" + indent(TRACEBACK, 4)
        a = analyse(reply(commands, requirements=BLOCKING))
        self.assertEqual(a["outcome"], ("needs_input", 11))
        caret = "      ~~~~~~~~~~^^^^^^"
        self.assertEqual(diagnostics.fenced_code_lines([caret, "## Requirements", "~~~~~~~~~~"]),
                         [None, None, None])
        # ... nor does a short one pair with a later tilde block, whose code stays out of the prose.
        short = indent(TRACEBACK.replace("~~~~~~~~~~^^^^^^", "~~~^^^"), 4)
        later = "- the expected output:\n" + fenced("ok\n", "~~~", "~~~")
        a = analyse(reply("- failed:\n" + short + later, requirements=BLOCKING))
        self.assertEqual(a["outcome"], ("needs_input", 11))
        self.assertNotIn("ok", a["prose"].split())
        self.assertIn("- the expected output:", a["prose"])

    def test_code_after_the_caret_line_is_not_prose(self):
        # 0.11.2 read the rest of the block as reply text: this traceback's last line was taken
        # for a denied action (a heuristic limitation, success_with_limitations).
        tb = TRACEBACK.replace("ModuleNotFoundError: No module named 'csvsum'",
                               "PermissionError: [Errno 13] Permission denied: 'out.csv'")
        a = analyse(reply("- the export failed:\n" + fenced(tb)))
        self.assertEqual(a["limitations"], [])
        self.assertNotIn("Permission denied", a["prose"])
        self.assertEqual(a["outcome"], ("success", 0))


class CodeExampleTests(unittest.TestCase):
    """Reply sections shown as examples in fenced code are not the agent's report."""

    EXAMPLE = fenced("## Requirements\n" + BLOCKING + "\n\n## Limitations\n- the example's limitation.\n",
                     "```markdown", "```", 0)

    def test_no_requirements_from_a_code_example(self):
        a = analyse(reply(summary="The template now reads:\n\n" + self.EXAMPLE))
        self.assertEqual((a["requirements"], a["limitations"], a["outcome"]), ([], [], ("success", 0)))

    def test_no_requirements_from_a_code_example_after_a_traceback(self):
        # 0.11.2: the caret line inverted the state, so the example was read as the agent's report
        # (a false blocking requirement) and the real sections after it as code.
        text = reply(traceback_command() + "- the template now reads:\n" + indent(self.EXAMPLE, 2))
        a = analyse(text)
        self.assertEqual((a["requirements"], a["limitations"], a["outcome"]), ([], [], ("success", 0)))
        self.assertIn("Requirements", a["sections"])
        self.assertEqual(diagnostics.meaningful(a["sections"]["Requirements"]), None)


class RequirementsCodeTests(unittest.TestCase):
    """Fenced code inside the Requirements section (0.11.3, D-2).

    Up to 0.11.3's first candidate, the section's code lines were read like its other lines, so a list
    line in a code example ("- [blocking] ..." in a template, "- name: x" in YAML) was a requirement of
    its own: a false blocking requirement made the run needs_input (exit 11), and Claude would set out to
    resolve it. Code now only continues the requirement it follows.
    """

    EXAMPLE = "```markdown\n" + BLOCKING + "\n```"

    def outcome(self, requirements: str, status: str = "completed") -> dict:
        return analyse(reply(requirements=requirements, status=status))

    def test_an_example_after_none_is_no_requirement(self):
        a = self.outcome("None. For reference, an entry in the new template reads:\n\n" + self.EXAMPLE)
        self.assertEqual((a["requirements"], a["handovers"], a["outcome"]), ([], [], ("success", 0)))
        self.assertEqual(a["warnings"], [])
        b = self.outcome("- none\n  ```\n  [blocking] example\n  ```")      # "none" is read before the code
        self.assertEqual((b["requirements"], b["outcome"]), ([], ("success", 0)))

    def test_an_example_in_a_handover_is_part_of_the_handover(self):
        a = self.outcome("- [handover] Review and commit the work. Suggested message:\n"
                         + indent("```text\n- [blocking] fix: parser\n```", 2))
        self.assertEqual((a["requirements"], a["outcome"]), ([], ("success", 0)))
        self.assertEqual([h["text"] for h in a["handovers"]],
                         ["Review and commit the work. Suggested message: - [blocking] fix: parser"])

    def test_a_yaml_list_is_part_of_its_requirement(self):
        a = self.outcome("- [quality] Add this to the CI config:\n"
                         + indent("```yaml\n- name: tests\n- run: py -3.13 -m unittest\n```", 2))
        self.assertEqual([(r["severity"], r["text"]) for r in a["requirements"]],
                         [("quality", "Add this to the CI config: - name: tests - run: py -3.13 -m unittest")])
        self.assertEqual(a["outcome"], ("success_with_limitations", 10))

    def test_code_before_the_first_item_is_no_requirement(self):
        a = self.outcome(self.EXAMPLE + "\nNone.")
        self.assertEqual((a["requirements"], a["outcome"]), ([], ("success", 0)))
        a = self.outcome(self.EXAMPLE + "\n- [quality] add the expected outputs to the repository.")
        self.assertEqual([r["severity"] for r in a["requirements"]], ["quality"])

    def test_code_cannot_tag_or_retime_a_requirement(self):
        a = self.outcome("- [quality, future] document the format, e.g.\n  ```\n  - [blocking, current] x\n  ```")
        self.assertEqual([(r["severity"], r["timing"]) for r in a["requirements"]], [("quality", "future")])
        self.assertEqual(a["outcome"], ("success", 0))
        a = self.outcome("- add the header:\n  ```\n  [blocking] not a list line\n  ```")
        self.assertEqual([r["severity"] for r in a["requirements"]], ["unspecified"])

    def test_a_blocking_requirement_keeps_its_command(self):
        a = self.outcome("- [blocking] run as administrator:\n  ```powershell\n  icacls C:\\data /grant user:R\n  ```\n"
                         "- [quality] then rerun the tests.")
        self.assertEqual([(r["severity"], r["text"]) for r in a["requirements"]],
                         [("blocking", "run as administrator: icacls C:\\data /grant user:R"),
                          ("quality", "then rerun the tests.")])
        self.assertEqual(a["outcome"], ("needs_input", 11))
        a = self.outcome("- [blocking]\n  ```\n  grant read access to data/golden/\n  ```")    # tag, then the code
        self.assertEqual([(r["severity"], r["text"]) for r in a["requirements"]],
                         [("blocking", "grant read access to data/golden/")])

    def test_a_real_blocking_requirement_beside_an_example(self):
        a = self.outcome("- [blocking] read access to data/golden/, in the form:\n" + indent(self.EXAMPLE, 2)
                         + "- [optional] a sample of the larger file.", status="paused")
        self.assertEqual([r["severity"] for r in a["requirements"]], ["blocking", "optional"])
        self.assertEqual(a["outcome"], ("needs_input", 11))

    def test_the_v1_section_name_is_read_the_same_way(self):
        text = reply().replace("## Requirements\nnone", "## Infrastructure requests\nNone. Example:\n" + self.EXAMPLE)
        a = analyse(text)
        self.assertEqual((a["requirements"], a["outcome"]), ([], ("success", 0)))

    def test_traceback_and_unclosed_fence_inside_requirements(self):
        # A traceback quoted in a requirement stays in its text; an unclosed fence is ordinary text.
        a = self.outcome("- [blocking] the data module is missing:\n" + fenced(TRACEBACK))
        self.assertEqual([r["severity"] for r in a["requirements"]], ["blocking"])
        self.assertIn("ModuleNotFoundError", a["requirements"][0]["text"])
        a = self.outcome("- the output:\n  ```text\n- [blocking] read access to data/golden/.")
        self.assertEqual([r["severity"] for r in a["requirements"]], ["unspecified", "blocking"])

    def test_other_sections_keep_their_text_without_fence_lines(self):
        text = reply("- built it:\n  ```\n  py -3.13 build.py\n  ```",
                     requirements="- [quality] x:\n  ```\n  y\n  ```", limitations="- z:\n  ```\n  w\n  ```")
        sections, _ = diagnostics.split_sections(text)
        self.assertEqual(sections["Commands run"], "- built it:\n  py -3.13 build.py")
        self.assertEqual(sections["Limitations"], "- z:\n  w")


class FenceRuleTests(unittest.TestCase):
    """Ordinary Markdown code blocks are read as before."""

    def marks(self, text: str) -> list:
        return diagnostics.fenced_code_lines(text.splitlines())

    def test_backtick_and_tilde_blocks(self):
        self.assertEqual(self.marks("a\n```python\nx = 1\n```\nb\n~~~\ny\n~~~\nc"),
                         [None, FENCE, CODE, FENCE, None, FENCE, CODE, FENCE, None])
        self.assertEqual(self.marks("```\n```"), [FENCE, FENCE])   # an empty block

    def test_a_block_closes_only_with_its_own_character_and_length(self):
        self.assertEqual(self.marks("~~~\n```\n~~~"), [FENCE, CODE, FENCE])
        self.assertEqual(self.marks("```\n~~~\n```"), [FENCE, CODE, FENCE])
        self.assertEqual(self.marks("````markdown\n```python\nx\n```\n````"), [FENCE, CODE, CODE, CODE, FENCE])
        self.assertEqual(self.marks("```\nx\n`````"), [FENCE, CODE, FENCE])        # a longer closing fence
        self.assertEqual(self.marks("```\n```python\n``` x\n```  "), [FENCE, CODE, CODE, FENCE])

    def test_fences_indented_in_list_items(self):
        text = "- step one:\n    ```powershell\n    Get-ChildItem\n    ```\n  - nested:\n\t\t~~~\n\t\tx\n\t\t~~~\n"
        self.assertEqual(self.marks(text), [None, FENCE, CODE, FENCE, None, FENCE, CODE, FENCE])

    def test_not_a_fence(self):
        self.assertEqual(self.marks("``\nx\n``"), [None, None, None])                   # too short
        self.assertEqual(self.marks("```not `a` fence\nx\n```"), [None, None, None])    # backtick in the info string

    def test_an_unclosed_fence_is_ordinary_text(self):
        self.assertEqual(self.marks("x\n```python\ny"), [None, None, None])
        text = reply("- the output:\n  ```text\n  first lines only", requirements=BLOCKING)
        self.assertEqual(analyse(text)["outcome"], ("needs_input", 11))

    def test_heading_and_phrases_inside_code_are_not_read(self):
        text = ("Body text.\n```\n## Requirements\n- [blocking] fake\npermission denied\n```\n"
                "## Requirements\nnone\n")
        sections, prose = diagnostics.split_sections(text)
        self.assertEqual(sections["Requirements"], "none")
        self.assertEqual(diagnostics.heuristic_findings(prose, "t"), [])

    def test_code_in_a_section_stays_in_its_text(self):
        text = "## Commands run\n- built it:\n  ```\n  py -3.13 build.py\n  ```\n## Limitations\nnone\n"
        sections, _ = diagnostics.split_sections(text)
        self.assertEqual(sections["Commands run"], "- built it:\n  py -3.13 build.py")
        self.assertEqual(sections["Limitations"], "none")


class EndToEndTests(unittest.TestCase):
    """The same reply path through the adapter, for both providers (the parser is shared)."""

    def reply_file(self, sb: Sandbox, text: str):
        path = sb.dir / "reply.md"
        path.write_bytes(text.encode("utf-8"))
        return str(path)

    def check_needs_input(self, r) -> None:
        self.assertEqual(r.code, 11, r.stdout)
        d = r.data
        self.assertEqual((d["outcome"], d["task_status"]), ("needs_input", "completed"))
        self.assertEqual([(q["severity"], q["timing"]) for q in d["requirements"]], [("blocking", "current")])
        self.assertIn("1 blocking requirement(s)", d["outcome_reasons"])
        self.assertFalse([w for w in d["warnings"] if "lacks the charter section" in w], d["warnings"])

    def test_neon_blocking_requirement_after_a_traceback(self):
        sb = Sandbox(self)
        path = self.reply_file(sb, reply(traceback_command(), requirements=BLOCKING))
        self.check_needs_input(sb.run(scenario="response_file", env_extra={"FAKE_AGY_RESPONSE_FILE": path}))

    def test_codex_blocking_requirement_after_a_traceback(self):
        sb = Sandbox(self, codex=True)
        path = self.reply_file(sb, reply(traceback_command(), requirements=BLOCKING))
        self.check_needs_input(sb.run_codex(scenario="response_file", env_extra={"FAKE_CODEX_RESPONSE_FILE": path}))

    def check_example_is_no_requirement(self, r) -> None:
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        self.assertEqual((d["outcome"], d["requirements"], d["handovers"]), ("success", [], []))
        self.assertFalse([w for w in d["warnings"] if "blocking requirement" in w], d["warnings"])

    def test_neon_example_inside_requirements(self):
        sb = Sandbox(self)
        path = self.reply_file(sb, reply(requirements="None. The template reads:\n" + RequirementsCodeTests.EXAMPLE))
        self.check_example_is_no_requirement(
            sb.run(scenario="response_file", env_extra={"FAKE_AGY_RESPONSE_FILE": path}))

    def test_codex_example_inside_requirements(self):
        sb = Sandbox(self, codex=True)
        path = self.reply_file(sb, reply(requirements="None. The template reads:\n" + RequirementsCodeTests.EXAMPLE))
        self.check_example_is_no_requirement(
            sb.run_codex(scenario="response_file", env_extra={"FAKE_CODEX_RESPONSE_FILE": path}))

    def test_recorded_phase_4c_reply_through_the_adapter(self):
        sb = Sandbox(self)
        r = sb.run(scenario="response_file", env_extra={"FAKE_AGY_RESPONSE_FILE": str(PHASE_4C_REPLY)})
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        self.assertEqual((d["outcome"], d["requirements"]), ("success", []))
        self.assertEqual([h["severity"] for h in d["handovers"]], ["handover"])
        self.assertFalse([w for w in d["warnings"] if "lacks the charter section" in w], d["warnings"])
        self.assertEqual(d["response"], PHASE_4C_REPLY.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
