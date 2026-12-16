# Architecture

## System Overview

```
┌─────────────┐     ┌──────────────┐     ┌──────────────┐
│  Microphone │────▶│ RealtimeSTT  │────▶│ faster-whisper│
└─────────────┘     │ (VAD + STT)  │     │ (CTranslate2) │
                    └──────┬───────┘     └──────┬───────┘
                           │                   │
                    ┌──────▼───────┐     ┌──────▼───────┐
                    │  on_final()  │     │  Local Model │
                    │  (dedup,     │     │  (ct2-small- │
                    │   normalize) │     │   custom)    │
                    └──────┬───────┘     └──────────────┘
                           │
                    ┌──────▼───────┐
                    │ type_text()  │
                    │ (xdotool/    │
                    │  wtype/ydot) │
                    └──────────────┘
```

## What is voxtype, and what is a library it uses

voxtype is roughly 900 lines of Python and shell. Most of the work is done by two
third-party libraries, and telling them apart makes the rest of this document
readable:

| Name | Whose code | Its job | Runs when? |
|---|---|---|---|
| **RealtimeSTT** | third-party library | Holds the microphone open, runs the voice-activity detection that decides where a phrase starts and ends, and passes each finished phrase to the speech model. Also spawns the child process the decoder runs in | **Every launch, unconditionally.** It is the engine |
| **faster-whisper** | third-party library | Converts one phrase of audio into text on the GPU, using a CTranslate2 model directory | Every launch, inside RealtimeSTT's child process |
| **voxtype** | this repository | Reads configuration, installs the offline Silero VAD shim, cleans each finished phrase, types it into the focused window, and decides what gets logged | — |

⚠️ **A setting that names RealtimeSTT does not control whether RealtimeSTT
runs.** `VOXTYPE_LOG`'s value `2` switches on a *file* holding the library's
internal debug messages; the library itself is running either way.

---

## Components

### Core (`src/`)

| File | Purpose |
|------|---------|
| `dictate.py` | Main application — configuration, RealtimeSTT integration, typing backends |
| `postprocess.py` | Pure text post-processing — dedup, corrections, casing (side-effect free, unit tested) |
| `silero_onnx_vad.py` | Offline Silero VAD via ONNX Runtime — replaces `torch.hub` |
| `stream_text.py` | Delta computation utility — cleans and extracts incremental text |

### Launcher (`scripts/`)

| File | Purpose |
|------|---------|
| `_voxtype-common.sh` | Shared launch logic — model verification, GPU preflight, venv isolation |
| `voxtype.sh` | Main entry point — `init` and `download` subcommands, arbitrary model dir |
| `voxtype-stock.sh` | Shortcut for `models/small.en` |
| `voxtype-custom.sh` | Shortcut for `models/ct2-small-custom`, your own model |

### Models (`models/`)

| File | Purpose |
|-------|---------|
| `small.en/`, `small/`, … | Transcription models (CTranslate2) — downloaded, gitignored |
| `silero_vad.onnx` | Voice activity detection (Silero v4 ONNX graph) — committed |

### User config (`~/.config/voxtype/`)

| File | Purpose |
|------|---------|
| `vocabulary.txt` | Terms passed to Whisper as `initial_prompt` to bias decoding |
| `corrections.txt` | `misheard => intended` substitutions applied before typing |

Templates live in `config/`. See [accuracy.md](accuracy.md).

## Data Flow

1. **Audio capture** — RealtimeSTT reads from the system microphone
2. **VAD segmentation** — Silero (+ WebRTC) splits audio into phrases; a phrase
   ends after `VOXTYPE_SILENCE_MS` of trailing silence
3. **Transcription** — faster-whisper (CTranslate2, GPU) decodes the phrase,
   biased by the vocabulary prompt
4. **Post-processing** — `on_final()` runs the `postprocess` pipeline: dedup →
   corrections → strip trailing period → continuation casing
5. **Typing** — `type_text()` injects text via xdotool/wtype/ydotool

Each phrase is decoded **in isolation** — Whisper carries no state between them.
That is why phrase length drives accuracy, and why the vocabulary prompt (which
*is* carried into every decode) matters so much. See [accuracy.md](accuracy.md).

## Sentence state

Whisper capitalizes every phrase, because each is decoded as a standalone
utterance. Emitting them verbatim gives "Open the file. Then Save It." —
so `on_final()` tracks whether the previous phrase closed a sentence:

- `ensure_sentence_ends_with_period=False` keeps Whisper's own terminal
  punctuation, the only available signal for a real sentence boundary
- an unterminated phrase leaves the sentence open → the next phrase is
  lowercased as a continuation
- silence longer than `VOXTYPE_SENTENCE_RESET_S` (8 s) closes it anyway, so a
  new thought after a pause keeps its capital letter

## Typing Backend Strategy

```
session type → backend order
─────────────────────────────────────
Wayland      → wtype → ydotool → xdotool (XWayland)
X11          → xdotool → wtype → ydotool
Forced       → single backend (env override)
```

`xdotool` is last on Wayland because on GNOME 50 it exits 0 while Xwayland drops
its keystrokes, which would stop the fall-through. All three backends receive
the text on standard input. See
[ADR 0005](adr/0005-wayland-typing-order-and-ydotool-stdin.md).

## Performance

The GPU path is verified and is not the latency bottleneck — transcription is
~160 ms for 5 s of audio on an RTX 3070. Perceived responsiveness is governed by
the trailing-silence wait (`VOXTYPE_SILENCE_MS`) and the per-character typing
delay (`VOXTYPE_TYPING_DELAY_MS`). See [`performance.md`](performance.md) for the
full analysis, benchmark, and tuning guidance.

## Logging

**Nothing is written unless a digit argument asks for it** — `voxtype 1`
session, `2` engine diagnostics, `3` both. With no digit the log directory
is not even created.

- Session log: `~/.local/share/voxtype/session-YYYYMMDD-HHMMSS.log`, one file
  per launch. Relocated by `VOXTYPE_LOG_DIR`
- Engine diagnostics: `diagnostics-YYYYMMDD-HHMMSS.log`, beside it. These are
  RealtimeSTT's internal debug messages; the library runs either way
- Terminal output: on by default, silenced by `VOXTYPE_QUIET=1`. It is a
  separate destination — writing no files still prints to the terminal

### Terminal output voxtype does not control

Three sources write to the terminal. `VOXTYPE_QUIET` governs only the first:

| Source | Stream | Example | Suppressed by `VOXTYPE_QUIET`? |
|---|---|---|---|
| voxtype's own `log()` | stdout | `START`, `VAD`, `READY`, `FINAL`, `TYPE`, `WARN` | **yes** |
| Linux audio libraries probing backends at startup | stderr | `ALSA lib pcm_dsnoop.c…`, `jack server is not running` — 28 lines on the reference machine | no |
| A bare `print()` in RealtimeSTT's `shutdown()` method, `audio_recorder.py:1835` | stdout | `RealtimeSTT shutting down`, in red, on Ctrl+C | no |

The second and third are outside voxtype's process control — they are written by
library code that does not route through voxtype's logging. Neither carries
transcribed text. Silencing them means redirecting the streams themselves; see
[privacy.md](privacy.md#voxtype_quiet--the-terminal-is-a-separate-destination).
- Typing diagnostics: enabled via `VOXTYPE_TYPING_DIAG=1` or debug mode

What is written, and how to erase it: [privacy.md](privacy.md).

## Environment Variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `VOXTYPE_MODELS_DIR` | `./models/` | Model directory root |
| `VOXTYPE_VOCAB_FILE` | `~/.config/voxtype/vocabulary.txt` | Vocabulary prompt file |
| `VOXTYPE_INITIAL_PROMPT` | unset | Literal prompt string; overrides the file |
| `VOXTYPE_CORRECTIONS_FILE` | `~/.config/voxtype/corrections.txt` | Correction dictionary |
| `VOXTYPE_SILENCE_MS` | `600` | Trailing silence (ms, min 50) before a phrase is finalized |
| `VOXTYPE_MIN_RECORDING_MS` | `300` | Shortest audio burst worth transcribing |
| `VOXTYPE_SENTENCE_RESET_S` | `8` | Silence after which the next phrase starts a new sentence |
| `VOXTYPE_BEAM_SIZE` | `5` | Beam search width |
| `VOXTYPE_COMPUTE_TYPE` | `default` | CTranslate2 compute type (`int8` for CPU) |
| `VOXTYPE_NORMALIZE_AUDIO` | `1` | Peak-normalize each chunk to −0.95 dBFS |
| `VOXTYPE_WHISPER_VAD_FILTER` | `0` | faster-whisper's internal VAD pass |
| `VOXTYPE_SILERO_SENSITIVITY` | `0.4` | Silero speech threshold (0–1) |
| `VOXTYPE_SILERO_DEACTIVITY` | `1` | Use Silero (not WebRTC) to detect end of speech |
| `VOXTYPE_WEBRTC_SENSITIVITY` | `2` | WebRTC VAD aggressiveness (0–3) |
| `VOXTYPE_TYPING_BACKEND` | `auto` | Force a backend (xdotool/wtype/ydotool) |
| `VOXTYPE_YDOTOOL_LAYOUT` | `us` | Desktop layout for ydotool's key translation (`us`, `it`); see ADR 0006 |
| `VOXTYPE_TYPING_DELAY_MS` | `0` | Per-character keystroke delay (ms); raise if an app drops characters |
| `VOXTYPE_TYPING_DIAG` | `0` | Log window details and applied corrections |
| `VOXTYPE_LOG` | `0` | Standing default for the log level. A bare digit argument (`voxtype 1`) overrides it |
| `VOXTYPE_LOG_DIR` | `~/.local/share/voxtype` | Where those files go |
| `VOXTYPE_QUIET` | `0` | `1` stops printing to the terminal. Independent of `VOXTYPE_LOG` |
| `VOXTYPE_ALLOW_CPU` | `0` | Allow CPU fallback (bypass CUDA check) |

`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`, `HF_DATASETS_OFFLINE` and
`HF_HUB_DISABLE_TELEMETRY` are set by `dictate.py` itself at import, before any
HuggingFace code loads. The launcher exports them too, but the guarantee does
not depend on the launcher being used.
