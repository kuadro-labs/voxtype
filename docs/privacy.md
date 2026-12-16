# Privacy — what voxtype writes down, and how to stop it

voxtype turns your speech into text. That text is the most sensitive thing it
handles. This document lists **every** place it goes, how to switch each one
off, and how to erase what already exists.

Why it is built this way, and what was rejected, is in
[adr/0001-logging-model.md](adr/0001-logging-model.md) and
[adr/0002-typing-via-stdin.md](adr/0002-typing-via-stdin.md).

---

## The short version

**voxtype writes nothing unless you ask it to.**

```bash
voxtype                        # default — nothing on disk, no directory, no trace
voxtype 1                      # also record what you dictate
```

To erase what has been written, see [Erasing what exists](#erasing-what-exists)
— read it first, because one of those files may be training data you want.

---

## Everything voxtype writes

| Destination | Contains your words? | On by default? | Controlled by |
|---|---|---|---|
| `~/.local/share/voxtype/session-*.log` | **yes** — every phrase | **no** | the `1` argument |
| `~/.local/share/voxtype/diagnostics-*.log` | no — timings and internal state only | no | the `2` argument |

The diagnostics file holds the **RealtimeSTT** library's internal debug messages.
RealtimeSTT is the engine that captures your microphone and it runs on every
launch; the `2` argument decides only whether its messages are written down.

| The terminal you launched from | **yes** — every phrase | yes | `VOXTYPE_QUIET` |
| Audio recordings | — | **never written at any setting** | — |
| Network | — | **never contacted at any setting** | — |

`src/dictate.py` opens exactly two files for writing, both listed above. There
is no cache, no temporary file, no clipboard use and no crash-report upload.

---

## The switches

### The number after `voxtype` — which files are written

Type a digit after the command. Nothing means nothing is written:

| Command | `session-*.log` | `diagnostics-*.log` |
|---|---|---|
| `voxtype` *(default)* | no | no |
| `voxtype 1` | **yes** | no |
| `voxtype 2` | no | yes |
| `voxtype 3` | **yes** | yes |

The two logs are independent, which is why `1 + 2 = 3`. Use `1` when you want a
record of what you dictated — the fine-tuning harvest reads it. Use `3` only
when something is misbehaving and you need to send or read the diagnostics.

With no digit, voxtype **does not even create the directory**. It leaves no
trace on disk at all.

The digit can go anywhere and combines with `debug` in either order:

```bash
voxtype 1              # record what you dictate
voxtype 3 debug        # both logs, and do not type anything
voxtype debug 3        # identical
```

A digit that is not `0`–`3` is **refused** rather than quietly ignored:

```
$ voxtype 4
voxtype: invalid log level '4'. Use one of:
  (nothing)  write no log files  [default]
  1          session log — what you dictated
  2          engine diagnostics — no dictated text
  3          both
```

### `VOXTYPE_LOG` — the same thing, for scripts

Same numbering, default `0`. It exists so a script or a wrapper can set a
standing default; **a digit typed on the command line always wins over it**, so
a one-off `voxtype 3` works even if a wrapper sets something else.

```bash
VOXTYPE_LOG=1 voxtype     # same as `voxtype 1`
```

### `VOXTYPE_QUIET` — the terminal is a separate destination

Every line is written **twice**: once to the log file, once to the terminal
window. These are independent: **plain `voxtype` writes no file but still prints
your dictated sentences on screen**, where they stay in the terminal's
scrollback until the window is closed.

```bash
VOXTYPE_QUIET=1 voxtype     # no START, READY, FINAL or TYPE lines
```

With no digit and `VOXTYPE_QUIET=1`, **none of your dictated text is recorded
anywhere** — not on disk, not on screen.

⚠️ **It does not make the terminal completely silent.** `VOXTYPE_QUIET` controls
voxtype's own output only. Two other sources print directly to the terminal and
cannot be routed through it:

| What still appears | Which stream | Where it comes from | Contains your words? |
|---|---|---|---|
| `ALSA lib …`, `jack server is not running`, `JackShmReadWritePtr …` — 28 lines on this setup | **stderr** | Linux audio libraries probing backends at startup | no |
| `RealtimeSTT shutting down`, in red, when you press Ctrl+C | **stdout** | a bare `print()` in the RealtimeSTT library's `shutdown()` method, `audio_recorder.py:1835` — it bypasses voxtype's logging entirely | no |

Neither carries transcribed text, so neither is a privacy problem — but do not
expect an empty terminal. Measured 2026-09-08: with `VOXTYPE_QUIET=1`, stdout
carried only the shutdown line and stderr carried the 28 audio-probe lines.

Because they are on **two different streams**, silencing both needs both
redirected. `2>/dev/null` alone leaves the shutdown line visible:

```bash
VOXTYPE_QUIET=1 voxtype >/dev/null 2>&1
```

That is safe only *with* `VOXTYPE_QUIET=1` already set — without it you would
also be discarding the `READY` line and any warning voxtype needs to show you.

⚠️ With `VOXTYPE_QUIET=1` there is no `READY` line, so nothing tells you the
program has finished loading and started listening. Use it when the screen
itself is the exposure — a recording, a screen share, a shared display.

### `VOXTYPE_LOG_DIR` — where the files go

Defaults to `~/.local/share/voxtype`.

⚠️ **Do not point this inside the repository**, for two reasons that are easy to
verify on your own machine:

```bash
stat -c '%A %U:%G %n' /path/to/voxtype ~ ~/.local/share
```

A checkout is typically group- and world-readable (`drwxrwsr-x`), while a home
directory is not (`drwx------`) — so moving the logs into the repository takes
them from "only you" to "every user on the machine". And [.gitignore](../.gitignore)
has no `*.log` rule, so a log there would be staged by `git add -A` and could be
pushed to a public repository. A removable drive or an encrypted directory is a
reasonable target; the repository is not.

### Making a setting permanent

Logging is already off by default, so there is nothing to add for privacy. If
you want the **opposite** — a standing default of "always record" — put this in
your `~/bin/voxtype` wrapper above the `exec` line, see [launcher.md](launcher.md):

```bash
export VOXTYPE_LOG="${VOXTYPE_LOG:-1}"
```

⚠️ Write it in that `${VAR:-default}` form, not as a plain `export VOXTYPE_LOG=1`.
The plain form makes the wrapper overwrite whatever you type, so `voxtype 3`
would silently still be `1`. The form above means *"use what was given; only if
nothing was given, use 1"* — and a digit typed on the command line overrides it
in either case.

Confirm what is actually in force from the `START` line, which echoes every
setting:

```bash
grep -h START ~/.local/share/voxtype/session*.log | tail -1
```

It reports `log=` and `quiet=`. With no logging there is no file to grep — read
the `START` line on the terminal instead.

---

## Erasing what exists

Each launch writes its own file, named `session-YYYYMMDD-HHMMSS.log`, so a
single session can be removed without touching the rest:

> ⚠️ **Look before you delete.** These files are the *only* record of what you
> have dictated, and they are the sole data source for
> [fine-tuning on your own vocabulary](../finetune/README.md). There is no
> undo: the directory is not in the desktop Trash, and on an SSD a deleted file
> is not recoverable in practice. Always run the `ls` first and read what you
> are about to remove.

```bash
ls -lh ~/.local/share/voxtype/                      # ALWAYS look first
```

Then remove only what you meant to:

```bash
rm ~/.local/share/voxtype/session-20260907-1*.log   # one afternoon
rm ~/.local/share/voxtype/diagnostics-*.log         # diagnostics only, no dictated text
```

If you keep a fine-tuning corpus, copy it out **before** clearing the directory:

```bash
cp ~/.local/share/voxtype/session*.log ~/voxtype-corpus-$(date +%Y%m%d)/
rm -rf ~/.local/share/voxtype                       # everything, no undo
```

`rm` unlinks the file; it does not overwrite the disk blocks. On an SSD, wear
levelling means even overwriting tools cannot guarantee erasure. If that matters
for your threat model, the answer is full-disk encryption, not a delete command.

---

## What voxtype does *not* do

- **It never records audio.** No setting writes a `.wav` file. The audio exists
  in memory for the length of one phrase and is then discarded. Recordings for
  fine-tuning are made separately and deliberately, with the tools in
  [finetune/](../finetune/README.md).
- **It never reaches the network.** `src/dictate.py` sets `HF_HUB_OFFLINE`,
  `TRANSFORMERS_OFFLINE`, `HF_DATASETS_OFFLINE` and `HF_HUB_DISABLE_TELEMETRY`
  at import, before any HuggingFace code loads — so the guarantee holds however
  the program is started, not only through the launcher. Both former network
  dependencies are vendored in `models/`. Verify with:
  ```bash
  sudo ss -tunp | grep -i python     # while dictating: no outbound connection
  ```
- **It sends nothing to any assistant or service.** There is no telemetry, no
  crash reporting and no update check.

---

## The process table — fixed, with one exception

Typing works by running an external program. If the text is passed to that
program as a **command-line argument**, the kernel exposes it at
`/proc/<pid>/cmdline`, which is world-readable on a default Linux system —
verified by reading a `root` process's arguments from an unprivileged account.
Any local user running `ps aux` in a loop would see each phrase as it is typed.
Check your own system with `mount | grep '^proc'` — no `hidepid` option means
process arguments are readable by everyone.

| Backend | Used when | Exposed in the process table? |
|---|---|---|
| `xdotool` | X11 first; Wayland last | **No** — text is sent on standard input |
| `wtype` | Wayland first | **No** — text is sent on standard input |
| `ydotool` | Wayland second (the one that works on GNOME); X11 last | **No** — text is sent on standard input (`--file -`) |

Until 2026-12-16 `ydotool` received the text as an argument, because its stdin
support could not be verified on a machine without it. It now reads standard
input like the others — see
[ADR 0005](adr/0005-wayland-typing-order-and-ydotool-stdin.md).

`ydotool` itself talks to its daemon `ydotoold` through a socket. Keep that
socket private (mode `0600`, in `$XDG_RUNTIME_DIR`), as in
[launcher.md](launcher.md#typing-on-gnome-wayland-ydotool): anyone who can write
to it can type into your session.

Check which backend is actually in use:

```bash
grep TYPE ~/.local/share/voxtype/session*.log | tail -1
```

---

## What is still exposed, whatever you set

Stated plainly, because a privacy document that only lists its own successes is
not useful:

- **Terminal scrollback.** Unless `VOXTYPE_QUIET=1`, your phrases sit in the
  terminal's buffer, and in whatever that terminal writes — some emulators log
  sessions to disk.
- **The text is typed into another application.** That application then owns it:
  its autosave, its undo history, its own cloud sync. voxtype's guarantees end
  at the keystroke.
- **Window titles.** With `VOXTYPE_TYPING_DIAG=1` or `debug`, the focused
  window's title is written to the session log. Titles routinely contain
  document names and URLs. Leave the diagnostic off in normal use.
- **Swap.** Audio and text live in ordinary memory, which the kernel may write
  to swap under pressure. Encrypted swap, or none, is the only answer.
- **Anything watching the machine** — process accounting, an endpoint agent, a
  keylogger — sees what any program sees. voxtype cannot defend against that.

---

## Verifying it yourself

```bash
# 1. What has voxtype written, and when?
ls -lh ~/.local/share/voxtype/

# 2. Does anything land outside that directory? Run a session, then:
find ~ /tmp /path/to/voxtype -newermt '-10 minutes' -type f \
     -not -path '*/.git/*' 2>/dev/null | grep -v '^/proc'

# 3. Is the process really offline? While dictating:
sudo ss -tunp | grep -i python

# 4. Is the text visible in the process table? While dictating, in a second
#    terminal — this should print nothing:
while :; do ps -eo args | grep -i '[x]dotool type'; done
```

Check 4 is the direct test of the fix in
[adr/0002](adr/0002-typing-via-stdin.md): before it, the loop printed your
dictated sentences; after it, `xdotool` appears with `--file -` and no text.
