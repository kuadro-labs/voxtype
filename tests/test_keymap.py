#!/usr/bin/env python3

import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from keymap import LAYOUTS, normalize, remap_for_ydotool

# What a US key position types, for every printable ASCII character ydotool
# knows: (key, shift). Used to check the Italian table end to end.
_US_KEYS = {}
for _plain, _shifted, _key in [
    ("`", "~", "GRAVE"), ("1", "!", "1"), ("2", "@", "2"), ("3", "#", "3"),
    ("4", "$", "4"), ("5", "%", "5"), ("6", "^", "6"), ("7", "&", "7"),
    ("8", "*", "8"), ("9", "(", "9"), ("0", ")", "0"), ("-", "_", "MINUS"),
    ("=", "+", "EQUAL"), ("[", "{", "LEFTBRACE"), ("]", "}", "RIGHTBRACE"),
    (";", ":", "SEMICOLON"), ("'", '"', "APOSTROPHE"), ("\\", "|", "BACKSLASH"),
    (",", "<", "COMMA"), (".", ">", "DOT"), ("/", "?", "SLASH"),
]:
    _US_KEYS[_plain] = (_key, False)
    _US_KEYS[_shifted] = (_key, True)

# What the Italian layout (xkb "it") types for each key, without and with Shift.
_IT_KEYS = {
    "GRAVE": ("\\", "|"), "1": ("1", "!"), "2": ("2", '"'), "3": ("3", "£"),
    "4": ("4", "$"), "5": ("5", "%"), "6": ("6", "&"), "7": ("7", "/"),
    "8": ("8", "("), "9": ("9", ")"), "0": ("0", "="), "MINUS": ("'", "?"),
    "EQUAL": ("ì", "^"), "LEFTBRACE": ("è", "é"), "RIGHTBRACE": ("+", "*"),
    "SEMICOLON": ("ò", "ç"), "APOSTROPHE": ("à", "°"), "BACKSLASH": ("ù", "§"),
    "COMMA": (",", ";"), "DOT": (".", ":"), "SLASH": ("-", "_"),
}


def _type_on_italian(us_text: str) -> str:
    """Simulate ydotool typing us_text while the desktop layout is Italian."""
    out = []
    for ch in us_text:
        if ch in _US_KEYS:
            key, shift = _US_KEYS[ch]
            out.append(_IT_KEYS[key][1 if shift else 0])
        else:
            out.append(ch)  # letters, digits, space
    return "".join(out)


class ItalianLayoutTests(unittest.TestCase):
    def test_every_entry_round_trips(self) -> None:
        for want, send in LAYOUTS["it"].items():
            with self.subTest(char=want):
                self.assertEqual(_type_on_italian(send), want)

    def test_question_and_apostrophe(self) -> None:
        sent, dropped = remap_for_ydotool("Is it working? Yes, it's working.", "it")
        self.assertEqual(_type_on_italian(sent), "Is it working? Yes, it's working.")
        self.assertEqual(dropped, "")

    def test_accented_lowercase(self) -> None:
        text = "perché è già là, più così però"
        sent, dropped = remap_for_ydotool(text, "it")
        self.assertEqual(_type_on_italian(sent), text)
        self.assertEqual(dropped, "")

    def test_capital_accent_becomes_letter_apostrophe(self) -> None:
        sent, _ = remap_for_ydotool("È vero", "it")
        self.assertEqual(_type_on_italian(sent), "E' vero")

    def test_typographic_quotes_are_normalized(self) -> None:
        sent, dropped = remap_for_ydotool("it’s “ok”…", "it")
        self.assertEqual(_type_on_italian(sent), 'it\'s "ok"...')
        self.assertEqual(dropped, "")

    def test_altgr_characters_are_dropped_and_reported(self) -> None:
        sent, dropped = remap_for_ydotool("mail@host #1 [x]", "it")
        self.assertEqual(_type_on_italian(sent), "mailhost 1 x")
        self.assertEqual(dropped, "@#[]")

    def test_letters_digits_space_unchanged(self) -> None:
        sent, _ = remap_for_ydotool("Abc 123 XYZ", "it")
        self.assertEqual(sent, "Abc 123 XYZ")


class OtherLayoutTests(unittest.TestCase):
    def test_us_is_identity(self) -> None:
        self.assertEqual(remap_for_ydotool("it's? @#", "us"), ("it's? @#", ""))

    def test_unknown_layout_is_identity(self) -> None:
        self.assertEqual(remap_for_ydotool("it's?", "xx"), ("it's?", ""))

    def test_normalize(self) -> None:
        self.assertEqual(normalize("a—b c"), "a-b c")


if __name__ == "__main__":
    unittest.main()
