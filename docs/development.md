# Development Guide

## Directory Structure

```
voxtype/
├── src/                          # Python source code
│   ├── README.md                # Read before the files (the README rule)
│   ├── __init__.py
│   ├── dictate.py               # Main application (config, RealtimeSTT, typing)
│   ├── gpu.py                   # GPU detection through CTranslate2 (NVIDIA and AMD)
│   ├── keymap.py                # Layout translation for ydotool
│   ├── postprocess.py           # Pure text post-processing (unit tested)
│   ├── silero_onnx_vad.py       # Offline Silero VAD via ONNX Runtime
│   └── stream_text.py           # Delta computation utility
├── scripts/                     # Shell scripts
│   ├── README.md
│   ├── _voxtype-common.sh       # Shared launch logic (sourced)
│   ├── voxtype.sh               # Main launcher + `init` and `download` subcommands
│   ├── voxtype-stock.sh         # Shortcut: models/small.en
│   └── voxtype-custom.sh        # Shortcut: models/ct2-small-custom (your own model)
├── tests/                       # Unit tests
│   ├── README.md
│   ├── test_keymap.py           # 10 tests for layout translation
│   ├── test_postprocess.py      # 27 tests for the text pipeline
│   └── test_stream_text.py      # 9 tests for delta computation
├── config/                      # Templates copied to ~/.config/voxtype/
│   ├── README.md
│   ├── vocabulary.example.txt
│   └── corrections.example.txt
├── models/                      # Models (contents gitignored)
│   ├── README.md
│   ├── small.en/                # Transcription model — downloaded
│   └── silero_vad.onnx          # VAD graph — committed
├── docs/
│   ├── README.md                # Which document answers which question
│   ├── accuracy.md              # Why it mishears you, and what to do
│   ├── privacy.md               # What is written down, and how to stop it
│   ├── architecture.md          # System design
│   ├── performance.md           # GPU verification and latency analysis
│   ├── launcher.md              # The `voxtype` command; ydotool on GNOME
│   ├── development.md           # This file
│   └── adr/                     # Numbered, immutable decision records
├── finetune/                    # Optional: train a model on your own voice
├── CHANGELOG.md
├── LICENSE                      # GPL-3.0
├── README.md
├── install.sh                   # Guided installer
└── requirements.txt
```

## Running Tests

```bash
cd path/to/voxtype
python -m unittest discover -s tests -v
```

The suite is pure-Python and needs no venv, GPU, model or microphone — that is
the point of keeping `postprocess.py` side-effect free. Anything touching audio
has to be verified by hand in `debug` mode.

## Development Workflow

### 1. Make changes in `src/`
All Python source lives in `src/`. Import paths use relative resolution.

### 2. Run tests
Always run the suite after changes to `postprocess.py` or `stream_text.py`:
```bash
python -m unittest discover -s tests -v
```

### 3. Test with launcher
```bash
# Debug mode — transcribes and logs, does not type
./scripts/voxtype.sh debug

# Live mode (actual typing)
./scripts/voxtype.sh
```

Debug mode also enables typing diagnostics, so applied corrections show up as
`FIX` lines. Watch a live session with:
```bash
tail -f ~/.local/share/voxtype/session-*.log
```

### 4. Commit
Use semantic commit messages:
```bash
git add -A
git commit -m "feat: add ydotool backend support"
git commit -m "fix: correct dedup edge case in stream_text"
git commit -m "docs: update architecture diagram"
```

## Adding New Features

### New Python module
1. Create file in `src/`
2. Update `tests/` with corresponding test file
3. If imported from scripts, add path resolution at top of script

### New shell script
1. Place in `scripts/`
2. Use `SCRIPT_DIR` pattern for relative paths:
   ```bash
   SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
   REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
   ```

## Model Management

Model weights are gitignored — only `silero_vad.onnx` and the Whisper
`tokenizer.json` are committed, because those two are small, standard, and their
absence is what caused the historical cache-wipe failures.

To add a model:

1. Put the CTranslate2 directory in `models/<name>/`
2. Verify it: `./scripts/voxtype.sh init`
3. Run it: `./scripts/voxtype.sh models/<name> debug`

No code change is needed — any directory path is accepted as the first argument.

## Environment Setup

`./install.sh` creates `.venv` for the GPU you choose; the manual steps are in
the root [README.md](../README.md#install). To keep one environment
per GPU, name them `.venv-nvidia` and `.venv-rocm` (`./install.sh --gpu amd
--venv .venv-rocm`) and choose at launch with `VOXTYPE_VENV`. Run the tests in
each:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Troubleshooting

### Import errors after moving files
Check that scripts use `SCRIPT_DIR` for relative imports:
```python
_SCRIPT_DIR = Path(__file__).resolve().parent
_SRC_DIR = _SCRIPT_DIR.parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))
```

### Silero VAD errors after venv rebuild
Nothing to reapply. `src/silero_onnx_vad.py` shims `torch.hub.load` at runtime
and serves the VAD from `models/silero_vad.onnx`, so a venv rebuild, a
RealtimeSTT upgrade or a wiped `~/.cache/torch` cannot break it. (This replaced
an in-place patch of the installed RealtimeSTT package, which every
`pip install` silently reverted.)

If it does fail, the file is missing or unreadable — check `models/silero_vad.onnx`,
or point `VOXTYPE_SILERO_ONNX` at a copy. Success is logged as:
```
VAD    | Silero VAD loaded locally from ONNX (offline)
```

### CUDA detection failures
```bash
# Verify CUDA availability
python -c "import torch; print(torch.cuda.is_available())"

# Override once (not recommended)
VOXTYPE_ALLOW_CPU=1 ./scripts/voxtype.sh
```
