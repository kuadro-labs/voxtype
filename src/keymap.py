"""Keyboard-layout translation for the ydotool typing backend.

ydotool types by *physical key position* and assumes a US layout: asked to type
"?", it presses Shift + the key that carries "?" on a US keyboard. On any other
active layout that key produces something else (Italian: "_"). xdotool and wtype
send characters and let the desktop resolve the layout; ydotool cannot, because
it writes raw key events to /dev/uinput below the desktop.

The fix is a character substitution: for each character we want, find the key
(and Shift state) that produces it on the *active* layout, and hand ydotool the
US character that sits on that same key. Example, Italian: "?" is Shift+the key
right of 0; on a US keyboard Shift+that key is "_"; so we send "_" and the
desktop, reading the key through the Italian layout, shows "?".

Only keys reachable with no modifier or Shift are covered. Characters that need
AltGr (Italian: @ # [ ] { } ~ ` €) cannot be expressed this way and are dropped;
the caller logs them. See docs/adr/0006-ydotool-layout-translation.md.
"""

from __future__ import annotations

# Typographic characters Whisper sometimes emits, folded to what a keyboard has.
_NORMALIZE = {
    "’": "'",  # ’ right single quote / apostrophe
    "‘": "'",  # ‘
    "“": '"',  # “
    "”": '"',  # ”
    "…": "...",  # …
    "–": "-",  # – en dash
    "—": "-",  # — em dash
    " ": " ",  # no-break space
}

# Italian (xkb "it"), desired character -> US character on the same key/shift.
# Letters, digits and space are identical on both layouts and are not listed.
_IT = {
    # number row, shifted
    "!": "!", '"': "@", "£": "#", "$": "$", "%": "%", "&": "^",
    "/": "&", "(": "*", ")": "(", "=": ")",
    # key right of 0 (US - _)
    "'": "-", "?": "_",
    # key right of that (US = +)
    "ì": "=", "^": "+",
    # top row right (US [ { and ] })
    "è": "[", "é": "{", "+": "]", "*": "}",
    # home row right (US ; : and ' ")
    "ò": ";", "ç": ":", "à": "'", "°": '"',
    # key above Enter on ISO boards (US \ |)
    "ù": "\\", "§": "|",
    # key left of 1 (US ` ~)
    "\\": "`", "|": "~",
    # bottom row right (US , < . > / ?)
    ",": ",", ";": "<", ".": ".", ":": ">", "-": "/", "_": "?",
}

# Capital accented vowels have no key of their own on the Italian layout; the
# usual way to type them there is the letter followed by an apostrophe.
_IT_CAPITAL_ACCENTS = {"À": "A'", "È": "E'", "É": "E'", "Ì": "I'", "Ò": "O'", "Ù": "U'"}

LAYOUTS = {"it": _IT}


def _is_plain(ch: str) -> bool:
    """Letters, digits and space: the same key on every supported layout."""
    return ch == " " or ("a" <= ch.lower() <= "z") or ("0" <= ch <= "9")


def normalize(text: str) -> str:
    return "".join(_NORMALIZE.get(ch, ch) for ch in text)


def remap_for_ydotool(text: str, layout: str) -> tuple[str, str]:
    """Return (text to give ydotool, characters that could not be typed).

    layout "us" (or empty) returns the text unchanged. An unknown layout is
    treated as "us"; the caller is expected to have warned about it.
    """
    table = LAYOUTS.get(layout)
    if table is None:
        return text, ""

    text = normalize(text)
    if layout == "it":
        text = "".join(_IT_CAPITAL_ACCENTS.get(ch, ch) for ch in text)

    out: list[str] = []
    dropped: list[str] = []
    for ch in text:
        if _is_plain(ch) or ch == "\n":
            out.append(ch)
        elif ch in table:
            out.append(table[ch])
        else:
            dropped.append(ch)
    return "".join(out), "".join(dropped)
