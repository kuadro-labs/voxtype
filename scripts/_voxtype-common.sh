#!/bin/bash
# Shared logic for the voxtype launchers — sourced, not run directly.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# Python environment: $VOXTYPE_VENV if set, else the first of .venv,
# .venv-nvidia, .venv-rocm that exists. A CUDA build of PyTorch/CTranslate2 sees
# only NVIDIA GPUs and a ROCm build only AMD ones, so on a machine with both the
# choice of environment is the choice of GPU.
if [[ -n "${VOXTYPE_VENV:-}" ]]; then
    VENV="$VOXTYPE_VENV"
else
    VENV="$REPO_ROOT/.venv"
    for _candidate in .venv .venv-nvidia .venv-rocm; do
        if [[ -x "$REPO_ROOT/$_candidate/bin/python3" ]]; then VENV="$REPO_ROOT/$_candidate"; break; fi
    done
fi
DICTATE="$REPO_ROOT/src/dictate.py"
MODELS_DIR="${VOXTYPE_MODELS_DIR:-$REPO_ROOT/models}"

# A CTranslate2 model directory usable fully offline. tokenizer.json is required
# so faster-whisper never falls back to downloading it from HuggingFace
# (Tokenizer.from_pretrained). Pre-converted models include it; when converting
# yourself, pass --copy_files tokenizer.json.
# vocabulary.json and vocabulary.txt are both valid; converters emit either.
voxtype_verify_model() {
    local model_dir="$1"
    local missing=()

    if [[ ! -d "$model_dir" ]]; then
        echo "ERROR: Model directory not found: $model_dir" >&2
        echo "  voxtype ships no models. Place a CTranslate2 model dir here —" >&2
        echo "  see the Models section of README.md." >&2
        return 1
    fi

    for f in config.json model.bin tokenizer.json; do
        [[ -f "$model_dir/$f" ]] || missing+=("$f")
    done
    if [[ ! -f "$model_dir/vocabulary.json" && ! -f "$model_dir/vocabulary.txt" ]]; then
        missing+=("vocabulary.json|vocabulary.txt")
    fi

    if [[ ${#missing[@]} -gt 0 ]]; then
        echo "ERROR: Model directory is incomplete: $model_dir" >&2
        echo "  Missing: ${missing[*]}" >&2
        if [[ " ${missing[*]} " == *" tokenizer.json "* ]]; then
            echo "  → without tokenizer.json, transcription would fetch it from HuggingFace." >&2
            echo "    Download a pre-converted model, or convert with --copy_files tokenizer.json." >&2
        fi
        return 1
    fi
    return 0
}

voxtype_launch() {
    local model_dir="$1"
    shift

    voxtype_verify_model "$model_dir" || exit 1

    if [[ ! -x "$VENV/bin/python3" ]]; then
        echo "ERROR: python executable not found at $VENV/bin/python3" >&2
        echo "  Create the venv first — see the Install section of README.md." >&2
        exit 1
    fi
    local python_bin="$VENV/bin/python3"

    # Run the target interpreter directly so an activated venv in the current
    # shell cannot contaminate the dictation runtime.
    unset PYTHONHOME PYTHONPATH VIRTUAL_ENV CONDA_PREFIX

    # Force HuggingFace hub offline — zero network requests at runtime.
    # dictate.py sets these itself too; belt and braces.
    export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1

    if [[ "${VOXTYPE_ALLOW_CPU:-0}" != "1" ]]; then
        # Ask CTranslate2, which does the GPU work, not PyTorch: on AMD PyTorch
        # is the CPU-only build (see src/gpu.py, ADR 0007).
        if ! "$python_bin" -c "import ctranslate2, sys; sys.exit(0 if ctranslate2.get_cuda_device_count() > 0 else 1)" >/dev/null 2>&1; then
            echo "ERROR: no GPU is usable from $VENV (CTranslate2 sees no CUDA/ROCm device)." >&2
            echo "Tip: NVIDIA needs the driver and a CUDA build of torch; AMD needs ROCm and a" >&2
            echo "     ROCm build of torch and CTranslate2 — see the Install section of README.md." >&2
            echo "Override with VOXTYPE_ALLOW_CPU=1 if you intentionally want CPU fallback." >&2
            exit 1
        fi
    fi

    # Forward every remaining argument ("debug", a bare log-level digit, or
    # both, in any order). dictate.py sorts out which is which.
    exec "$python_bin" -u "$DICTATE" "$model_dir" "$@"
}
