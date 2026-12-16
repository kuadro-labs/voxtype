# 0001 — Which log files are written, where they live, and how they are switched off

- **Status:** superseded by [0004 — Logging is off by default and selected by a bare digit argument](0004-logging-off-by-default.md)
- **Date:** 2026-09-07

> ⚠️ **Superseded the same day.** The default flipped from "session log on" to
> "write nothing", and the interface moved from the `VOXTYPE_LOG` environment
> variable to a bare digit argument. Read [0004](0004-logging-off-by-default.md)
> for what is true now; this record is kept for the reasoning that still holds —
> the file location, the per-launch split, and why the logs are two independent
> bits rather than one on/off switch. The diagnostics file was also renamed
> from `realtimestt-*.log` to `diagnostics-*.log` on 2026-09-08 — see the
> amendment at the top of [0004](0004-logging-off-by-default.md).

## Context

voxtype transcribes speech and writes the result to disk. That text is the most
private thing the program handles, so where it is written, and whether it is
written at all, is a decision the user must be able to make.

Before this record, the behaviour was fixed and partly accidental:

- `~/.local/share/voxtype/session.log` was always written, with no way to turn
  it off. One file, appended forever — 1 MB and 7,055 phrases by 2026-09-06.
- `realtimesst.log` — RealtimeSTT's own diagnostic log — was written **into the
  current working directory**, wherever the program happened to be launched
  from. `debug` mode forced it on, so running `voxtype debug` from any directory
  left a file there. It is switched by `VOXTYPE_STT_LOG_FILE`, a second variable
  with a different name shape and no relation to the first.
- `LOG_DIR.mkdir()` ran at import, so the directory was created even when
  nothing would be written into it.

Two facts about this machine shaped the location decision, both verified
2026-09-07:

- The checkout is `drwxrwsr-x`, owned by a different account than the one that
  runs dictation and shared through a group. The trailing `r-x` makes it
  readable by **every** user on the machine. The home directory above the log
  location is `drwx------`, readable only by its owner.
- [.gitignore](../../.gitignore) ignores `realtimesst.log` by exact name and has
  no `*.log` rule, so `session.log`, `session-20260907-071500.log` and
  `logs/session.log` inside the repository would all be staged by `git add -A`.
  The repository is intended for public publication.

## Decision

We will replace both switches with one variable, `VOXTYPE_LOG`, read as a set of
independent bits so that each log can be enabled alone or together:

| Value | `session-*.log` | `realtimestt-*.log` |
|---|---|---|
| `0` | no | no |
| `1` *(default)* | yes | no |
| `2` | no | yes |
| `3` | yes | yes |

- **`0` writes nothing and creates no directory.** The `mkdir` moves out of
  import time to the point where a file is actually opened.
- **Both files default to `~/.local/share/voxtype/`**, overridable per run with
  `VOXTYPE_LOG_DIR`. The RealtimeSTT log no longer lands in the working
  directory: voxtype attaches its own file handler to the `realtimestt` logger
  before constructing the recorder, and always passes `no_log_file=True` so the
  library never creates its own.
- **One file per launch**, named `session-YYYYMMDD-HHMMSS.log` and
  `realtimestt-YYYYMMDD-HHMMSS.log`, timestamped at startup.
- **Terminal output is a separate axis**, controlled by `VOXTYPE_QUIET=1`.
  Printing to the terminal is not file logging and must not be conflated with
  it: `VOXTYPE_LOG=0` still shows the program working on screen.
- **`debug` no longer forces any log file on.** It continues to mean "transcribe
  and print, but do not type", and it still enables typing diagnostics.

The existing `~/.local/share/voxtype/session.log` is left in place, untouched.
It holds the phrase history the fine-tuning harvest reads, so tooling matches
`session*.log` and picks up both the old single file and the new per-launch ones.

## Alternatives considered

- **One switch for both logs, on or off together** — the first proposal. It
  cannot express "diagnose a problem without recording what I dictated", which
  is the case that matters most for a dictation program.
- **Writing the logs inside the repository**, requested during the discussion so
  that they sit next to the code. Rejected on the two verified facts above: it
  moves the text from a directory only the owner can read into one every user on
  the machine can read, and it puts 7,000 dictated sentences one `git add -A`
  away from a public repository. `VOXTYPE_LOG_DIR` gives the same freedom
  without making the risky location the default.
- **A `notext` mode** — keep the file for diagnostics but replace the
  transcribed words with a character count. Dropped: with per-launch files and
  `VOXTYPE_LOG=0` both available, it earned too little for a third state in
  every code path that logs.
- **Keeping `VOXTYPE_STT_LOG_FILE` as an alias** for `VOXTYPE_LOG=2`. Rejected —
  two names for one behaviour is how documentation drifts. It is removed, and
  the removal is recorded in [CHANGELOG.md](../../CHANGELOG.md).

## Consequences

- **`VOXTYPE_STT_LOG_FILE` no longer exists.** This is a breaking change to a
  documented variable. Every table that listed it must be updated.
- Deleting one session's dictation becomes deleting one file. Erasing everything
  becomes one `rm` of a directory, documented in [privacy.md](../privacy.md).
- Anything that reads the log must glob `session*.log`, not a fixed name. The
  vocabulary harvest for fine-tuning does.
- Long dictation days produce more files rather than one growing file. Accepted:
  selective deletion matters more here than tidiness.
- Turning logging off removes the evidence needed to diagnose a problem *after*
  it happens. `VOXTYPE_LOG=3` remains the answer when something misbehaves.
