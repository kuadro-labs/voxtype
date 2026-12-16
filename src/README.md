# src/ — voxtype

> Read the root [README.md](../README.md) first.

The Python runtime. `scripts/voxtype.sh` runs `dictate.py` with the
Python of the chosen environment (`VOXTYPE_VENV`, or `.venv`); nothing here is
installed as a package.

| File | Role | Side effects |
|---|---|---|
| [dictate.py](dictate.py) | Entry point. Reads every `VOXTYPE_*` variable, builds the `AudioToTextRecorder`, and owns `on_final()` (the per-phrase callback) and `type_text()` (keystroke injection) | Yes — audio, GPU, subprocesses, logging |
| [postprocess.py](postprocess.py) | The text pipeline: dedup → corrections → punctuation → continuation casing | **None.** Pure functions only |
| [silero_onnx_vad.py](silero_onnx_vad.py) | Installs a `torch.hub.load` shim so RealtimeSTT loads Silero VAD from `models/silero_vad.onnx` instead of downloading it | Patches `torch.hub` at import |
| [stream_text.py](stream_text.py) | Delta computation — extracts the incremental part of a growing string | None |

## Rules for this folder

- **`postprocess.py` stays pure** — no file access, no logging, no module-level
  state. That is what lets `tests/` run with no venv, GPU, model or microphone.
  Anything needing I/O belongs in `dictate.py`.
- **Configuration is read once, at module scope in `dictate.py`**, through the
  `_env_int` / `_env_float` / `_env_bool` helpers, which clamp out-of-range
  values back to the default rather than failing. Add new settings the same way,
  and echo them on the `START` log line.
- **The offline flags are set at the top of `dictate.py`, before any import** of
  HuggingFace code. Nothing may be imported above them.
- **A monkey-patch here does not reach the decoder.** RealtimeSTT spawns the
  faster-whisper worker as a separate process. The `torch.hub` shim works only
  because Silero VAD loads in this process. See [docs/accuracy.md](../docs/accuracy.md).

## File placement

- New pure text transformation → `postprocess.py`, with tests in
  `tests/test_postprocess.py`.
- New runtime behaviour (audio, GPU, typing, logging) → `dictate.py`.
- A new module needs the `sys.path` prelude documented in
  [docs/development.md](../docs/development.md).
