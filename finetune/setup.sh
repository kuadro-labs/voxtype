#!/bin/bash
# Set up the fine-tuning environment, finetune/.venv — once, after voxtype's ./install.sh.
#
#   ./finetune/setup.sh                 detects the GPU (asks if there are both)
#   ./finetune/setup.sh --gpu nvidia    or --gpu amd
#
# Separate from voxtype's own environment on purpose: training needs PyTorch on
# the GPU (several GB), which dictation does not, and on AMD the two must not
# share a process (docs/adr/0007-amd-rocm-support.md).
set -euo pipefail

FT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$FT_DIR/.." && pwd)"
VENV="$FT_DIR/.venv"
TORCH_NVIDIA=(torch==2.5.1+cu121 torchaudio==2.5.1+cu121 --index-url https://download.pytorch.org/whl/cu121)
TORCH_AMD=(torch==2.9.1+rocm6.4 torchaudio==2.9.1+rocm6.4 --index-url https://download.pytorch.org/whl/rocm6.4)

GPU=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --gpu) GPU="${2:-}"; shift ;;
        -h|--help) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
    shift
done

die() { echo "✗ $*" >&2; exit 1; }
[[ $EUID -ne 0 ]] || die "Run this as your normal user, not with sudo."

# The same Python voxtype's installer chose (3.11 or 3.12).
BASE_VENV="${VOXTYPE_VENV:-$REPO_ROOT/.venv}"
[[ -x "$BASE_VENV/bin/python3" ]] || die "voxtype is not installed yet: run ./install.sh first (README.md)."
PYTHON="$("$BASE_VENV/bin/python3" -c 'import sys; print(sys._base_executable)')"

if [[ -z "$GPU" ]]; then
    has_nv=0; has_amd=0
    command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1 && has_nv=1
    command -v rocminfo >/dev/null && rocminfo 2>/dev/null | grep -q 'gfx[1-9]' && has_amd=1
    if [[ $has_nv -eq 1 && $has_amd -eq 1 ]]; then
        echo "Both an NVIDIA and an AMD GPU are usable. Training a 'small' model needs about"
        echo "8 GB of graphics memory; the card with more memory is the better choice."
        read -r -p "Which GPU should training use? (nvidia amd) [amd] " GPU || true
        GPU="${GPU:-amd}"
    elif [[ $has_nv -eq 1 ]]; then GPU=nvidia
    elif [[ $has_amd -eq 1 ]]; then GPU=amd
    else die "No usable GPU found (nvidia-smi / rocminfo). Training on the CPU would take many hours."
    fi
fi

echo "Creating $VENV for $GPU with $("$PYTHON" -V)…"
[[ -x "$VENV/bin/python3" ]] || "$PYTHON" -m venv "$VENV"
PIP=("$VENV/bin/python3" -m pip --disable-pip-version-check -q)
"${PIP[@]}" install --upgrade pip
echo "Installing PyTorch for $GPU (2–4 GB, this takes a while)…"
case "$GPU" in
    nvidia) "${PIP[@]}" install "${TORCH_NVIDIA[@]}" ;;
    amd)    "${PIP[@]}" install "${TORCH_AMD[@]}" ;;
    *) die "--gpu must be nvidia or amd" ;;
esac
echo "Installing the training libraries…"
"${PIP[@]}" install -r "$FT_DIR/requirements.txt"

"$VENV/bin/python3" - <<'EOF' || die "PyTorch does not see the GPU from finetune/.venv."
import torch, sys
ok = torch.cuda.is_available()
print("GPU:", torch.cuda.get_device_name(0) if ok else "none")
sys.exit(0 if ok else 1)
EOF
echo
echo "✓ Ready. Next: record your voice —"
echo "    finetune/.venv/bin/python finetune/record.py"
