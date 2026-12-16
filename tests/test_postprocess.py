#!/usr/bin/env python3

import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from postprocess import (
    MAX_PROMPT_WORDS,
    apply_corrections,
    build_vocabulary_prompt,
    dedup_final,
    ends_sentence,
    load_corrections,
    load_vocabulary_prompt,
    normalize_continuation_case,
    parse_corrections,
    strip_trailing_period,
)


class DedupTests(unittest.TestCase):
    def test_drops_full_echo(self) -> None:
        self.assertEqual(dedup_final("Hello world. Hello world."), "Hello world.")

    def test_drops_partial_echo(self) -> None:
        self.assertEqual(
            dedup_final("Check this program. Check this."), "Check this program."
        )

    def test_keeps_distinct_sentences(self) -> None:
        text = "Open the file. Then save it."
        self.assertEqual(dedup_final(text), text)

    def test_single_sentence_untouched(self) -> None:
        self.assertEqual(dedup_final("Just one sentence."), "Just one sentence.")


class SentenceBoundaryTests(unittest.TestCase):
    def test_detects_terminal_punctuation(self) -> None:
        self.assertTrue(ends_sentence("That is all."))
        self.assertTrue(ends_sentence("Really?"))
        self.assertTrue(ends_sentence("Stop!  "))

    def test_unterminated_chunk_is_open(self) -> None:
        self.assertFalse(ends_sentence("and then we"))
        self.assertFalse(ends_sentence(""))

    def test_strip_trailing_period_keeps_question_mark(self) -> None:
        self.assertEqual(strip_trailing_period("done."), "done")
        self.assertEqual(strip_trailing_period("done?"), "done?")
        self.assertEqual(strip_trailing_period("done"), "done")


class ContinuationCaseTests(unittest.TestCase):
    def test_lowercases_continuation(self) -> None:
        self.assertEqual(
            normalize_continuation_case("And then we ship", True), "and then we ship"
        )

    def test_new_sentence_keeps_capital(self) -> None:
        self.assertEqual(
            normalize_continuation_case("And then we ship", False), "And then we ship"
        )

    def test_acronym_is_not_lowercased(self) -> None:
        self.assertEqual(normalize_continuation_case("SDK access", True), "SDK access")

    def test_standalone_i_is_not_lowercased(self) -> None:
        self.assertEqual(
            normalize_continuation_case("I will ask you", True), "I will ask you"
        )

    def test_short_text_is_safe(self) -> None:
        self.assertEqual(normalize_continuation_case("A", True), "A")
        self.assertEqual(normalize_continuation_case("", True), "")


class CorrectionParsingTests(unittest.TestCase):
    def test_parses_rules_and_ignores_comments(self) -> None:
        rules, errors = parse_corrections(
            [
                "# a comment",
                "",
                "dashport => dashboard",
                "vox type => voxtype   # trailing comment",
            ]
        )
        self.assertEqual(errors, [])
        self.assertEqual([r.source for r in rules], ["dashport", "vox type"])

    def test_reports_malformed_lines_without_raising(self) -> None:
        rules, errors = parse_corrections(["dashport dashboard", "=> orphan"])
        self.assertEqual(rules, [])
        self.assertEqual(len(errors), 2)

    def test_missing_file_yields_no_rules(self) -> None:
        rules, errors = load_corrections(Path("/nonexistent/voxtype/corrections.txt"))
        self.assertEqual(rules, [])
        self.assertEqual(errors, [])


class CorrectionApplyTests(unittest.TestCase):
    def _rules(self, *lines: str):
        rules, errors = parse_corrections(list(lines))
        self.assertEqual(errors, [])
        return rules

    def test_replaces_word(self) -> None:
        rules = self._rules("dashport => dashboard")
        self.assertEqual(
            apply_corrections("open the dashport now", rules), "open the dashboard now"
        )

    def test_is_case_insensitive_and_preserves_capital(self) -> None:
        rules = self._rules("dashport => dashboard")
        self.assertEqual(apply_corrections("Dashport is open", rules), "Dashboard is open")

    def test_respects_word_boundaries(self) -> None:
        rules = self._rules("port => dashboard")
        self.assertEqual(apply_corrections("the portal is fine", rules), "the portal is fine")

    def test_replaces_multi_word_phrase(self) -> None:
        rules = self._rules("vox type => voxtype")
        self.assertEqual(apply_corrections("run vox type again", rules), "run voxtype again")

    def test_matches_across_whitespace_runs(self) -> None:
        rules = self._rules("vox type => voxtype")
        self.assertEqual(apply_corrections("run vox  type", rules), "run voxtype")

    def test_expansion_keeps_its_own_casing(self) -> None:
        rules = self._rules("ess dee kay => SDK")
        self.assertEqual(apply_corrections("check the ess dee kay", rules), "check the SDK")

    def test_rules_apply_in_file_order(self) -> None:
        rules = self._rules("a => b", "b => c")
        self.assertEqual(apply_corrections("a", rules), "c")

    def test_no_rules_is_identity(self) -> None:
        self.assertEqual(apply_corrections("untouched text", []), "untouched text")


class VocabularyPromptTests(unittest.TestCase):
    def test_joins_lines_and_drops_comments(self) -> None:
        prompt, warning = build_vocabulary_prompt(
            ["# terms", "voxtype, CTranslate2,", "xdotool, Wayland.", ""]
        )
        self.assertEqual(prompt, "voxtype, CTranslate2, xdotool, Wayland.")
        self.assertIsNone(warning)

    def test_empty_file_yields_empty_prompt(self) -> None:
        prompt, warning = build_vocabulary_prompt(["# only a comment", "  "])
        self.assertEqual(prompt, "")
        self.assertIsNone(warning)

    def test_overlong_prompt_is_truncated_with_warning(self) -> None:
        prompt, warning = build_vocabulary_prompt(["word " * (MAX_PROMPT_WORDS + 50)])
        self.assertEqual(len(prompt.split()), MAX_PROMPT_WORDS)
        self.assertIsNotNone(warning)

    def test_missing_file_yields_empty_prompt(self) -> None:
        prompt, warning = load_vocabulary_prompt(Path("/nonexistent/voxtype/vocab.txt"))
        self.assertEqual(prompt, "")
        self.assertIsNone(warning)


if __name__ == "__main__":
    unittest.main()
