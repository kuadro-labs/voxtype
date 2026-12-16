# 0004 — Logging is off by default and selected by a bare digit argument

- **Status:** accepted
- **Date:** 2026-09-07
- **Supersedes:** [0001 — Which log files are written, where they live, and how they are switched off](0001-logging-model.md)

> **Amendment, 2026-09-08 — filename only, the decision is unchanged.** The
> diagnostics file was renamed from `realtimestt-YYYYMMDD-HHMMSS.log` to
> `diagnostics-YYYYMMDD-HHMMSS.log`, and the code identifiers followed
> (`STT_LOG_FILE` → `DIAGNOSTICS_FILE`). Reason: the old name was the name of
> the library that produces the file, so one token meant two things — a library
> that always runs, and a file that is written only on request. That collision
> caused a real misreading within a day: the shutdown message
> `RealtimeSTT shutting down` was taken as evidence that something had started
> without being asked. A name should say what a thing holds, not who wrote it.
>
> This is recorded as an amendment rather than a superseding record because the
> decision — logging off by default, selected by a bare digit — is untouched.
> Only an implementation detail named inside it changed. Read
> `realtimestt-*.log` as `diagnostics-*.log` wherever it appears below.

## Context

[ADR-0001](0001-logging-model.md) made logging switchable but kept the session
log **on** by default, selected through the `VOXTYPE_LOG` environment variable.
Two problems surfaced immediately, before any of it was committed.

**The default was wrong for what this program is.** voxtype's output is a
transcript of everything its user says. ADR-0001 treated that like an
application log — on unless suppressed. Recording someone's speech should be a
thing they ask for, not a thing they have to discover and switch off.

**The interface did not fit how the program is actually launched.** The user
runs one word:

```
$ voxtype
```

Reaching an environment variable from there means either typing
`VOXTYPE_LOG=1 voxtype` — prefix syntax that has to be explained and remembered
— or editing `~/bin/voxtype` for every change, including the trap that a plain
`export` in the wrapper silently overrides anything typed on the command line.
Neither is a switch someone flips a few times a day.

A words-based command vocabulary (`voxtype log`, `voxtype log-all`) was proposed
and rejected by the user in favour of digits.

## Decision

**Nothing is written unless asked for.** A bare digit argument selects the logs,
using the same independent bits as ADR-0001 so that `1 + 2 = 3` still holds:

```bash
voxtype        # default — no files, no directory, no trace
voxtype 1      # session log — what you dictated
voxtype 2      # engine diagnostics — contains no dictated text
voxtype 3      # both
```

- The digit may appear **anywhere** in the arguments and combines with `debug`
  in any order: `voxtype 3 debug` and `voxtype debug 3` are the same.
- `VOXTYPE_LOG` survives for scripting, with the same numbering and a default of
  `0`. **A command-line digit beats the environment variable**, so a one-off
  `voxtype 3` still works when a wrapper exports a different default.
- **An unrecognised digit is refused**, with a usage message and a non-zero exit
  status, rather than silently falling back to a default. `voxtype 4` prints the
  four valid forms and stops.
- Everything else from ADR-0001 is carried forward unchanged: the location
  (`~/.local/share/voxtype`, overridable with `VOXTYPE_LOG_DIR`), one file per
  launch, lazy directory creation, `VOXTYPE_QUIET` as a separate axis, and
  `no_log_file=True` so RealtimeSTT never writes into the working directory.

Argument forwarding changes to make this reachable: `voxtype_launch` now shifts
the model directory and forwards `"$@"`; the two shortcut scripts forward `"$@"`
instead of only `$1`; and `voxtype.sh` no longer treats a bare digit as a model
directory.

## Alternatives considered

- **Words instead of digits** — `voxtype log`, `voxtype log-all`. Recommended at
  the time, on the grounds that a number is only readable next to its table, and
  that the numbering had already shifted meaning once between two drafts. The
  user chose digits after seeing both. Digits are shorter to type, and the
  ambiguity that motivated the recommendation is gone now that `0` is not
  overloaded: absent and `0` both mean "nothing".
- **Keeping the environment variable as the only interface.** Rejected: it is
  not reachable from the one-word launch that is the actual daily use.
- **A `--log=N` flag.** Rejected for consistency — this launcher's existing
  vocabulary is bare words (`init`, `debug`), not flags.
- **Silently clamping an out-of-range digit**, as ADR-0001 did for the
  environment variable. Rejected for the command line: a typo that silently
  changes what is recorded is exactly the failure a privacy setting must not
  have. The environment variable keeps clamping, because a script that sets it
  wrongly should not stop dictation.

## Consequences

- **Existing habits break.** `VOXTYPE_LOG=1` is no longer the default state;
  anyone relying on a session log appearing automatically now gets nothing.
  This is the intended change, and it is recorded in
  [CHANGELOG.md](../../CHANGELOG.md).
- **The fine-tuning harvest needs logging deliberately enabled.** Its data
  source is the session log, so `voxtype 1` has to become a habit for as long as
  that work is in progress.
- **The corpus has no backup, and that is now a known hazard.** The accumulating
  `session.log` (7,055 phrases from before 2026-09-07) was deleted on 2026-09-07,
  hours after this record was written, and was not recoverable — not in the
  desktop Trash, and not from an SSD in practice. The erase instructions in
  [privacy.md](../privacy.md#erasing-what-exists) were partly to blame: a bare
  `rm -rf ~/.local/share/voxtype` sat at the top of the document next to the
  everyday commands, with no warning that it destroys training data. It now
  leads with `ls`, and tells you to copy the corpus out first. Anyone collecting
  for fine-tuning should back the log up periodically; voxtype does not.
- A bare digit is now reserved. A model directory whose name is only digits can
  no longer be passed positionally; use a path with a separator (`./1`).
