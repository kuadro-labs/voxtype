#!/bin/bash
# voxtype installer — sets up everything needed to dictate, step by step.
#
#   ./install.sh                 interactive: asks before each choice and before sudo
#   ./install.sh --yes           accept the suggested answer to every question
#
# Options (all optional):
#   --gpu nvidia|amd|cpu         which GPU to use (default: detected; asks if both)
#   --model NAME                 model to download (default: small.en; see README)
#   --language CODE              spoken language, e.g. en, it, de, or auto (default: en)
#   --venv DIR                   where to create the Python environment (default: .venv)
#   --no-command                 do not create the `voxtype` command in ~/.local/bin
#   --no-system                  never run sudo; only report missing system packages
#
# It never uses sudo without asking, writes only inside this folder plus (if you
# agree) ~/.local/bin/voxtype, ~/.config/systemd/user and one udev rule.
# Safe to run again: finished steps are detected and skipped.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$REPO_ROOT"

# --- pinned versions (tested together) -------------------------------------
TORCH_VERSION="2.5.1"
CT2_VERSION="4.7.1"   # must match requirements.txt
AMD_SUPPORTED_GFX="gfx1030 gfx1100 gfx1101 gfx1102 gfx1150 gfx1151 gfx1200 gfx1201"

# --- options ----------------------------------------------------------------
ASSUME_YES=0; GPU=""; MODEL="small.en"; LANGUAGE="en"; VENV="$REPO_ROOT/.venv"
MAKE_COMMAND=1; ALLOW_SUDO=1
while [[ $# -gt 0 ]]; do
    case "$1" in
        --yes|-y) ASSUME_YES=1 ;;
        --gpu) GPU="${2:-}"; shift ;;
        --model) MODEL="${2:-}"; shift ;;
        --language) LANGUAGE="${2:-}"; shift ;;
        --venv) VENV="$(realpath -m "${2:-}")"; shift ;;
        --no-command) MAKE_COMMAND=0 ;;
        --no-system) ALLOW_SUDO=0 ;;
        -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $1 (see ./install.sh --help)" >&2; exit 2 ;;
    esac
    shift
done

# --- output helpers ---------------------------------------------------------
if [[ -t 1 ]]; then B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; N=$'\e[0m'; else B=""; G=""; Y=""; R=""; N=""; fi
STEP=0
step() { STEP=$((STEP+1)); echo; echo "${B}[$STEP] $*${N}"; }
ok()   { echo "  ${G}✓${N} $*"; }
info() { echo "    $*"; }
warn() { echo "  ${Y}!${N} $*"; }
die()  { echo; echo "  ${R}✗ $*${N}" >&2; echo "  Nothing else was changed. Fix the problem above and run ./install.sh again." >&2; exit 1; }

# ask "question" default(y|n) -> returns 0 for yes
ask() {
    local q="$1" def="${2:-y}" ans
    if [[ $ASSUME_YES -eq 1 || ! -t 0 ]]; then [[ $def == y ]]; return; fi
    read -r -p "  $q [$( [[ $def == y ]] && echo Y/n || echo y/N )] " ans || true
    ans="${ans:-$def}"; [[ ${ans,,} == y* ]]
}
# choose "question" default option... -> echoes the chosen option
choose() {
    local q="$1" def="$2" ans; shift 2
    if [[ $ASSUME_YES -eq 1 || ! -t 0 ]]; then echo "$def"; return; fi
    read -r -p "  $q ($*) [$def] " ans || true
    echo "${ans:-$def}"
}
run_sudo() {
    [[ $ALLOW_SUDO -eq 1 ]] || return 1
    echo "    → sudo $*"
    sudo "$@"
}

echo "${B}voxtype installer${N} — real-time dictation for Linux"
echo "Installing into: $REPO_ROOT"

# ============================================================================
step "Checking the system"
[[ "$(uname -s)" == "Linux" ]] || die "voxtype runs on Linux only."
[[ $EUID -ne 0 ]] || die "Run this as your normal user, not with sudo. It asks for sudo itself when needed."
HAVE_APT=0; command -v apt-get >/dev/null && HAVE_APT=1
if [[ -r /etc/os-release ]]; then . /etc/os-release; ok "${PRETTY_NAME:-Linux}"; fi
[[ $HAVE_APT -eq 1 ]] || warn "Not a Debian/Ubuntu system: system packages will be listed, not installed."
SESSION="${XDG_SESSION_TYPE:-unknown}"; DESKTOP="${XDG_CURRENT_DESKTOP:-unknown}"
ok "Desktop session: $SESSION ($DESKTOP)"

# ============================================================================
step "Detecting the graphics card (GPU)"
HAS_NVIDIA=0; HAS_AMD=0; AMD_GFX=""
if command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
    HAS_NVIDIA=1; ok "NVIDIA: $(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)"
fi
if grep -qs 0x1002 /sys/class/drm/card*/device/vendor; then
    if command -v rocminfo >/dev/null; then
        AMD_GFX="$(rocminfo 2>/dev/null | grep -oE 'gfx[0-9a-f]+' | grep -v gfx000 | head -1 || true)"
        HAS_AMD=1; ok "AMD with ROCm: ${AMD_GFX:-unknown chip}"
    else
        warn "AMD GPU found, but ROCm is not installed (no rocminfo)."
        info "To use it, install ROCm first: https://rocm.docs.amd.com (Linux install guide), then run this again."
    fi
fi
if [[ -z "$GPU" ]]; then
    if [[ $HAS_NVIDIA -eq 1 && $HAS_AMD -eq 1 ]]; then
        info "Both are usable. voxtype is light; many people keep it on the GPU that drives"
        info "the screens and leave the other one free for heavy work."
        GPU="$(choose "Which GPU should voxtype use?" nvidia nvidia amd)"
    elif [[ $HAS_NVIDIA -eq 1 ]]; then GPU=nvidia
    elif [[ $HAS_AMD -eq 1 ]]; then GPU=amd
    else
        warn "No usable GPU found. voxtype can run on the CPU, but dictation will be slow."
        ask "Continue with CPU only?" n || die "No GPU. See README.md, Requirements."
        GPU=cpu
    fi
fi
case "$GPU" in
    nvidia) [[ $HAS_NVIDIA -eq 1 ]] || die "--gpu nvidia, but no working NVIDIA driver (nvidia-smi) was found." ;;
    amd)    [[ $HAS_AMD -eq 1 ]] || die "--gpu amd, but ROCm / an AMD GPU was not found."
            if [[ -n "$AMD_GFX" && " $AMD_SUPPORTED_GFX " != *" $AMD_GFX "* ]]; then
                warn "$AMD_GFX is not in the list the ready-made AMD build supports ($AMD_SUPPORTED_GFX)."
                ask "Try anyway?" n || die "Unsupported AMD chip for the ready-made build."
            fi ;;
    cpu)    ;;
    *) die "--gpu must be nvidia, amd or cpu." ;;
esac
ok "voxtype will use: $GPU"

# ============================================================================
step "Checking system packages"
need=()
command -v gcc >/dev/null || need+=(build-essential)
[[ -e /usr/include/portaudio.h ]] || need+=(portaudio19-dev)
command -v curl >/dev/null || need+=(curl)
command -v unzip >/dev/null || [[ $GPU != amd ]] || need+=(unzip)
TYPER=""
if [[ $SESSION == x11 ]]; then TYPER=xdotool
elif [[ $SESSION == wayland && ${DESKTOP^^} == *GNOME* ]]; then TYPER=ydotool
elif [[ $SESSION == wayland ]]; then TYPER=wtype
else TYPER=xdotool; fi
command -v "$TYPER" >/dev/null || need+=("$TYPER")
if [[ ${#need[@]} -eq 0 ]]; then
    ok "All present (compiler, PortAudio, $TYPER)"
else
    info "Missing: ${need[*]}"
    if [[ $HAVE_APT -eq 1 ]] && ask "Install them now with: sudo apt install ${need[*]} ?" y \
       && run_sudo apt-get install -y "${need[@]}"; then
        ok "Installed: ${need[*]}"
    else
        die "Please install these packages, then run ./install.sh again: ${need[*]}"
    fi
fi

# ============================================================================
step "Finding a compatible Python (3.11 or 3.12)"
PYTHON=""
for cand in python3.12 python3.11 python3; do
    p="$(command -v "$cand" || true)"; [[ -n "$p" ]] || continue
    v="$("$p" -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")' 2>/dev/null || true)"
    if [[ $v == 3.11 || $v == 3.12 ]]; then PYTHON="$p"; break; fi
done
UV="$(command -v uv || true)"; [[ -n "$UV" || ! -x "$HOME/.local/bin/uv" ]] || UV="$HOME/.local/bin/uv"
if [[ -z "$PYTHON" && -n "$UV" ]]; then PYTHON="$("$UV" python find 3.12 2>/dev/null || true)"; fi
if [[ -z "$PYTHON" ]]; then
    info "Your system Python is $(python3 -V 2>&1 | cut -d' ' -f2); voxtype's GPU libraries need 3.11 or 3.12."
    info "uv (by Astral) can add Python 3.12 inside your home folder without touching the system one."
    if [[ -z "$UV" ]]; then
        ask "Install uv into ~/.local/bin (downloads from astral.sh)?" y || die "Python 3.11/3.12 is required."
        curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh >/dev/null \
            || die "Could not install uv."
        UV="$HOME/.local/bin/uv"
    fi
    "$UV" python install 3.12 >/dev/null || die "uv could not install Python 3.12."
    PYTHON="$("$UV" python find 3.12)"
fi
ok "Using $PYTHON ($("$PYTHON" -V 2>&1))"

# ============================================================================
step "Creating the Python environment in ${VENV#$REPO_ROOT/}"
if [[ -x "$VENV/bin/python3" ]]; then
    ok "Already exists — updating it"
else
    "$PYTHON" -m venv "$VENV" || die "Could not create the environment."
    ok "Created"
fi
PIP=("$VENV/bin/python3" -m pip --disable-pip-version-check -q)
"${PIP[@]}" install --upgrade pip >/dev/null || die "pip upgrade failed (internet connection?)"

case "$GPU" in
    nvidia) info "Installing PyTorch with CUDA (about 2.5 GB, this takes a while)…"
            "${PIP[@]}" install "torch==$TORCH_VERSION+cu121" "torchaudio==$TORCH_VERSION+cu121" \
                --index-url https://download.pytorch.org/whl/cu121 || die "PyTorch (CUDA) install failed." ;;
    amd|cpu) info "Installing PyTorch, CPU build (about 200 MB; the GPU work is done by CTranslate2)…"
            "${PIP[@]}" install "torch==$TORCH_VERSION" "torchaudio==$TORCH_VERSION" \
                --index-url https://download.pytorch.org/whl/cpu || die "PyTorch (CPU) install failed." ;;
esac
ok "PyTorch installed"
info "Installing voxtype's libraries (compiles PyAudio)…"
"${PIP[@]}" install -r requirements.txt || die "Installing requirements.txt failed — see the error above."
ok "Libraries installed"

if [[ $GPU == amd ]]; then
    pytag="$("$VENV/bin/python3" -c 'import sys; print(f"cp{sys.version_info[0]}{sys.version_info[1]}")')"
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    info "Downloading the official AMD (ROCm) build of CTranslate2 $CT2_VERSION (about 280 MB)…"
    curl -fL --progress-bar -o "$tmp/ct2.zip" \
        "https://github.com/OpenNMT/CTranslate2/releases/download/v$CT2_VERSION/rocm-python-wheels-Linux.zip" \
        || die "Download of the CTranslate2 ROCm build failed."
    unzip -q -o "$tmp/ct2.zip" -d "$tmp" "*ctranslate2-$CT2_VERSION-$pytag-$pytag-*.whl" \
        || die "No CTranslate2 ROCm build for Python $pytag in that release."
    "${PIP[@]}" install --force-reinstall --no-deps "$tmp"/*/ctranslate2-*.whl || die "CTranslate2 ROCm install failed."
    ok "CTranslate2 for AMD installed"
fi

if [[ $GPU != cpu ]]; then
    n="$("$VENV/bin/python3" -c 'import ctranslate2; print(ctranslate2.get_cuda_device_count())' 2>/dev/null || echo 0)"
    [[ $n -gt 0 ]] || die "The GPU is not visible to CTranslate2. NVIDIA: check the driver (nvidia-smi). AMD: check ROCm (rocminfo) and that your user is in the 'render' and 'video' groups."
    ok "GPU visible to the speech engine ($n device(s))"
fi

# ============================================================================
step "Setting up typing into other windows ($TYPER)"
LAYOUT="us"
if [[ $TYPER == ydotool ]]; then
    info "GNOME on Wayland only accepts typing through ydotool (see docs/launcher.md)."
    rule=/etc/udev/rules.d/60-uinput-uaccess.rules
    if [[ ! -f $rule ]]; then
        info "ydotool needs write access to /dev/uinput. This rule grants it only to the"
        info "user sitting at this computer, and only for creating a virtual keyboard."
        if ask "Add the udev rule $rule (needs sudo)?" y; then
            echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' \
                | run_sudo tee "$rule" >/dev/null && run_sudo udevadm control --reload \
                && run_sudo udevadm trigger --sysname-match=uinput --action=change \
                || die "Could not add the udev rule."
        else
            warn "Skipped: typing will not work until /dev/uinput is writable (docs/launcher.md)."
        fi
    fi
    mkdir -p "$HOME/.config/systemd/user/ydotool.service.d" "$HOME/.config/environment.d"
    cat > "$HOME/.config/systemd/user/ydotool.service.d/override.conf" <<'EOF'
# voxtype: private socket in $XDG_RUNTIME_DIR, keyboard only.
[Service]
ExecStart=
ExecStart=/usr/bin/ydotoold --socket-path=%t/.ydotool_socket --socket-perm=0600 --mouse-off
EOF
    echo 'YDOTOOL_SOCKET=${XDG_RUNTIME_DIR}/.ydotool_socket' > "$HOME/.config/environment.d/ydotool.conf"
    systemctl --user daemon-reload && systemctl --user enable --now ydotool.service >/dev/null 2>&1 \
        && ok "ydotool service running" || warn "Could not start the ydotool service (systemctl --user status ydotool)."
    xkb="$(gsettings get org.gnome.desktop.input-sources sources 2>/dev/null | grep -oE "'xkb', '[a-z]+" | head -1 | sed "s/.*'//" || true)"
    if [[ -n "$xkb" && "$xkb" != us ]]; then
        if "$VENV/bin/python3" -c "import sys; sys.path.insert(0,'src'); from keymap import LAYOUTS; sys.exit(0 if '$xkb' in LAYOUTS else 1)"; then
            LAYOUT="$xkb"; ok "Keyboard layout '$xkb': voxtype will translate punctuation for it"
        else
            warn "Keyboard layout '$xkb' has no translation table yet: some punctuation may come out wrong (docs/adr/0006)."
        fi
    fi
else
    ok "$TYPER is installed"
fi

# ============================================================================
step "Downloading a speech model"
MODEL_DIR="models/${MODEL##*/}"
if VOXTYPE_VENV="$VENV" ./scripts/voxtype.sh init >/dev/null 2>&1 && [[ -f "$MODEL_DIR/model.bin" ]]; then
    ok "$MODEL_DIR already present"
else
    info "English only: small.en (recommended, ~460 MB). Other languages: small, medium, large-v3."
    if [[ $ASSUME_YES -eq 0 && -t 0 ]]; then
        MODEL="$(choose "Which model?" "$MODEL" small.en small medium.en medium large-v3)"; MODEL_DIR="models/${MODEL##*/}"
    fi
    VOXTYPE_VENV="$VENV" ./scripts/voxtype.sh download "$MODEL" || die "Model download failed."
fi
if [[ $LANGUAGE != en && ${MODEL_DIR} == *.en ]]; then
    warn "$MODEL is English-only, but you chose language '$LANGUAGE'. Use a multilingual model (e.g. --model small)."
fi

# ============================================================================
if [[ $MAKE_COMMAND -eq 1 ]]; then
    step "Creating the 'voxtype' command"
    mkdir -p "$HOME/.local/bin"
    cmd="$HOME/.local/bin/voxtype"
    if [[ -e $cmd ]] && ! grep -q 'created by voxtype install.sh' "$cmd"; then
        warn "$cmd already exists and was not made by this installer — left unchanged."
    else
        cat > "$cmd" <<EOF
#!/bin/bash
# voxtype command — created by voxtype install.sh; edit freely (re-running the installer overwrites it).
export VOXTYPE_VENV="\${VOXTYPE_VENV:-$VENV}"
export VOXTYPE_LANGUAGE="\${VOXTYPE_LANGUAGE:-$LANGUAGE}"
export VOXTYPE_WHISPER_VAD_FILTER="\${VOXTYPE_WHISPER_VAD_FILTER:-1}"   # suppresses invented sentences
export VOXTYPE_YDOTOOL_LAYOUT="\${VOXTYPE_YDOTOOL_LAYOUT:-$LAYOUT}"
export YDOTOOL_SOCKET="\${YDOTOOL_SOCKET:-\${XDG_RUNTIME_DIR:-/run/user/\$(id -u)}/.ydotool_socket}"
exec "$REPO_ROOT/scripts/voxtype.sh" "$REPO_ROOT/$MODEL_DIR" "\$@"
EOF
        chmod +x "$cmd"
        ok "Created $cmd"
        [[ ":$PATH:" == *":$HOME/.local/bin:"* ]] || warn "~/.local/bin is not on your PATH yet: log out and back in, or open a new terminal."
    fi
fi

# ============================================================================
step "Final check"
VOXTYPE_VENV="$VENV" ./scripts/voxtype.sh init | sed 's/^/  /'
echo
echo "${G}${B}Done.${N} Start dictating with:"
if [[ $MAKE_COMMAND -eq 1 ]]; then echo "    voxtype"; else echo "    VOXTYPE_VENV=$VENV ./scripts/voxtype.sh $MODEL_DIR"; fi
echo "Click into any text field and speak. Stop with Ctrl+C."
if [[ $MAKE_COMMAND -eq 1 ]]; then echo "First try without typing:  voxtype debug     (prints what it hears)"; fi
[[ $TYPER != ydotool ]] || echo "If nothing gets typed: log out and back in once (activates the ydotool setup)."
