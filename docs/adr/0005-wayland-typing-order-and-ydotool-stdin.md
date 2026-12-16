# 0005 — On Wayland, try ydotool before xdotool; ydotool receives text on standard input

- **Status:** accepted
- **Date:** 2026-12-16

## Context

On 2026-12-16 the reference machine was upgraded from Ubuntu 24.04 to 26.04
(GNOME 50, Xwayland 24.1, `XDG_SESSION_TYPE=wayland`). Afterwards voxtype
transcribed correctly and logged `TYPE | WIN=xdotool`, but no text reached the
focused window. Measured on that machine:

- **`xdotool` exits 0 while typing nothing.** Xwayland now runs with
  `-enable-ei-portal`, so synthetic X11 input (XTEST) is routed through the
  desktop's Remote Desktop portal. GNOME shows a "Remote Desktop — Allow Remote
  Interaction" dialog; with or without approving it, the keystrokes did not
  arrive. `xdotool` cannot see this and reports success.
- **`wtype` cannot work on GNOME.** Mutter does not implement the Wayland
  virtual-keyboard protocol: `wtype -` fails with *"Compositor does not support
  the virtual keyboard protocol"*.
- **`wtype` had also been failing everywhere since 2026-07-13**, independently
  of the desktop. Commit `2a16b4a` made the default `VOXTYPE_TYPING_DELAY_MS`
  `0`, and `wtype -d 0` exits 1 with *"Invalid sleep time"* before it connects
  to the compositor. The failure was masked because `auto` fell through to
  `xdotool`.
- **`ydotool` works.** It writes to the kernel's `/dev/uinput`, below the
  compositor, so no portal is involved. Verified: the `ydotoold virtual device`
  is registered as a keyboard, Caps Lock toggled through it changes the LED
  state GNOME sets, and dictated text appears in the focused window.

With the previous Wayland order, `wtype → xdotool → ydotool`, `auto` stopped at
`xdotool`'s false success and never reached the one backend that works.

ADR 0002 left `ydotool` passing the text as a command-line argument because it
was not installed and its stdin support could not be verified. It is now
installed (1.0.4), and `ydotool type --help` documents `-f, --file=PATH … may
also be '-' to read from stdin`.

## Decision

We will try backends on Wayland in the order **`wtype` → `ydotool` →
`xdotool`**. The X11 order (`xdotool → wtype → ydotool`) is unchanged.

We will pass `wtype`'s `-d` flag only when the delay is positive.

We will send `ydotool` its text on standard input (`ydotool type --file -`),
completing ADR 0002 for all three backends.

## Alternatives considered

- **Keep `xdotool` second and detect its silent failure.** There is no signal to
  detect: it exits 0 and prints nothing. Reading the focused window back would
  need per-application support and still race with the user.
- **Approve the portal and keep `xdotool`.** The dialog appeared, but approving
  it did not make the keystrokes arrive on this machine, and a permission prompt
  is a poor fit for a tool meant to run in the background.
- **Put `ydotool` first on Wayland.** It needs a running `ydotoold` and access
  to `/dev/uinput`; where `wtype` works (wlroots compositors, KDE), it needs no
  setup, and it fails loudly where it does not, so leaving it first costs one
  failed call on GNOME.
- **Type through the clipboard (`wl-copy` + a paste keystroke).** Layout
  independent and handles every character, but it overwrites the user's
  clipboard and terminals need a different paste shortcut. Not chosen now;
  worth revisiting for non-US keyboard layouts (see Consequences).

## Consequences

- On GNOME 50 Wayland, `auto` now reaches `ydotool`; forcing it with
  `VOXTYPE_TYPING_BACKEND=ydotool` skips the one failed `wtype` call.
- `ydotool` requires system setup outside this repository: the `ydotool`
  package, a running `ydotoold`, and write access to `/dev/uinput`. The setup
  used on the reference machine is in [docs/launcher.md](../launcher.md).
- Where `ydotool` is installed but `ydotoold` is not running, it fails and the
  next backend is tried, so machines without it behave as before.
- **No backend exposes dictated text in the process table any more.**
  [privacy.md](../privacy.md) is updated accordingly.
- `ydotool` types **US key positions** whatever the active layout. On a non-US
  layout (the reference machine uses Italian) letters, digits, space, `.` and
  `,` are correct, but some punctuation may come out as other characters and
  accented letters cannot be typed. This is a known limitation, not handled
  here.
- `wtype` works again where the compositor supports it, at the default delay.
