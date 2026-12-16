# scripts/ — voxtype

> Read the root [README.md](../README.md) first.

Bash launchers. They exist to guarantee three things before Python starts: the
model directory is complete, a GPU is usable (NVIDIA or AMD), and the runtime
interpreter is the chosen environment's `bin/python3` regardless of the calling
shell. The environment is `$VOXTYPE_VENV`, or else the first existing of `.venv`,
`.venv-nvidia`, `.venv-rocm`.

| File | Role |
|---|---|
| [_voxtype-common.sh](_voxtype-common.sh) | Sourced by the others. Model verification, GPU preflight, venv isolation. Not executable on its own — the leading underscore marks it internal |
| [voxtype.sh](voxtype.sh) | Main entry point. Accepts any model directory as the first argument, plus the `init`, `download NAME` and `debug` subcommands and a bare log-level digit. Default model: `models/small.en` |
| [voxtype-stock.sh](voxtype-stock.sh) | Shortcut for `models/small.en` |
| [voxtype-custom.sh](voxtype-custom.sh) | Shortcut for `models/ct2-small-custom` — a place for your own model, e.g. a fine-tune made with [finetune/](../finetune/README.md) |

## Rules for this folder

- **Resolve paths from the script, never from the working directory:**
  ```bash
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
  ```
- **Venv isolation is deliberate.** `_voxtype-common.sh` unsets `VIRTUAL_ENV`,
  `PYTHONPATH` and `PYTHONHOME` and calls the interpreter by absolute path, so
  an activated venv in the user's shell cannot contaminate the runtime. Do not
  "simplify" this by activating the venv instead.
- **The offline environment variables exported here are a convenience, not the
  guarantee.** `src/dictate.py` sets them itself at import. Removing them from
  the launcher must not change behaviour.

## Arguments

All four scripts forward `"$@"` to `dictate.py`, which sorts out which argument
is which. Order does not matter.

| Argument | Meaning |
|---|---|
| *(none)* | Live dictation, **writing no log files** |
| `1` / `2` / `3` | Write logs — session / RealtimeSTT / both. See [docs/privacy.md](../docs/privacy.md) |
| `debug` | Transcribe and print, but do not type |
| a path | The model directory (`voxtype.sh` only) |

A bare digit is reserved, so `voxtype.sh` no longer reads one as a model
directory. Pass a digits-only directory name with a separator: `./1`.

To run `voxtype` from any directory, see [docs/launcher.md](../docs/launcher.md).
