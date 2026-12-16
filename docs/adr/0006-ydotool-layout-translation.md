# 0006 — Translate characters for the active keyboard layout before ydotool types them

- **Status:** accepted
- **Date:** 2026-12-16

## Context

ADR 0005 made `ydotool` the typing backend on GNOME Wayland and recorded a known
limitation: `ydotool` types **US key positions**. It maps each character to the
key that carries it on a US keyboard and writes that key to `/dev/uinput`; the
desktop then reads the key through whatever layout is active. `xdotool` and
`wtype` send characters instead, so the desktop's layout never mattered before.

On the reference machine (xkb layout `it`), dictating *"Is it working? Yes,
it's working."* produced `Is it working_ Yes, itàs working.` — `?` became `_`
and `'` became `à`. Accented letters (è, à, ò, ù, ì), which Italian dictation
needs, cannot be typed at all through the US mapping.

## Decision

We will translate the text before handing it to `ydotool`: for each wanted
character, find the key and Shift state that produce it on the active layout,
and send the US character that sits on that same key (Italian `?` is Shift +
the key right of `0`; on a US keyboard that is `_`; so we send `_`). The table
lives in `src/keymap.py`, is selected with `VOXTYPE_YDOTOOL_LAYOUT` (default
`us` = no translation), and ships with `it`.

Characters the layout reaches only with AltGr (Italian: `@ # [ ] { } ~ \` €`)
cannot be expressed as a US character and are **skipped**, with a `WARN` that
names the characters (not the phrase). Capital accented vowels, which have no
key on the Italian layout, are typed as letter + apostrophe (`È` → `E'`), the
usual convention there. Typographic quotes and dashes are folded to their
keyboard equivalents first.

The table is tested end to end: `tests/test_keymap.py` simulates the Italian
layout reading US key presses and checks every entry comes out as intended.

## Alternatives considered

- **Detect the layout automatically** (`gsettings get
  org.gnome.desktop.input-sources`). GNOME-specific, the active source can
  change during a session, and a wrong guess types wrong characters silently.
  An explicit setting that appears on the `START` line is predictable.
- **Send AltGr chords with `ydotool key`** for the missing characters. Possible,
  but it bypasses `ydotool type` for part of the text, interleaving two
  mechanisms per phrase; dictation rarely produces those characters.
- **Type through the clipboard** (`wl-copy` + paste). Handles every character,
  but overwrites the user's clipboard and needs a different paste shortcut in
  terminals.
- **Switch the desktop layout to US while typing.** Visible to the user and
  racy with their own typing.

## Consequences

- With `VOXTYPE_YDOTOOL_LAYOUT=it`, all Italian punctuation reachable without
  AltGr and the lowercase accented letters type correctly.
- `@ # [ ] { } ~ \` €` are dropped on the Italian layout; a dictated e-mail
  address loses its `@`. The `WARN` line makes this visible.
- The setting must match the **active** desktop layout. If the user switches
  layout, typed punctuation will be wrong until the setting is changed.
- Another layout needs a new table in `keymap.py` and a round-trip test like
  the Italian one.
- Only the `ydotool` path is affected; `xdotool` and `wtype` are unchanged.
