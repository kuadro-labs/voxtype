# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-16

### Added
- **`finetune/`** — optional tools to fine-tune Whisper on your own voice, with a
  beginner guide: `setup.sh` (separate environment, NVIDIA or AMD), `record.py`,
  `train.py` (any base model and language, steps chosen from the dataset size,
  held-out recordings listed), `convert.py` (to a complete offline voxtype model
  folder), `compare.py` (word error rate on the held-out recordings) and a
  150-sentence English list. Recordings and checkpoints are git-ignored
- **AMD graphics cards (ROCm)** — tested on a Radeon RX 7900 XTX. Uses the
  official ROCm build of CTranslate2 with CPU-only PyTorch; GPU detection now
  asks CTranslate2 (`src/gpu.py`). See ADR 0007
- **`install.sh`** — guided installer for NVIDIA, AMD or CPU: detects the GPU,
  offers missing system packages, provides Python 3.12 through uv when needed,
  sets up ydotool and the keyboard layout on GNOME Wayland, downloads a model and
  creates the `voxtype` command. Asks before each choice and before sudo;
  `--yes` for unattended runs; safe to re-run
- **`./scripts/voxtype.sh download NAME`** — fetch a ready-made model (SYSTRAN
  conversions on Hugging Face, or any repo id) into `models/`. The only network step
- **`VOXTYPE_LANGUAGE`** — dictate in any Whisper language (`it`, `de`, …) or
  `auto`. Default `en`. Warns when an English-only `.en` model is paired with
  another language
- **`VOXTYPE_VENV`** — choose the Python environment, and with it the GPU
- A step-by-step install guide for beginners, a Mermaid diagram, troubleshooting
  and uninstall sections in `README.md`
- **`VOXTYPE_YDOTOOL_LAYOUT`** — `ydotool` types US key positions, so on a
  non-US layout punctuation came out wrong (Italian: `?` → `_`, `'` → `à`) and
  accented letters could not be typed. With `it`, voxtype translates each
  character to the key that produces it on the Italian layout (`src/keymap.py`,
  round-trip tested). AltGr-only characters are skipped with a `WARN`. Default
  `us` = unchanged. See ADR 0006
- **`docs/privacy.md`** — every destination transcribed text reaches, how to
  switch each off, and how to erase what exists
- **`docs/adr/`** — numbered, immutable decision records. `0001` the logging
  model (superseded), `0002` typing via standard input, `0003` the VAD-filter
  recommendation, `0004` logging off by default
- **A Terms block in `docs/README.md` and `docs/architecture.md`** defining
  RealtimeSTT and faster-whisper as libraries voxtype uses, stating that the
  engine runs at every setting, and listing the terminal output voxtype does not
  control (the ALSA/JACK probe lines and the library's own shutdown message)
- **A bare digit argument selects logging** — `voxtype 1` session log,
  `voxtype 2` engine diagnostics, `voxtype 3` both. It may appear anywhere
  in the arguments and combines with `debug` in either order. An out-of-range
  digit is refused with a usage message and a non-zero exit status
- **`VOXTYPE_LOG`** — the same numbering as a standing default for scripts and
  wrappers. A digit on the command line overrides it
- **`VOXTYPE_LOG_DIR`** — where log files go (default `~/.local/share/voxtype`)
- **`VOXTYPE_QUIET`** — stop printing to the terminal. Independent of
  the log level: the terminal is a separate destination, so writing no files
  still shows the program working
- **Hallucination guidance** — `docs/accuracy.md` gains step 0, covering invented
  sentences ("Thanks for watching!", "click click click") as a failure mode
  distinct from misrecognition. Measured on this machine: `vad_filter` is the
  only one of faster-whisper's hallucination guards that RealtimeSTT exposes, it
  suppresses every tested case, and it costs 0.36 pp of word error rate with no
  additional dropped phrases across 179 recordings. A vocabulary prompt
  sharply *increases* hallucination unless the filter is on
- `docs/README.md` and a `README.md` in `src/`, `scripts/`, `tests/`, `config/`
  and `models/` — folder dispatchers, per the shared project template
- **Vocabulary prompt** — `~/.config/voxtype/vocabulary.txt` is passed to Whisper
  as `initial_prompt`, biasing the decoder toward your own jargon, names and
  spellings without retraining. Override with `VOXTYPE_INITIAL_PROMPT`; template
  in `config/vocabulary.example.txt`
- **Correction dictionary** — `~/.config/voxtype/corrections.txt` applies
  deterministic `misheard => intended` substitutions to every phrase before it
  is typed. Case-insensitive, word-boundary anchored, capitalization-preserving,
  multi-word phrases supported. Malformed lines are logged and skipped, never
  fatal. Template in `config/corrections.example.txt`
- `docs/accuracy.md` — the real causes of misrecognition, in order of payoff
- `src/postprocess.py` — text pipeline extracted from `dictate.py` as pure,
  side-effect-free functions, with 27 unit tests (`tests/test_postprocess.py`)
- New tunables: `VOXTYPE_MIN_RECORDING_MS`, `VOXTYPE_BEAM_SIZE`,
  `VOXTYPE_COMPUTE_TYPE`, `VOXTYPE_NORMALIZE_AUDIO`, `VOXTYPE_WHISPER_VAD_FILTER`,
  `VOXTYPE_SILERO_SENSITIVITY`, `VOXTYPE_SILERO_DEACTIVITY`,
  `VOXTYPE_WEBRTC_SENSITIVITY`, `VOXTYPE_SENTENCE_RESET_S`
- `LICENSE` (MIT) and a user-facing `README.md`

### Changed
- **License: GPL-3.0** (was MIT)
- **Default model is the stock `models/small.en`**; `voxtype-custom.sh` runs
  your own model in `models/ct2-small-custom`
- **`CT2_CUDA_ALLOCATOR` defaults to `cub_caching`** on every GPU — the default
  allocator crashed on ROCm with "illegal memory access" (ADR 0007)
- The launcher picks `.venv`, `.venv-nvidia` or `.venv-rocm`, whichever exists
- Python 3.11 or 3.12 is required (was documented as 3.10+, which never worked
  with the pinned numpy and onnxruntime)
- The Whisper tokenizer is no longer committed: downloaded models include it
- **On Wayland, `ydotool` is now tried before `xdotool`** (`wtype → ydotool →
  xdotool`). On GNOME 50 / Ubuntu 26.04, Xwayland runs with
  `-enable-ei-portal` and drops `xdotool`'s keystrokes while `xdotool` exits 0,
  so `auto` stopped there and never reached the one backend that types. X11
  order is unchanged. See ADR 0005
- **`docs/launcher.md` documents `ydotool` setup for GNOME Wayland** — package,
  a `uaccess` udev rule for `/dev/uinput`, a user service with a private socket,
  and the wrapper settings
- **Logging is now off by default.** voxtype writes no files, and does not
  create its log directory, unless a digit argument asks it to. Dictated text is
  the most sensitive thing this program handles, so recording it is opt-in.
  **This is a behaviour change:** a session log no longer appears on its own.
  See `docs/adr/0004-logging-off-by-default.md`
- **`VOXTYPE_STT_LOG_FILE` is removed**, replaced by `voxtype 2`. Breaking
  change to a documented variable
- **The diagnostics log is named `diagnostics-*.log`**, not `realtimestt-*.log`.
  The old name was the name of the library that writes it, so one token meant
  both a library that always runs and a file written only on request
- **A bare digit is now a reserved argument.** `voxtype.sh` no longer reads one
  as a model directory; pass a digits-only directory name with a separator
  (`./1`). The launcher scripts forward `"$@"` rather than only `$1`
- **The session log is now one file per launch** — `session-YYYYMMDD-HHMMSS.log`
  — so a single session can be deleted on its own. The existing accumulating
  `session.log` is left untouched; tooling globs `session*.log` and reads both
- **`debug` no longer forces any log file on.** It still means "transcribe and
  print, but do not type", and still enables typing diagnostics
- **Default `VOXTYPE_SILENCE_MS` raised 300 → 600 ms.** This is the single
  biggest accuracy lever and it costs 300 ms of end-of-phrase latency. Whisper
  decodes each phrase in isolation with no memory of the previous one, so a
  short silence window slices speech into fragments that carry no context —
  which is exactly when it guesses wrong. Measured on a 474-phrase session at
  300 ms: 35% of chunks were three words or fewer. 600 ms is also RealtimeSTT's
  own default. Revert with `VOXTYPE_SILENCE_MS=300`
- Audio is now peak-normalized to −0.95 dBFS before transcription
  (`normalize_audio=True`) — a low-gain mic is a common, invisible cause of
  misrecognition
- End-of-speech detection now uses Silero rather than the WebRTC energy
  heuristic (`silero_deactivity_detection=True`), which was clipping quiet
  trailing consonants
- faster-whisper's internal VAD pass is now **off** by default
  (`faster_whisper_vad_filter=False`). Running it on top of the VAD that already
  segmented the chunk trimmed quiet edges and could discard a short phrase
  entirely — a spoken phrase would silently never appear
- `BatchedInferencePipeline` disabled (`batch_size=0`). It exists to parallelize
  long files; dictation feeds one short utterance at a time, where it buys
  nothing and adds a second chunking layer
- `min_length_of_recording` raised 0.2 → 0.3 s — below that a burst is more
  likely a lip smack than a word, and Whisper hallucinates text for it
- Continuation casing is no longer permanent. It now keys off Whisper's own
  terminal punctuation (`ensure_sentence_ends_with_period=False`) plus an idle
  timeout, so a new sentence keeps its capital letter instead of everything
  after the first phrase of a session being lowercased forever
- `strip_trailing_period` no longer removes `?` and `!`
- `scripts/voxtype.sh` now sources `_voxtype-common.sh` instead of duplicating
  the launch logic; `init` verifies every model directory found, accepts
  `vocabulary.txt` as well as `vocabulary.json`, and checks the VAD graph

### Removed
- Dead realtime-preview code (`on_realtime_update`, `_realtime_buf`) — it had
  been unreachable since `enable_realtime_transcription=False`, but the `LIVE`
  log tag it implied was still documented as an active feature
- `docs/implementation.md` — a stale work log describing a blocked state that
  was resolved several releases ago

### Fixed
- **Fresh installs could not decode audio**: `av` 19 breaks faster-whisper
  1.1.1. Pinned `av==17.0.1`
- **`wtype` failed on every compositor since 0.2.0.** The default typing delay
  became `0` in that release, and `wtype -d 0` exits with *"Invalid sleep time"*
  before connecting. `-d` is now passed only for a positive delay
- **`ydotool` no longer exposes dictated text in the process table.** It now
  reads the text from standard input (`--file -`), like `xdotool` and `wtype`,
  closing the gap left open by ADR 0002. Reading from standard input also turns
  off `ydotool`'s escape processing, so a dictated backslash is typed literally
- **Transcribed text is no longer exposed in the process table.** `xdotool` was
  passed each phrase as a command-line argument, and `/proc/<pid>/cmdline` is
  world-readable on a default Linux mount — verified on the reference machine.
  It now receives the text on standard input via `--file -`, as `wtype` already
  did. `ydotool` is unchanged and still exposed: it is not installed on the
  reference machine, so the change could not be verified there. See
  `docs/adr/0002-typing-via-stdin.md`
- **RealtimeSTT's log no longer appears in the working directory.** The library
  hardcodes a relative `realtimesst.log`; voxtype now always passes
  `no_log_file=True` and attaches its own handler writing to `VOXTYPE_LOG_DIR`
- The log directory is no longer created at import. With logging off — the
  default — nothing is created at all
- `docs/performance.md` listed `VOXTYPE_SILENCE_MS` as defaulting to `300` and
  advised lowering it. The default has been `600` since the fragmentation
  measurement in `docs/accuracy.md`; the table, the surrounding prose and the
  examples now match the code

## [0.2.0] - 2026-07-13

### Added
- `VOXTYPE_TYPING_DELAY_MS` env var — per-character keystroke delay for the
  typing backends (default `0`)
- `VOXTYPE_SILENCE_MS` env var — trailing silence before a phrase is finalized
  (default `300`, min `50`)
- `docs/performance.md` — GPU verification and latency analysis, with the tuning
  knobs and a reproducible benchmark
- `START` log line now reports `typing_delay` and `silence` values

### Changed
- Default typing delay reduced from 20 ms/char to `0` — removes the
  letter-by-letter crawl that was the most visible source of perceived lag
- Default post-speech silence window reduced from 400 ms to 300 ms — snappier
  finalization at the end of each phrase
- Project restructured: `dictate.py` and `stream_text.py` moved to `src/`, shell
  scripts to `scripts/`
- Added `docs/architecture.md` and `docs/development.md`
- Updated all import paths for new directory structure

### Verified
- NVIDIA RTX 3070 GPU path confirmed in use: `ct2-small-custom` (float16)
  transcribes 5 s of audio in ~160 ms (~30× real-time) on GPU; `compute_type`
  is already optimal and the GPU is not the latency bottleneck

## [0.1.0] - 2024-06-25

### Added
- Real-time dictation via RealtimeSTT + faster-whisper
- Local model support — zero HuggingFace/GitHub calls at startup
- Custom CTranslate2 model (`ct2-small-custom`) for transcription
- Local realtime preview model (`tiny.en` from Systran/faster-whisper-tiny.en)
- Multi-backend typing (xdotool, wtype, ydotool) with automatic fallback
- Sentence deduplication and normalization
- Debug mode (`./scripts/voxtype.sh debug`) for testing without xdotool
- 9 passing unit tests for `stream_text` delta computation

### Fixed
- Silero VAD offline loading — patched to use local torch cache
- HF_HUB_OFFLINE handling — all models now served from local cache
- CUDA preflight check in launcher script

### Known Issues
- The Silero VAD patch lived inside the installed RealtimeSTT package and had
  to be reapplied after every reinstall. Resolved in 0.2.0 by the project-local
  ONNX model (`src/silero_onnx_vad.py`)
