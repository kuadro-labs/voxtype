#!/bin/bash
# Real-time dictation via RealtimeSTT + faster-whisper.
#
# Usage: ./scripts/voxtype.sh [init|download NAME|model_dir] [debug]
#
#   init      : verify the models on disk, then exit. Run once on a fresh install.
#   download NAME : fetch a ready-made model from Hugging Face into models/NAME
#               (small.en, small, medium, large-v3, ...). The only network step.
#   model_dir : path to a CTranslate2 model dir
#               default: $VOXTYPE_MODELS_DIR/small.en (or ./models/)
#   debug     : transcribe and print, but do not type
#   1|2|3     : which log files to write — 1 session, 2 RealtimeSTT, 3 both.
#               Omit it and nothing is written. See docs/privacy.md.
#
# Examples:
#   ./scripts/voxtype.sh download small.en             # English model (~460 MB)
#   ./scripts/voxtype.sh download small                # multilingual model
#   ./scripts/voxtype.sh init                          # verify models, then exit
#   ./scripts/voxtype.sh                               # live dictation
#   ./scripts/voxtype.sh debug                         # print-only
#   ./scripts/voxtype.sh 1                             # also write the session log
#   ./scripts/voxtype.sh 3 debug                       # print-only, both logs
#   ./scripts/voxtype.sh /path/to/ct2-medium-en        # a different model
#   VOXTYPE_SILENCE_MS=800 ./scripts/voxtype.sh        # fewer, longer phrases
#   VOXTYPE_LANGUAGE=it ./scripts/voxtype.sh models/small  # dictate in Italian
#   VOXTYPE_ALLOW_CPU=1 ./scripts/voxtype.sh           # bypass the GPU preflight
#
# Setup and configuration: see README.md.
# Shortcuts: voxtype-stock.sh (models/small.en), voxtype-custom.sh (your own model).

source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/_voxtype-common.sh"

DEFAULT_MODEL="$MODELS_DIR/small.en"

if [[ "${1:-}" == "download" ]]; then
    # Ready-made CTranslate2 conversions of OpenAI Whisper, published by SYSTRAN
    # (the faster-whisper authors), MIT-licensed. They contain every file
    # voxtype needs, tokenizer.json included. This is the only command that uses
    # the network; dictation itself never does.
    name="${2:-}"
    if [[ -z "$name" ]]; then
        echo "Usage: ./scripts/voxtype.sh download NAME" >&2
        echo "  English only (faster, more accurate for English): tiny.en base.en small.en medium.en" >&2
        echo "  Multilingual (set VOXTYPE_LANGUAGE, e.g. it):      tiny base small medium large-v3" >&2
        echo "  Any other Hugging Face repo id also works, e.g. someone/my-ct2-model" >&2
        exit 1
    fi
    if [[ "$name" == */* ]]; then repo="$name"; dest="$MODELS_DIR/${name##*/}"
    else repo="Systran/faster-whisper-$name"; dest="$MODELS_DIR/$name"; fi
    hf_bin="$VENV/bin/hf"
    if [[ ! -x "$hf_bin" ]]; then
        echo "ERROR: $hf_bin not found — install the Python environment first (README.md, Install)." >&2
        exit 1
    fi
    echo "Downloading $repo -> $dest"
    HF_HUB_OFFLINE=0 "$hf_bin" download "$repo" --local-dir "$dest" \
        --exclude ".gitattributes" --exclude "README.md" || exit 1
    rm -rf "$dest/.cache"
    if voxtype_verify_model "$dest"; then
        echo "✓ $name is ready. Start with: ./scripts/voxtype.sh $dest"
    else
        exit 1
    fi
    exit 0
fi

if [[ "${1:-}" == "init" ]]; then
    echo "=== voxtype: model verification ==="
    mkdir -p "$MODELS_DIR"

    found=0
    for dir in "$MODELS_DIR"/*/; do
        [[ -d "$dir" ]] || continue
        name="$(basename "$dir")"
        if voxtype_verify_model "$dir" 2>/dev/null; then
            echo "  ✓ $name — complete"
            found=$((found + 1))
        else
            echo "  ✗ $name — incomplete, skipping"
        fi
    done

    if [[ -f "$MODELS_DIR/silero_vad.onnx" ]]; then
        echo "  ✓ silero_vad.onnx — voice activity detection"
    else
        echo "  ✗ silero_vad.onnx missing — VAD cannot start" >&2
        echo "    It ships with the repo at models/silero_vad.onnx." >&2
        exit 1
    fi

    if [[ $found -eq 0 ]]; then
        echo ""
        echo "No usable model found in $MODELS_DIR." >&2
        echo "voxtype ships no speech model — see the Models section of README.md." >&2
        exit 1
    fi

    echo ""
    echo "=== $found model(s) ready. Run './scripts/voxtype.sh' to start. ==="
    exit 0
fi

# The first argument is the model directory unless it is "debug" or a bare
# log-level digit — both of those are passed straight through to dictate.py.
if [[ -z "${1:-}" || "${1}" == "debug" || "${1}" =~ ^[0-9]+$ ]]; then
    MODEL="$DEFAULT_MODEL"
else
    MODEL="$1"
    shift
fi

voxtype_launch "$MODEL" "$@"
