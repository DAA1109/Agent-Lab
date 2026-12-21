"""Requirement tags written as inline code (0.11.4; engineering review R-RUN-01, Razer CI-7 / N5).

Charter v8 shows the tag formats as inline code (`[blocking, current]`, `- [importance, timing] ...`),
and agents copy that formatting. Up to 0.11.3, the tag parser accepted a tag bare or wrapped in bold
(** or __) but not in backticks, so an item such as

    - `[blocking, current]` the source PDF is unreadable

had no tag: it was recorded as an unspecified, current requirement. Two consequences:
- a genuine current blocker gave exit 10 (success with limitations) instead of 11 (needs input), so
  Claude was not asked to resolve it before the work went on;
- requirements for a later stage became current ones (Razer N5: four `[blocking, future]` items were
  read as unspecified and current, and the run ended with exit 10 instead of 0).

A tag in one pair of single backticks now means what the same tag means bare. Nothing else is read
differently: a tag still counts only at the start of a list item's own text, fenced code never makes
or tags a requirement (0.11.3, D-2), and a backtick that is unpaired, doubled, mismatched or wraps
more than the bracketed tag leaves the item untagged, which is current (the charter's "if you are
unsure, it is current").
"""

from __future__ import annotations

import unittest

from tests.helpers import Sandbox, import_lib
from tests.unit.test_reply_fences import analyse, indent, reply, traceback_command

diagnostics = import_lib("diagnostics")
runner = import_lib("runner")

IMPORTANCES = ("blocking", "quality", "optional", "handover")
TIMINGS = ("current", "future", None)            # None: a tag without a timing (counts as current)
WRAPPERS = ("", "**", "__", "`")                 # bare, bold, bold, inline code
TEXT = "the source PDF is unreadable: pdftotext cannot open it"


def tag(importance: str, timing: str | None) -> str:
    return f"[{importance}, {timing}]" if timing else f"[{importance}]"


def parse(body: str) -> list[dict]:
    return diagnostics.parse_requirements(body, "Requirements")


def first(body: str) -> dict:
    reqs = parse(body)
    assert len(reqs) == 1, reqs
    return reqs[0]


def untagged(item: str) -> dict:
    """The record of an item without a tag: unspecified and current, its whole text kept."""
    return {"severity": "unspecified", "timing": "current", "timing_basis": "default", "text": item,
            "section": "Requirements"}


class EquivalentFormsTests(unittest.TestCase):
    """`[x]`, **[x]**, __[x]__ and [x] mean the same, for every importance and timing."""

    def test_every_importance_and_timing_in_every_wrapper(self):
        for importance in IMPORTANCES:
            for timing in TIMINGS:
                bare = first(f"- {tag(importance, timing)} {TEXT}")
                self.assertEqual((bare["severity"], bare["timing"], bare["text"]),
                                 (importance, timing or "current", TEXT))
                for w in WRAPPERS:
                    with self.subTest(importance=importance, timing=timing, wrapper=w):
                        self.assertEqual(first(f"- {w}{tag(importance, timing)}{w} {TEXT}"), bare)

    def test_other_spellings_the_parser_accepts(self):
        for spelling in ("[future blocking]", "[quality: current]", "[blocking:next-stage]", "(optional/later)",
                         "[blocking - current]", "[Quality-impacting, Future]", "(blocking)", "[future]",
                         "[blocking, soon]", "[blocking, optional]", "[quality, current, future]"):
            with self.subTest(spelling=spelling):
                bare = first(f"- {spelling} {TEXT}")
                self.assertEqual(first(f"- `{spelling}` {TEXT}"), bare)
                self.assertEqual(bare["text"], TEXT)

    def test_separators_list_markers_and_code_in_the_text(self):
        for body in (f"- `[blocking, current]`: {TEXT}", f"- `[blocking, current]` - {TEXT}",
                     f"- `[blocking, current]` \u2014 {TEXT}", f"* `[blocking, current]` {TEXT}",
                     f"+ `[blocking, current]` {TEXT}", f"1. `[blocking, current]` {TEXT}",
                     f"  - `[blocking, current]` {TEXT}"):
            with self.subTest(body=body):
                r = first(body)
                self.assertEqual((r["severity"], r["timing"], r["timing_basis"], r["text"]),
                                 ("blocking", "current", "tag", TEXT))
        r = first("- `[blocking, current]` run `pip install pypdf` for me: the venv is read-only")
        self.assertEqual(r["text"], "run `pip install pypdf` for me: the venv is read-only")

    def test_the_n5_items_keep_their_future_timing(self):
        """Razer N5: four backticked [blocking, future] items (synthetic text, the recorded form)."""
        body = "\n".join(f"- `[blocking, future]` {need}" for need in (
            "write access to the delivery folder for the final round",
            "the peers' Round 1 analyses, for the review round",
            "the 2027 forecast tables once they are published",
            "a decision on the word limit for the review round"))
        reqs = parse(body)
        self.assertEqual([(r["severity"], r["timing"], r["timing_basis"]) for r in reqs],
                         [("blocking", "future", "tag")] * 4)
        self.assertEqual(diagnostics.requirement_summary(reqs), {"future": {"blocking": 4}})

    def test_a_bracketed_non_tag_in_backticks_stays_untagged(self):
        self.assertEqual(first("- [see notes] x")["severity"], "unspecified")
        self.assertEqual(first("- `[see notes]` x"), untagged("`[see notes]` x"))
        self.assertEqual(first("- `[future, maybe]` x"), untagged("`[future, maybe]` x"))


class MalformedBackticksTests(unittest.TestCase):
    """Only one pair of single backticks around exactly the bracketed tag is a tag. Anything else is
    read as before 0.11.4: the item has no tag and counts as current."""

    def test_unpaired_doubled_mismatched_or_spaced_backticks(self):
        for item in (f"`[blocking, current] {TEXT}",              # no closing backtick
                     f"``[blocking, current]`` {TEXT}",           # a double-backtick code span
                     f"`[blocking, current]`` {TEXT}",            # the closing backtick doubled
                     f"`[blocking, current]** {TEXT}",            # opened as code, closed as bold
                     f"` [blocking, current] ` {TEXT}",           # spaces inside the code span
                     f"`[blocking, current] {TEXT}`"):            # the whole item in one code span
            with self.subTest(item=item):
                self.assertEqual(first(f"- {item}"), untagged(item))
                a = analyse(reply(requirements=f"- {item}"))
                self.assertEqual(a["outcome"], ("success_with_limitations", 10))

    def test_combinations_beyond_the_four_forms_stay_untagged(self):
        # Deliberately narrow: no bold around inline code, and no bare importance word in backticks
        # (`blocking` is also an ordinary code identifier, for example a blocking call).
        for item in (f"**`[blocking, current]`** {TEXT}", "`blocking`: the source PDF is unreadable"):
            with self.subTest(item=item):
                self.assertEqual(first(f"- {item}"), untagged(item))

    def test_a_stray_backtick_after_a_bare_tag_leaves_the_tag_as_it_was(self):
        r = first(f"- [blocking, current]` {TEXT}")                # unchanged from 0.11.3
        self.assertEqual((r["severity"], r["timing"], r["timing_basis"]), ("blocking", "current", "tag"))


class ExamplesAndExplanationsTests(unittest.TestCase):
    """Text that only shows or mentions a backticked tag is still no requirement (0.11.3, D-2)."""

    BACKTICKED = f"- `[blocking, current]` {TEXT}"

    def outcome(self, requirements: str, status: str = "completed") -> dict:
        return analyse(reply(requirements=requirements, status=status))

    def test_a_fenced_example_is_no_requirement(self):
        example = "```markdown\n" + self.BACKTICKED + "\n```"
        a = self.outcome("None. A blocker would be reported as:\n\n" + example)
        self.assertEqual((a["requirements"], a["handovers"], a["outcome"]), ([], [], ("success", 0)))
        a = self.outcome("- [quality, future] document the tag format, e.g.\n" + indent(example, 2))
        self.assertEqual([(r["severity"], r["timing"]) for r in a["requirements"]], [("quality", "future")])
        self.assertEqual(a["outcome"], ("success", 0))
        a = self.outcome(example + "\n- [optional] a sample of the larger file.")    # code before the first item
        self.assertEqual([r["severity"] for r in a["requirements"]], ["optional"])
        self.assertEqual(a["outcome"], ("success", 0))

    def test_a_tag_mentioned_in_explanatory_text_is_not_read(self):
        a = self.outcome("None. A missing source would be tagged `[blocking, current]`.")
        self.assertEqual((a["requirements"], a["outcome"]), ([], ("success", 0)))
        a = self.outcome("- [optional, future] a style guide; without the PDF I would have written `[blocking, current]`.")
        self.assertEqual([(r["severity"], r["timing"]) for r in a["requirements"]], [("optional", "future")])
        self.assertEqual(a["outcome"], ("success", 0))
        # A continuation line that begins with a backticked tag continues its item; it starts no other.
        a = self.outcome("- [optional, future] a style guide for the next stage.\n"
                         "  `[blocking, current]` would apply only if the guide were needed now.")
        self.assertEqual([(r["severity"], r["timing"]) for r in a["requirements"]], [("optional", "future")])
        self.assertEqual(a["outcome"], ("success", 0))

    def test_a_quoted_example_reads_the_same_with_or_without_backticks(self):
        bare = self.outcome(f"> - [blocking, current] {TEXT}")
        coded = self.outcome(f"> - `[blocking, current]` {TEXT}")
        self.assertEqual([r["severity"] for r in coded["requirements"]], ["unspecified"])
        self.assertEqual((coded["outcome"], [r["severity"] for r in bare["requirements"]]),
                         (bare["outcome"], ["unspecified"]))


class OutcomeTests(unittest.TestCase):
    """The requirement records and the outcome decided from them (runner.decide_outcome)."""

    def outcome(self, requirements: str, status: str = "completed") -> dict:
        return analyse(reply(requirements=requirements, status=status))

    def test_a_backticked_current_blocker_needs_input(self):
        """No other pause signal: the task is reported completed and there are no limitations."""
        a = self.outcome(f"- `[blocking, current]` {TEXT}; I stopped the extraction there.")
        self.assertEqual(a["requirements"], [{"severity": "blocking", "timing": "current", "timing_basis": "tag",
                                              "text": f"{TEXT}; I stopped the extraction there.",
                                              "section": "Requirements"}])
        self.assertEqual(a["limitations"], [])
        self.assertEqual(a["outcome"], ("needs_input", 11))

    def test_backticked_future_blockers_alone_do_not_need_input(self):
        a = self.outcome("- `[blocking, future]` write access to the delivery folder for the final round\n"
                         "- `[blocking, future]` the peers' Round 1 analyses, for the review round")
        self.assertEqual({(r["severity"], r["timing"]) for r in a["requirements"]}, {("blocking", "future")})
        self.assertEqual(a["outcome"], ("success", 0))

    def test_mixed_current_and_future(self):
        a = self.outcome("- `[blocking, future]` write access for the next stage\n"
                         "- `[quality, current]` the 300 dpi renders: text in the 2000 px pages is small")
        self.assertEqual([(r["severity"], r["timing"]) for r in a["requirements"]],
                         [("blocking", "future"), ("quality", "current")])
        self.assertEqual(a["outcome"], ("success_with_limitations", 10))
        a = self.outcome("- [blocking, future] write access for the next stage\n"
                         "- **[quality, current]** the 300 dpi renders\n"
                         f"- `[blocking, current]` {TEXT}\n"
                         "- `[optional]` a sample of the larger file")
        self.assertEqual([(r["severity"], r["timing"]) for r in a["requirements"]],
                         [("blocking", "future"), ("quality", "current"), ("blocking", "current"),
                          ("optional", "current")])
        self.assertEqual(a["outcome"], ("needs_input", 11))
        self.assertEqual(runner.decide_outcome(None, "completed", a["requirements"], a["limitations"])[2],
                         ["1 blocking requirement(s)"])

    def test_every_form_decides_the_same_outcome(self):
        for importance in IMPORTANCES:
            for timing in TIMINGS:
                bare = self.outcome(f"- {tag(importance, timing)} {TEXT}")
                for w in WRAPPERS:
                    with self.subTest(importance=importance, timing=timing, wrapper=w):
                        a = self.outcome(f"- {w}{tag(importance, timing)}{w} {TEXT}")
                        self.assertEqual((a["requirements"], a["handovers"], a["outcome"]),
                                         (bare["requirements"], bare["handovers"], bare["outcome"]))

    def test_a_backticked_handover_is_a_handover(self):
        a = self.outcome("- `[handover]` review and commit the analysis")
        self.assertEqual(([h["text"] for h in a["handovers"]], a["requirements"], a["outcome"]),
                         (["review and commit the analysis"], [], ("success", 0)))


class EarlierParserFixesTests(unittest.TestCase):
    """The 0.11.3 corrections hold with backticked tags (D-1 and D-2)."""

    def test_d1_a_traceback_before_a_backticked_blocker(self):
        a = analyse(reply(traceback_command(), requirements=f"- `[blocking, current]` {TEXT}"))
        self.assertEqual([(r["severity"], r["timing"]) for r in a["requirements"]], [("blocking", "current")])
        self.assertEqual(a["outcome"], ("needs_input", 11))

    def test_d2_a_backticked_blocker_keeps_its_command(self):
        a = analyse(reply(requirements="- `[blocking]` run as administrator:\n"
                                       "  ```powershell\n  icacls C:\\data /grant user:R\n  ```\n"
                                       "- `[quality, future]` then rerun the tests"))
        self.assertEqual([(r["severity"], r["timing"], r["text"]) for r in a["requirements"]],
                         [("blocking", "current", "run as administrator: icacls C:\\data /grant user:R"),
                          ("quality", "future", "then rerun the tests")])
        self.assertEqual(a["outcome"], ("needs_input", 11))

    def test_d2_code_cannot_tag_a_requirement(self):
        a = analyse(reply(requirements="- add the header:\n  ```\n  `[blocking, current]` not a list line\n  ```"))
        self.assertEqual([r["severity"] for r in a["requirements"]], ["unspecified"])


class EndToEndTests(unittest.TestCase):
    """The same replies through the adapter, for both providers (the parser is shared)."""

    BLOCKER = reply(requirements=f"- `[blocking, current]` {TEXT}")
    N5 = reply(requirements="- `[blocking, future]` write access to the delivery folder for the final round\n"
                            "- `[blocking, future]` the peers' Round 1 analyses, for the review round")

    def run_reply(self, text: str, codex: bool):
        sb = Sandbox(self, codex=codex)
        path = sb.dir / "reply.md"
        path.write_bytes(text.encode("utf-8"))
        if codex:
            return sb.run_codex(scenario="response_file", env_extra={"FAKE_CODEX_RESPONSE_FILE": str(path)})
        return sb.run(scenario="response_file", env_extra={"FAKE_AGY_RESPONSE_FILE": str(path)})

    def check_needs_input(self, r) -> None:
        self.assertEqual(r.code, 11, r.stdout)
        d = r.data
        self.assertEqual((d["exit_code"], d["outcome"], d["task_status"]), (11, "needs_input", "completed"))
        self.assertEqual([(q["severity"], q["timing"], q["text"]) for q in d["requirements"]],
                         [("blocking", "current", TEXT)])
        self.assertEqual(d["requirement_summary"], {"current": {"blocking": 1}})
        self.assertIn("1 blocking requirement(s)", d["outcome_reasons"])

    def check_future_only(self, r) -> None:
        self.assertEqual(r.code, 0, r.stdout)
        d = r.data
        self.assertEqual(d["outcome"], "success")
        self.assertEqual(d["requirement_summary"], {"future": {"blocking": 2}})
        self.assertFalse([x for x in d["outcome_reasons"] if "unspecified" in x], d["outcome_reasons"])

    def test_neon_backticked_current_blocker(self):
        self.check_needs_input(self.run_reply(self.BLOCKER, codex=False))

    def test_codex_backticked_current_blocker(self):
        self.check_needs_input(self.run_reply(self.BLOCKER, codex=True))

    def test_neon_backticked_future_blockers(self):
        self.check_future_only(self.run_reply(self.N5, codex=False))

    def test_codex_backticked_future_blockers(self):
        self.check_future_only(self.run_reply(self.N5, codex=True))


if __name__ == "__main__":
    unittest.main()
