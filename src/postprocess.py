#!/usr/bin/env python3
"""
Pure text post-processing for finalized transcription chunks.

Everything here is side-effect free and independently testable — no audio, no
model, no environment reads. `dictate.py` wires these functions together in
`on_final()`; `tests/test_postprocess.py` exercises them directly.

Pipeline order applied by the caller:

    raw whisper text
      → dedup_final          (drop the echoed partial sentence Whisper repeats)
      → apply_corrections    (user dictionary: misheard → intended)
      → strip_trailing_period
      → normalize_continuation_case
"""

from __future__ import annotations

import re
from pathlib import Path

# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------
_SENT_RE = re.compile(r"(?<=[.!?])\s*")

# Terminal punctuation that means Whisper considered the phrase a finished
# sentence. Only meaningful when RealtimeSTT's `ensure_sentence_ends_with_period`
# is False — otherwise every chunk is force-terminated with "." and the signal
# is destroyed.
_TERMINAL_PUNCT = ".!?"


def dedup_final(text: str) -> str:
    """Remove a trailing repeated/partial sentence that echoes the start.

    Pattern: 'Hello world. Hello world.'  -> 'Hello world.'
             'Check this program. Check this.' -> 'Check this program.'
    """
    parts = [s.strip() for s in _SENT_RE.split(text.strip()) if s.strip()]
    if len(parts) <= 1:
        return text
    first = parts[0].lower().rstrip(_TERMINAL_PUNCT)
    last = parts[-1].lower().rstrip(_TERMINAL_PUNCT)
    # last is a prefix of first -> it's a partial repeat -> drop it
    if last and first.startswith(last):
        return parts[0]
    return text


def ends_sentence(text: str) -> bool:
    """True if the chunk ends on terminal punctuation (a real sentence break)."""
    return text.rstrip().endswith(tuple(_TERMINAL_PUNCT))


def strip_trailing_period(text: str) -> str:
    """Drop a trailing '.' so consecutive chunks flow into one another.

    '?' and '!' are kept: they carry meaning a period does not, and Whisper only
    emits them when it is fairly confident about the sentence type.
    """
    return text[:-1] if text.endswith(".") else text


def normalize_continuation_case(text: str, continue_sentence: bool) -> str:
    """Lowercase a TitleCase chunk that continues the previous, unfinished one.

    Whisper capitalizes every chunk it transcribes, because each chunk is decoded
    as a standalone utterance. When the previous chunk did *not* end a sentence,
    this one is a mid-sentence continuation and must not start with a capital.

    'I' and other single-letter words are left alone (text[1] is not a lowercase
    letter, so acronyms like 'SDK' and 'UI' are also safe).
    """
    if not continue_sentence:
        return text
    if len(text) >= 2 and text[0].isupper() and text[1].islower():
        return text[0].lower() + text[1:]
    return text


# ---------------------------------------------------------------------------
# User correction dictionary
# ---------------------------------------------------------------------------
# No amount of decoder tuning fixes a domain word the model has never heard —
# "dashboard" comes out as "dashport", a product name comes out as nonsense.
# A deterministic, offline substitution pass is the honest fix for those.
#
# File format (one rule per line, '#' starts a comment):
#
#     dashport      => dashboard
#     vox type      => voxtype
#     see translate => CTranslate2
#
# Matching is case-insensitive and word-boundary anchored, so "dashport" does not
# match inside "dashportal". Multi-word left-hand sides are supported; runs of
# whitespace in the left-hand side match any whitespace in the transcript.
_RULE_SEP = "=>"


class Correction:
    """A single compiled misheard→intended substitution rule."""

    __slots__ = ("pattern", "replacement", "source")

    def __init__(self, pattern: re.Pattern[str], replacement: str, source: str) -> None:
        self.pattern = pattern
        self.replacement = replacement
        self.source = source


def parse_corrections(lines: list[str]) -> tuple[list[Correction], list[str]]:
    """Compile correction rules from raw file lines.

    Returns (rules, errors). Malformed lines are reported rather than raised —
    a typo in a config file must never stop dictation from starting.
    """
    rules: list[Correction] = []
    errors: list[str] = []

    for lineno, raw in enumerate(lines, start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if _RULE_SEP not in line:
            errors.append(f"line {lineno}: missing '{_RULE_SEP}' separator: {line!r}")
            continue
        lhs, rhs = line.split(_RULE_SEP, 1)
        lhs = lhs.strip()
        rhs = rhs.strip()
        if not lhs:
            errors.append(f"line {lineno}: empty left-hand side: {line!r}")
            continue
        # Whitespace in the phrase matches any whitespace run in the transcript.
        body = r"\s+".join(re.escape(tok) for tok in lhs.split())
        # \b is wrong when the phrase starts/ends on a non-word char (e.g. "C++"),
        # so anchor on a lookaround that only demands a word boundary where one
        # can actually exist.
        prefix = r"\b" if lhs[0].isalnum() or lhs[0] == "_" else r"(?<!\S)"
        suffix = r"\b" if lhs[-1].isalnum() or lhs[-1] == "_" else r"(?!\S)"
        try:
            pattern = re.compile(prefix + body + suffix, re.IGNORECASE)
        except re.error as exc:  # pragma: no cover - re.escape makes this unreachable
            errors.append(f"line {lineno}: {exc}")
            continue
        rules.append(Correction(pattern, rhs, lhs))

    return rules, errors


def load_corrections(path: Path) -> tuple[list[Correction], list[str]]:
    """Load correction rules from `path`. A missing file yields no rules."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return [], []
    except OSError as exc:
        return [], [f"could not read {path}: {exc}"]
    return parse_corrections(lines)


def _match_case(matched: str, replacement: str) -> str:
    """Carry the matched text's capitalization over to the replacement.

    'Dashport' -> 'Dashboard', 'dashport' -> 'dashboard'. An all-caps match is
    left to the replacement's own casing: rules like 'ess dee kay => SDK' already
    spell the intended form, and upper-casing a multi-word expansion is wrong.
    """
    if not matched or not replacement:
        return replacement
    if matched[0].isupper() and replacement[0].islower():
        return replacement[0].upper() + replacement[1:]
    return replacement


def apply_corrections(text: str, rules: list[Correction]) -> str:
    """Apply every rule, in file order, to `text`."""
    for rule in rules:
        text = rule.pattern.sub(
            lambda m, r=rule.replacement: _match_case(m.group(0), r), text
        )
    return text


# ---------------------------------------------------------------------------
# Vocabulary prompt
# ---------------------------------------------------------------------------
# Whisper accepts an `initial_prompt` that biases decoding toward the words it
# contains — the standard way to teach it names, jargon and spellings without
# retraining. The prompt shares the decoder's context window, so it is capped:
# faster-whisper truncates beyond half the context (224 tokens). Keeping it well
# under that also keeps it from crowding out the audio.
MAX_PROMPT_WORDS = 180


def build_vocabulary_prompt(lines: list[str]) -> tuple[str, str | None]:
    """Turn vocabulary-file lines into a single initial_prompt string.

    Returns (prompt, warning). Comments and blank lines are dropped; the rest is
    joined into one block of text, because Whisper conditions best on a prompt
    that reads like a transcript it just produced.
    """
    kept = []
    for raw in lines:
        line = raw.split("#", 1)[0].strip()
        if line:
            kept.append(line)
    prompt = " ".join(kept).strip()
    if not prompt:
        return "", None

    words = prompt.split()
    if len(words) > MAX_PROMPT_WORDS:
        prompt = " ".join(words[:MAX_PROMPT_WORDS])
        return prompt, (
            f"vocabulary prompt truncated to {MAX_PROMPT_WORDS} words "
            f"(was {len(words)}); Whisper ignores prompts past ~224 tokens"
        )
    return prompt, None


def load_vocabulary_prompt(path: Path) -> tuple[str, str | None]:
    """Load and build the initial_prompt from `path`. Missing file -> empty."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return "", None
    except OSError as exc:
        return "", f"could not read {path}: {exc}"
    return build_vocabulary_prompt(lines)
