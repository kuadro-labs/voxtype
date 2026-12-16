# 0002 — Typing backends receive text on standard input, never as a command-line argument

- **Status:** accepted
- **Date:** 2026-09-07

## Context

`type_text()` in [src/dictate.py](../../src/dictate.py) injects each transcribed
phrase into the focused window through one of three external programs. Two of
them were being handed the text as a **command-line argument**:

```
xdotool type --clearmodifiers --delay 0 -- <the transcribed phrase>
ydotool type --key-delay 0 -- <the transcribed phrase>
```

A process's arguments are exposed by the kernel at `/proc/<pid>/cmdline`. On
this machine that file is world-readable: verified 2026-09-07 that `/proc` is
mounted without `hidepid`, and that an unprivileged account can read the
arguments of a process owned by `root`. Any local user running `ps aux` in a loop therefore
sees each dictated phrase while it is being typed.

This is the only route by which transcribed text leaves the program other than
the log file and the terminal, and unlike those two it could not be switched
off. The third backend, `wtype`, was already immune — it was written to receive
the text on standard input.

## Decision

We will send the text on standard input for every backend that supports it.
`xdotool type` accepts `--file -`, which reads what to type from standard input;
the existing `_run_cmd(..., input_bytes=…)` helper already provides that channel,
so the change is the argument list and nothing else.

`ydotool` is **left unchanged**. It is not installed on this machine, so its
support for reading from a file or standard input could not be verified, and an
unverified change to a path that cannot be tested is worse than a known
limitation that is written down. The gap is recorded in the code comment and in
[privacy.md](../privacy.md).

## Alternatives considered

- **Restricting `/proc` with `hidepid=2`** — a system-wide mount option. It
  fixes the symptom for every program on the machine, but it is a change to the
  operating system rather than to voxtype, it needs root, it does not travel with
  the repository, and it would leave voxtype exposed on every other machine.
- **Accepting the exposure as negligible on a single-user machine.** Rejected:
  the account running voxtype is not the only account on the machine (a
  different one owns the checkout), the fix costs one line, and process arguments are also captured by
  process accounting and monitoring agents, which outlive the moment.
- **Forcing `wtype` as the only backend.** It has no argument exposure, but it
  requires Wayland, and this machine runs X11 (`XDG_SESSION_TYPE=x11`).

## Consequences

- `xdotool` and `wtype` no longer expose dictated text in the process table.
  `ydotool` still would, and is documented as such — it is the last-resort
  backend, reached only when the other two are absent or fail.
- The `--file -` form is a documented `xdotool` option, but it is a different
  code path inside `xdotool` than argument typing. A change here must be
  verified by typing into a real window, not only by the process exiting `0`.
- Nothing else changes: same text, same trailing space, same per-character delay.
