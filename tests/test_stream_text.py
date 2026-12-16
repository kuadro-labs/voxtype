#!/usr/bin/env python3

import sys
from pathlib import Path
import unittest

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from stream_text import compute_delta, normalize_line


class StreamTextTests(unittest.TestCase):
    def test_normalize_line_collapses_spaces(self) -> None:
        self.assertEqual(normalize_line("  hello   world  \n"), "hello world")

    def test_normalize_line_filters_noise(self) -> None:
        self.assertEqual(normalize_line("[BLANK_AUDIO]\n"), "")
        self.assertEqual(normalize_line("[Start speaking]\n"), "")

    def test_compute_delta_first_line(self) -> None:
        self.assertEqual(compute_delta("", "hello world"), "hello world")

    def test_compute_delta_identical(self) -> None:
        self.assertEqual(compute_delta("hello world", "hello world"), "")

    def test_compute_delta_prefix_append(self) -> None:
        self.assertEqual(
            compute_delta("hello world", "hello world again"),
            "again",
        )

    def test_compute_delta_overlap_append(self) -> None:
        self.assertEqual(
            compute_delta("this is a test", "a test sentence"),
            "sentence",
        )

    def test_compute_delta_no_overlap(self) -> None:
        self.assertEqual(
            compute_delta("completely different", "new phrase"),
            "new phrase",
        )

    def test_compute_delta_repeated_context_prefix(self) -> None:
        # whisper rolling window: "old.old.old.new bit" -> should return "new bit"
        self.assertEqual(
            compute_delta("something else", "I need code.I need code.I need code.and done"),
            "and done",
        )

    def test_compute_delta_repeated_context_no_remainder(self) -> None:
        # pure repetition with no new text -> return full (can't do better)
        result = compute_delta("", "hello.hello.hello")
        # acceptable: either "" or "hello" — should not return the full triple
        self.assertNotEqual(result, "hello.hello.hello")


if __name__ == "__main__":
    unittest.main()

