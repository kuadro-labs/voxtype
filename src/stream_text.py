#!/usr/bin/env python3
"""Utilities for cleaning whisper-stream text and extracting incremental deltas."""

from __future__ import annotations

import re

_WS_RE = re.compile(r"\s+")
_NOISE_RE = re.compile(r"^\[(?:BLANK_AUDIO|Start speaking)\]$", re.IGNORECASE)
_TS_RE = re.compile(r"^\[\d{2}:\d{2}:\d{2}\.\d+\s*-->\s*\d{2}:\d{2}:\d{2}\.\d+\]\s*")


def normalize_line(text: str) -> str:
    """Normalize a line from whisper-stream file output."""
    line = text.replace("\x00", "").replace("\r", "").strip()
    line = _TS_RE.sub("", line)  # strip VAD-mode timestamps
    line = _WS_RE.sub(" ", line).strip()
    if not line or _NOISE_RE.match(line):
        return ""
    return line


def _overlap_suffix_prefix(prev: str, curr: str, min_len: int = 6) -> int:
    """Length of the longest suffix of prev that is a prefix of curr."""
    max_k = min(len(prev), len(curr))
    for k in range(max_k, min_len - 1, -1):
        if prev[-k:] == curr[:k]:
            return k
    return 0


def _strip_repeated_prefix(text: str) -> tuple[str, str]:
    """If text is 'A.A.A.new bit', return ('A', 'new bit').
    Finds the shortest repeating unit at the start and strips all repetitions.
    Returns (repeated_unit, remainder) or ("", text) if no repetition found."""
    # Try splitting on sentence-boundary chars to find repeated unit
    for sep in (".", "!", "?"):
        parts = text.split(sep)
        if len(parts) < 3:
            continue
        unit = parts[0].strip()
        if not unit or len(unit) < 4:
            continue
        # Count how many times unit repeats from the start
        i = 0
        while i < len(parts) and parts[i].strip() == unit:
            i += 1
        if i >= 2:
            remainder = sep.join(parts[i:]).strip()
            return unit, remainder
    return "", text


def compute_delta(prev: str, curr: str) -> str:
    """Return only new text to append based on previous emitted line."""
    prev_n = normalize_line(prev)
    curr_n = normalize_line(curr)

    if not curr_n:
        return ""
    if not prev_n:
        # Strip leading repetition even on first line
        unit, remainder = _strip_repeated_prefix(curr_n)
        if unit:
            return remainder if remainder else unit
        return curr_n
    if curr_n == prev_n:
        return ""

    if curr_n.startswith(prev_n):
        return curr_n[len(prev_n):].lstrip()

    overlap = _overlap_suffix_prefix(prev_n, curr_n)
    if overlap > 0:
        return curr_n[overlap:].lstrip()

    # Check for rolling-window repetition: curr may be "old.old.old.new"
    # The repeated unit should match what we last typed (or end of prev)
    _, remainder = _strip_repeated_prefix(curr_n)
    if remainder and remainder != curr_n:
        # Only use stripped version if remainder is genuinely new vs prev
        if not prev_n.endswith(remainder) and remainder != prev_n:
            return remainder

    return curr_n
