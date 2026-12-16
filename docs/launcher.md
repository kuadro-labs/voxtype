# The `voxtype` command, and typing on GNOME Wayland

`./install.sh` creates a `voxtype` command in `~/.local/bin`, so voxtype starts
from any directory and any terminal. This page explains that command, how to
change its settings, and how to make it by hand if you skipped the installer.

## The command the installer makes

`~/.local/bin/voxtype` is a short script, yours to edit (re-running the
installer overwrites it). It looks like this, with your own paths and choices:

```bash
#!/bin/bash
# voxtype command — created by voxtype install.sh; edit freely (re-running the installer overwrites it).
export VOXTYPE_VENV="${VOXTYPE_VENV:-/path/to/voxtype/.venv}"
export VOXTYPE_LANGUAGE="${VOXTYPE_LANGUAGE:-en}"
export VOXTYPE_WHISPER_VAD_FILTER="${VOXTYPE_WHISPER_VAD_FILTER:-1}"   # suppresses invented sentences
export VOXTYPE_YDOTOOL_LAYOUT="${VOXTYPE_YDOTOOL_LAYOUT:-us}"
export YDOTOOL_SOCKET="${YDOTOOL_SOCKET:-${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/.ydotool_socket}"
exec "/path/to/voxtype/scripts/voxtype.sh" "/path/to/voxtype/models/small.en" "$@"
```

To make it by hand: save the block above as `~/.local/bin/voxtype`, replace
`/path/to/voxtype` with your checkout (`pwd` in the repository prints it), and
run `chmod +x ~/.local/bin/voxtype`. On most distributions `~/.local/bin` is on
the `PATH` after the next login; if `voxtype` is still not found, add
`export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc`.

`"$@"` forwards any argument, so `voxtype debug`, `voxtype 1` and
`voxtype 3 debug` all work — see [privacy.md](privacy.md) for what the digits
select. To use another model, change the folder on the `exec` line.

**The wrapper is the right place for a permanent setting.** `_voxtype-common.sh`
unsets only `PYTHONHOME`, `PYTHONPATH`, `VIRTUAL_ENV` and `CONDA_PREFIX` before
calling the interpreter, so every other exported variable reaches `dictate.py`.
Confirm any setting took effect by reading the `START` line — it echoes every
value in use:

```bash
grep -h START ~/.local/share/voxtype/session*.log | tail -1
```

(That file only exists if you launched with a digit — otherwise read the `START`
line on the terminal.)

`VOXTYPE_WHISPER_VAD_FILTER=1` appears there as `whisper_vad=1`, and the log
level as `log=`. Add further `export` lines the same way — `VOXTYPE_SILENCE_MS`,
`VOXTYPE_VOCAB_FILE` and the rest are listed in
[accuracy.md](accuracy.md#4-decoder-and-vad-knobs).

⚠️ **Write a wrapper default as `${VAR:-value}`, not as a plain assignment.**
`export VOXTYPE_LOG=1` makes the wrapper overwrite whatever you type, so
`voxtype 3` would silently still be `1`. `export VOXTYPE_LOG="${VOXTYPE_LOG:-1}"`
means *"use what was given; only if nothing was given, use 1"*. The same applies
to `VOXTYPE_WHISPER_VAD_FILTER` if you ever want to switch it off for a
comparison run.

Two models side by side? Copy the file to a second name (for example
`voxtype-it`) and change the model folder and `VOXTYPE_LANGUAGE` in the copy.

## Typing on GNOME Wayland: ydotool

On GNOME under Wayland, `wtype` cannot type (no virtual-keyboard protocol) and,
from GNOME 50 / Ubuntu 26.04, `xdotool` logs success while its keystrokes are
dropped. `ydotool` types through the kernel's `/dev/uinput` and works. Why: see
[ADR 0005](adr/0005-wayland-typing-order-and-ydotool-stdin.md).

**`./install.sh` does all of the following for you** on GNOME Wayland. The steps
are here so you can check them, or do them by hand. Tested on Ubuntu 26.04 with
ydotool 1.0.4:

**1. Install it, and let the logged-in user write to `/dev/uinput`.** The
`uaccess` tag grants access only to the user at the local seat, and only to the
virtual-input device — unlike adding yourself to the `input` group, which would
also let every program you run *read* all keyboards.

```bash
sudo apt install ydotool
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' \
  | sudo tee /etc/udev/rules.d/60-uinput-uaccess.rules
sudo udevadm control --reload && sudo udevadm trigger --sysname-match=uinput --action=change
getfacl -p /dev/uinput | grep "user:$USER"      # expect user:<you>:rw-
```

**2. Run the daemon as your user, with a private socket and keyboard only.**
The package ships a user unit; this override moves the socket out of `/tmp`:

```bash
mkdir -p ~/.config/systemd/user/ydotool.service.d ~/.config/environment.d
cat > ~/.config/systemd/user/ydotool.service.d/override.conf << 'EOF'
[Service]
ExecStart=
ExecStart=/usr/bin/ydotoold --socket-path=%t/.ydotool_socket --socket-perm=0600 --mouse-off
EOF
echo 'YDOTOOL_SOCKET=${XDG_RUNTIME_DIR}/.ydotool_socket' > ~/.config/environment.d/ydotool.conf
systemctl --user daemon-reload && systemctl --user enable --now ydotool.service
```

**3. Point voxtype at it** in `~/.local/bin/voxtype`. The installer's command
already sets the socket and layout; forcing the backend as well skips one failed
`wtype` call at the first phrase:

```bash
export VOXTYPE_TYPING_BACKEND="${VOXTYPE_TYPING_BACKEND:-ydotool}"
export YDOTOOL_SOCKET="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/.ydotool_socket"
export VOXTYPE_YDOTOOL_LAYOUT="${VOXTYPE_YDOTOOL_LAYOUT:-it}"   # your desktop layout, e.g. it; us if omitted
```

Then **log out and back in once**, so the session picks up `YDOTOOL_SOCKET` and
the device permission. **Restart voxtype after changing the command** — a running instance keeps the
settings it started with. The `TYPE` line must now say `WIN=ydotool`.

Check without typing anything (Caps Lock on, then off; the LED value should
read `1` then `0`):

```bash
ydotool key 58:1 58:0; cat /sys/class/leds/*capslock*/brightness
ydotool key 58:1 58:0; cat /sys/class/leds/*capslock*/brightness
```

**Keyboard layout:** `ydotool` types US key positions, so on another layout
punctuation comes out wrong (Italian: `?` → `_`, `'` → `à`). Set
`VOXTYPE_YDOTOOL_LAYOUT` to your layout and voxtype translates first — `it` is
supported, including è é à ò ù ì. Characters that need AltGr (Italian:
`@ # [ ] { } ~ \` €`) are skipped with a `WARN`. See
[ADR 0006](adr/0006-ydotool-layout-translation.md).

## Optional: a global hotkey instead of a terminal command

If you'd rather not open a terminal at all, bind the same command
(`/home/<you>/.local/bin/voxtype`, written out in full: shortcuts do not expand `~`) to a keyboard shortcut in
your desktop environment's settings (e.g. GNOME Settings → Keyboard →
Custom Shortcuts, or KDE System Settings → Shortcuts → Custom Shortcuts). Run
it in a terminal that stays open, or via a terminal emulator's `-e` flag, since
voxtype runs in the foreground and logs to stdout as well as
the session log. What it records and how to switch it off:
[privacy.md](privacy.md).
