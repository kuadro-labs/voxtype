# voxtype

**Real-time dictation for Linux.** Speak, and your words are typed into whatever
window has the cursor: editor, browser, terminal, chat box. No copy and paste,
no extra window.

- 🔒 **Fully offline.** Your voice never leaves the computer. After setup,
  voxtype makes no network requests at all, and that is enforced in the code
  ([docs/privacy.md](docs/privacy.md)).
- 🎮 **NVIDIA or AMD graphics cards** (CUDA or ROCm).
- 🌍 **English or about 100 other languages**, depending on the model you download.
- 🖥️ **X11 and Wayland**, GNOME included.
- 🎯 **Optional fine-tuning** on your own voice ([finetune/](finetune/README.md)).

```
$ voxtype
17:53:21.138 START   | model=models/small.en  language=en  typing_backend=ydotool ...
17:53:21.169 GPU     | ctranslate2_gpus=1  allocator=cub_caching
17:53:22.309 READY   | Listening — speak now. Ctrl+C to stop.
17:53:32.260 FINAL   | Hello? Is it working or not?
17:53:32.845 TYPE    | WIN=ydotool  TEXT='Hello? Is it working or not?'
```

**Contents:** [Requirements](#requirements) · [Install](#install) · [Models and languages](#models-and-languages) ·
[Usage](#usage) · [Accuracy](#accuracy) · [Configuration](#configuration) ·
[How it works](#how-it-works) · [Troubleshooting](#troubleshooting) ·
[Uninstall](#uninstall) · [Credits](#credits) · [License](#license)

## Requirements

| | Needed |
|---|---|
| System | Linux. Debian/Ubuntu is easiest: the installer can add missing packages itself. Other distributions work, but you install the listed packages yourself. |
| Graphics card | **NVIDIA** with its proprietary driver (`nvidia-smi` works), **or AMD** Radeon RX 7000 or RX 9000 series, RX 6800/6900, or a Ryzen AI Max/300 processor's graphics, with [ROCm](https://rocm.docs.amd.com) installed (`rocminfo` works). Other AMD chips are not in the ready-made AMD build. A CPU-only mode exists, but it is too slow for comfortable dictation. |
| Graphics memory | About 1–2 GB for the `small` models, more for larger ones |
| Disk | About 3 GB (NVIDIA) or 1.5 GB (AMD), plus 0.5–3 GB per model |
| Microphone | Any microphone the system sees |
| Python | 3.11 or 3.12. If your system has another version, the installer offers to add 3.12 just for voxtype through [uv](https://docs.astral.sh/uv/), without touching the system Python. |

The installer detects the graphics card. **AMD:** it does not install ROCm
itself; if `rocminfo` is missing, follow AMD's
[ROCm install guide](https://rocm.docs.amd.com/projects/install-on-linux/en/latest/) first.

Tested on Ubuntu 26.04 (GNOME 50, Wayland) with a GeForce RTX 3070 and a Radeon RX 7900 XTX.

## Install

Two ways, same result. **Option A** is recommended: a script that checks your
system and asks before each change. **Option B** lists the same steps as plain
commands, for other distributions or to see and control every step.

### Option A — Installer (recommended)

**1. Download voxtype:**

```bash
git clone https://github.com/kuadro-labs/voxtype.git ~/voxtype
cd ~/voxtype
```

**2. Run the installer** as your normal user, without `sudo` (it asks for the
password itself where needed):

```bash
./install.sh
```

It asks before each choice; `Enter` accepts the suggested answer. Its nine steps:

1. checks your system;
2. finds your graphics card, and asks which one to use if you have both NVIDIA and AMD;
3. offers to install missing system packages;
4. finds Python 3.11/3.12, or offers to add 3.12;
5. creates the Python environment in `.venv` and installs the libraries:
   the long step, 2–10 minutes; let it finish;
6. sets up typing into other windows. On GNOME Wayland (the Ubuntu default) it
   asks to add one system rule for `ydotool` and starts its service: **answer
   yes**, or voxtype cannot type there ([docs/launcher.md](docs/launcher.md));
7. downloads a speech model (about 460 MB for the recommended `small.en`);
8. creates the `voxtype` command;
9. runs a final check.

If a step fails it prints a red ✗ with the reason and changes nothing else: fix
it and run `./install.sh` again (finished steps are skipped). Not covered in
[Troubleshooting](#troubleshooting)? [Open an issue](https://github.com/kuadro-labs/voxtype/issues)
with the red line.

**3. Log out and back in once.** It puts the `voxtype` command on your path
and, on GNOME Wayland, activates the typing setup.

**4. Test without typing:**

```bash
voxtype debug
```

After `READY`, speak: your words appear as `FINAL | …` lines. Stop with `Ctrl` + `C`.

**5. Use it:** run `voxtype`, click into any text field and speak.

Installer options: `./install.sh --help`, e.g. `./install.sh --gpu amd --model small --language it`.

### Option B — Manual install

Run the commands from the voxtype folder (`git clone https://github.com/kuadro-labs/voxtype.git ~/voxtype && cd ~/voxtype`).

**1. System packages:** a compiler, the PortAudio headers, and the typing tool
for your desktop: `ydotool` on GNOME Wayland, `wtype` on other Wayland
desktops, `xdotool` on X11.

```bash
sudo apt install build-essential portaudio19-dev ydotool     # Debian / Ubuntu
# Fedora: sudo dnf install gcc portaudio-devel ydotool
# Arch:   sudo pacman -S base-devel portaudio ydotool
```

**2. Python environment** with Python 3.11 or 3.12 (`python3 --version`; if
yours is another version, [uv](https://docs.astral.sh/uv/) can add 3.12:
`uv python install 3.12`, then use the path `uv python find 3.12` prints):

```bash
python3.12 -m venv .venv
.venv/bin/pip install --upgrade pip
```

**3. PyTorch and the libraries,** for your graphics card:

```bash
# NVIDIA
.venv/bin/pip install torch==2.5.1+cu121 torchaudio==2.5.1+cu121 --index-url https://download.pytorch.org/whl/cu121
.venv/bin/pip install -r requirements.txt
```

```bash
# AMD: the CPU build of PyTorch, then the official ROCm build of CTranslate2
.venv/bin/pip install torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.txt
mkdir -p /tmp/ct2-rocm && cd /tmp/ct2-rocm
curl -LO https://github.com/OpenNMT/CTranslate2/releases/download/v4.7.1/rocm-python-wheels-Linux.zip
unzip -o rocm-python-wheels-Linux.zip '*cp312-cp312*'      # cp311 with Python 3.11
cd - && .venv/bin/pip install --force-reinstall --no-deps /tmp/ct2-rocm/*/ctranslate2-4.7.1-cp312-*.whl
```

On AMD, PyTorch is deliberately the CPU build: the GPU work is done by
CTranslate2, and a ROCm PyTorch would load a second, conflicting copy of ROCm
([ADR 0007](docs/adr/0007-amd-rocm-support.md)). Check that the GPU is visible
(it must print 1 or more):

```bash
.venv/bin/python -c "import ctranslate2; print(ctranslate2.get_cuda_device_count())"
```

**4. Typing on GNOME Wayland only** (skip on X11 and other desktops): let your
user create the virtual keyboard, and run ydotool's service with a private socket.

```bash
echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' \
  | sudo tee /etc/udev/rules.d/60-uinput-uaccess.rules
sudo udevadm control --reload && sudo udevadm trigger --sysname-match=uinput --action=change
mkdir -p ~/.config/systemd/user/ydotool.service.d ~/.config/environment.d
printf '[Service]\nExecStart=\nExecStart=/usr/bin/ydotoold --socket-path=%%t/.ydotool_socket --socket-perm=0600 --mouse-off\n' \
  > ~/.config/systemd/user/ydotool.service.d/override.conf
echo 'YDOTOOL_SOCKET=${XDG_RUNTIME_DIR}/.ydotool_socket' > ~/.config/environment.d/ydotool.conf
systemctl --user daemon-reload && systemctl --user enable --now ydotool.service
```

Why these steps: [docs/launcher.md](docs/launcher.md).

**5. A speech model**, and a check that everything is complete:

```bash
./scripts/voxtype.sh download small.en
./scripts/voxtype.sh init
```

**6. The `voxtype` command.** Set `LAYOUT` to your keyboard layout if it is
not US (`it` is supported; see [Models and languages](#models-and-languages)):

```bash
LAYOUT=us
mkdir -p ~/.local/bin
cat > ~/.local/bin/voxtype <<EOF
#!/bin/bash
export VOXTYPE_VENV="\${VOXTYPE_VENV:-$PWD/.venv}"
export VOXTYPE_LANGUAGE="\${VOXTYPE_LANGUAGE:-en}"
export VOXTYPE_WHISPER_VAD_FILTER="\${VOXTYPE_WHISPER_VAD_FILTER:-1}"
export VOXTYPE_YDOTOOL_LAYOUT="\${VOXTYPE_YDOTOOL_LAYOUT:-$LAYOUT}"
export YDOTOOL_SOCKET="\${YDOTOOL_SOCKET:-\${XDG_RUNTIME_DIR}/.ydotool_socket}"
exec "$PWD/scripts/voxtype.sh" "$PWD/models/small.en" "\$@"
EOF
chmod +x ~/.local/bin/voxtype
```

**7.** Log out and back in once, then continue with steps 4 and 5 of Option A.

## Models and languages

voxtype uses [Whisper](https://github.com/openai/whisper) speech models in
CTranslate2 format. None is included in this repository: you download the one
you want, once, and from then on everything runs offline.

```bash
./scripts/voxtype.sh download small.en     # English only (recommended for English)
./scripts/voxtype.sh download small        # multilingual
```

| Model | Languages | Size | Notes |
|---|---|---|---|
| `base.en` | English | 150 MB | Fastest, least accurate |
| **`small.en`** | English | 460 MB | **Recommended for English.** The installer's default |
| `medium.en` | English | 1.5 GB | More accurate, slower |
| `small` | ~100 languages | 460 MB | Good start for other languages |
| `medium` | ~100 languages | 1.5 GB | Clearly better for non-English |
| `large-v3` | ~100 languages | 3 GB | Most accurate; needs about 4 GB of graphics memory |

The models are SYSTRAN's ready-made conversions of OpenAI Whisper, published on
[Hugging Face](https://huggingface.co/Systran) under the MIT license. Any other
CTranslate2 Whisper model works too: `download` also accepts a Hugging Face
repository id (`./scripts/voxtype.sh download someone/their-model`), and
`./scripts/voxtype.sh /path/to/model` runs any model folder.

**Speaking another language.** Use a multilingual model (no `.en` in its name)
and set the language with its [two-letter code](https://en.wikipedia.org/wiki/List_of_ISO_639_language_codes).
A `NAME=value` in front of a command is a setting for that one run: type the
line as shown, with no spaces around the `=`.

```bash
VOXTYPE_LANGUAGE=it voxtype                          # Italian, with the model voxtype already uses
VOXTYPE_LANGUAGE=de ./scripts/voxtype.sh models/medium   # German, with a chosen model
VOXTYPE_LANGUAGE=auto voxtype                        # detect the language of each phrase
```

To make a language permanent, change `VOXTYPE_LANGUAGE` and the model folder in
`~/.local/bin/voxtype`, or run `./install.sh --model small --language it` again.
Choosing a fixed language is more reliable than `auto` on short phrases.

**On GNOME Wayland with a non-US keyboard** set `VOXTYPE_YDOTOOL_LAYOUT` (the
installer does this for you when it recognises the layout). ydotool presses
keys by their position on a US keyboard, so without it `?` might come out as `_`.
Supported layouts: `us`, `it`. Adding one is a small table in
[src/keymap.py](src/keymap.py), and contributions are welcome
([ADR 0006](docs/adr/0006-ydotool-layout-translation.md)).

## Usage

```bash
voxtype              # dictate into the window that has the cursor
voxtype debug        # print what it hears, type nothing
voxtype 1            # also write a session log (see Privacy below)
```

Without the `voxtype` command (for example if you skipped creating it), run the
scripts from the repository folder:

```bash
./scripts/voxtype.sh                   # default model: models/small.en
./scripts/voxtype.sh models/medium     # any model folder
./scripts/voxtype-custom.sh            # your own model in models/ct2-small-custom
```

**Nothing is written to disk unless you ask for it.** A digit argument turns on
logs (`1` session, `2` engine diagnostics, `3` both), which go to
`~/.local/share/voxtype/`. What each contains and how to erase it:
[docs/privacy.md](docs/privacy.md).

Many `ALSA …` and `jack server is not running` lines at startup are normal on
desktop Linux: the audio system probes every backend it knows. The lines that
matter are `START`, `READY`, `FINAL` and `TYPE`.

## Accuracy

If voxtype mishears you, **[docs/accuracy.md](docs/accuracy.md) is the guide**.
It walks the five real causes in order of payoff.

The first is a different failure from mishearing. Whisper never reports "I heard
nothing": handed silence, a keyboard click or a breath, it invents the most
likely text for such audio, and much of its training data came from videos.
That is where `Thanks for watching!` comes from. One setting stops it, and the
`voxtype` command made by the installer already turns it on:

```bash
VOXTYPE_WHISPER_VAD_FILTER=1 ./scripts/voxtype.sh
```

Then the two config files:

```bash
mkdir -p ~/.config/voxtype
cp config/vocabulary.example.txt  ~/.config/voxtype/vocabulary.txt
cp config/corrections.example.txt ~/.config/voxtype/corrections.txt
```

- **`vocabulary.txt`**: terms fed to Whisper as a hint, biasing it toward your
  jargon, product names and spellings. No retraining involved.
- **`corrections.txt`**: fixed `misheard => intended` substitutions for the
  words it gets wrong every single time.

⚠️ Keep `VOXTYPE_WHISPER_VAD_FILTER=1` when you use `vocabulary.txt`. A
vocabulary hint gives the model more to build on when there is no speech, so on
its own it makes invented sentences considerably more frequent
([measurements](docs/accuracy.md#0-invented-sentences--hallucination)).

One more setting worth knowing: `VOXTYPE_SILENCE_MS` (default `600`) sets how
much silence ends a phrase. Set it too low and your speech is sliced into
three-word fragments, which is exactly when Whisper guesses wrong: it decodes
each phrase with no memory of the one before.

Still not good enough for your voice, accent or vocabulary? You can
**fine-tune** a model on recordings of yourself: see [finetune/](finetune/README.md).

## Configuration

All settings are environment variables: put them before the command
(`VOXTYPE_LANGUAGE=it voxtype`), or make them permanent in `~/.local/bin/voxtype`.
The full recognition table is in [docs/accuracy.md](docs/accuracy.md); the
latency analysis is in [docs/performance.md](docs/performance.md).

| Variable | Default | Purpose |
|---|---|---|
| `VOXTYPE_LANGUAGE` | `en` | Spoken language: a code such as `it`, `de`, `fr`, or `auto`. Needs a multilingual model for anything but `en`. |
| `VOXTYPE_VENV` | first of `.venv`, `.venv-nvidia`, `.venv-rocm` | Which Python environment to run, and with it which GPU. Lets you keep one environment per card. |
| `VOXTYPE_SILENCE_MS` | `600` | Trailing silence before a phrase is finished. The main accuracy/latency trade-off. |
| `VOXTYPE_WHISPER_VAD_FILTER` | `0` (`1` in the installer's command) | Extra voice check inside Whisper. `1` suppresses invented sentences. |
| `VOXTYPE_TYPING_BACKEND` | `auto` | Force `xdotool`, `wtype` or `ydotool`. |
| `VOXTYPE_YDOTOOL_LAYOUT` | `us` | Your keyboard layout, for `ydotool` only. `us`, `it`. |
| `VOXTYPE_TYPING_DELAY_MS` | `0` | Delay between typed characters. Raise to `5`–`10` only if an app drops characters. |
| `VOXTYPE_MODELS_DIR` | `./models` | Where model folders live. |
| `VOXTYPE_VOCAB_FILE` | `~/.config/voxtype/vocabulary.txt` | Vocabulary hint file. |
| `VOXTYPE_CORRECTIONS_FILE` | `~/.config/voxtype/corrections.txt` | Corrections file. |
| `VOXTYPE_TYPING_DIAG` | `0` | Log focused-window details and applied corrections. |
| `VOXTYPE_LOG` | `0` | Default log level; the digit argument overrides it. See [docs/privacy.md](docs/privacy.md). |
| `VOXTYPE_LOG_DIR` | `~/.local/share/voxtype` | Where log files go. |
| `VOXTYPE_QUIET` | `0` | `1` stops printing to the terminal. |
| `VOXTYPE_COMPUTE_TYPE` | model default | CTranslate2 precision, e.g. `float16`, `int8`. |
| `VOXTYPE_ALLOW_CPU` | `0` | Start even without a usable GPU (slow). |
| `CT2_CUDA_ALLOCATOR` | `cub_caching` | CTranslate2 GPU memory allocator. Leave it alone unless you know why ([ADR 0007](docs/adr/0007-amd-rocm-support.md)). |

## How it works

```mermaid
flowchart LR
    subgraph setup["One-time setup (needs internet)"]
        direction TB
        I["install.sh"] --> D["download a model<br/>from Hugging Face"]
        FT["finetune/ (optional)<br/>record your voice,<br/>train, convert"] -.-> M
        D --> M[("models/")]
    end
    subgraph run["Dictation (fully offline)"]
        direction LR
        MIC(["🎤 microphone"]) --> VAD["voice detection<br/>Silero + WebRTC"]
        VAD -->|"one phrase"| W["Whisper on the GPU<br/>faster-whisper / CTranslate2<br/>NVIDIA CUDA or AMD ROCm"]
        W --> P["clean-up<br/>corrections, casing"]
        P --> T["type it<br/>xdotool / wtype / ydotool"]
        T --> WIN(["window with the cursor"])
    end
    M --> W
```

Voice detection decides where a phrase starts and ends. The phrase is
transcribed on the graphics card, cleaned up, and typed at the cursor. The typing
tool is chosen from the desktop session (X11: `xdotool → wtype → ydotool`;
Wayland: `wtype → ydotool → xdotool`) and the next one is tried if a tool fails.
See [docs/architecture.md](docs/architecture.md) for detail, and
[docs/adr/](docs/adr/README.md) for why things are the way they are.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `READY` appears, but nothing is typed (GNOME Wayland) | Log out and back in once after installing. Check `systemctl --user status ydotool` says `active`. Details: [docs/launcher.md](docs/launcher.md). |
| Wrong punctuation, e.g. `?` becomes `_` | Set your keyboard layout: `VOXTYPE_YDOTOOL_LAYOUT=it` (see [Models and languages](#models-and-languages)). |
| `ERROR: no GPU is usable` | NVIDIA: `nvidia-smi` must work. AMD: `rocminfo` must list your card, and your user must be in the `render` and `video` groups (`sudo usermod -aG render,video $USER`, then log out and in). |
| `illegal memory access` on AMD | Make sure `CT2_CUDA_ALLOCATOR` is not set to something else; the default `cub_caching` avoids it. |
| `Model directory is incomplete` | Download the model again: `./scripts/voxtype.sh download small.en`. |
| It types sentences you never said | Use `VOXTYPE_WHISPER_VAD_FILTER=1` (see [Accuracy](#accuracy)). |
| The microphone isn't picked up | Choose the right input in your system's sound settings; voxtype uses the default input. |
| `voxtype: command not found` | Log out and back in, or run `~/.local/bin/voxtype`. |

Still stuck? Open an [issue](https://github.com/kuadro-labs/voxtype/issues).
Include the output of `voxtype debug` and your Linux version and graphics card,
**but remove anything private first**: logs can contain what you said.

## Uninstall

Everything lives in the `voxtype` folder, except for these few files:

```bash
rm -rf ~/voxtype                               # the program, its Python environment and models
rm -f ~/.local/bin/voxtype                     # the command
# only if the installer set up ydotool (GNOME Wayland):
systemctl --user disable --now ydotool
rm -rf ~/.config/systemd/user/ydotool.service.d ~/.config/environment.d/ydotool.conf
sudo rm /etc/udev/rules.d/60-uinput-uaccess.rules
# your settings and logs, if any:
rm -rf ~/.config/voxtype ~/.local/share/voxtype
```

## Development

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Layout, workflow and troubleshooting: [docs/development.md](docs/development.md).
Contributions are welcome: open an issue first for larger changes.

## Credits

voxtype is original work, not a fork. It is built on:

- [OpenAI Whisper](https://github.com/openai/whisper): the speech recognition models (MIT)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and [CTranslate2](https://github.com/OpenNMT/CTranslate2): fast inference on NVIDIA and AMD (MIT); SYSTRAN's [model conversions](https://huggingface.co/Systran) (MIT)
- [RealtimeSTT](https://github.com/KoljaB/RealtimeSTT): microphone streaming and voice detection orchestration (MIT)
- [Silero VAD](https://github.com/snakers4/silero-vad): voice activity detection; the v4 ONNX model is included in `models/` (MIT)
- [PyTorch](https://pytorch.org) (BSD-3-Clause), [ONNX Runtime](https://onnxruntime.ai) (MIT), [PyAudio](https://people.csail.mit.edu/hubert/pyaudio/) and [PortAudio](https://www.portaudio.com) (MIT)
- [Hugging Face Hub](https://github.com/huggingface/huggingface_hub): model downloads; [Transformers](https://github.com/huggingface/transformers) and [Datasets](https://github.com/huggingface/datasets) for fine-tuning (Apache-2.0)
- Typing tools, used as separate programs: [xdotool](https://github.com/jordansissel/xdotool) (BSD-3-Clause), [wtype](https://github.com/atx/wtype) (MIT), [ydotool](https://github.com/ReimuNotMoe/ydotool) (AGPL-3.0)
- [uv](https://github.com/astral-sh/uv): optional Python provider (MIT / Apache-2.0)

## License

Copyright © 2026 kuadro-labs.

voxtype is free software under the **GNU General Public License v3.0**: you may
use, study, share and change it; if you distribute a changed version, it must
stay under the same license. See [LICENSE](LICENSE).

The speech models you download are not part of voxtype and keep their own
licenses (the Whisper models listed above are MIT).
