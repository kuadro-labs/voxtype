#!/usr/bin/env python3
"""
Real-time speech-to-text dictation using RealtimeSTT + faster-whisper.
Types transcribed text at the active X11 cursor position via xdotool.

All models are stored locally in ./models/ — no network calls, no HuggingFace.

Usage:
    python3 dictate.py [model_dir] [debug]

    model_dir : path to CTranslate2 model dir
               default: $VOXTYPE_MODELS_DIR/small.en (or ./models/)
    debug     : if "debug", print only — do not call xdotool

Environment:
    NVIDIA: torch/torchaudio from the CUDA 12.1 index, then requirements.txt.
    AMD:    CPU-only torch/torchaudio, requirements.txt, then the ROCm build of
            CTranslate2 from its GitHub release. See README.md, Install.
    The GPU work is done by CTranslate2 in both cases; see gpu.py.

Config: ~/.config/voxtype/{vocabulary,corrections}.txt  (see docs/accuracy.md)
Log:    ~/.local/share/voxtype/session.log
"""

import os

# ---------------------------------------------------------------------------
# Privacy guard — enforce fully-offline operation *in-process*.
# ---------------------------------------------------------------------------
# The runtime must never reach the network. Previously this was guaranteed only
# by the shell launcher (voxtype.sh) exporting these vars; running dictate.py
# any other way let huggingface_hub/faster-whisper phone home to the HF CDN
# (observed: outbound TLS to *.cloudfront.net). Setting them here makes the
# offline guarantee intrinsic to the program, independent of how it is started.
# (Model downloads happen only via `voxtype.sh init`, a separate code path.)
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_DATASETS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

# CTranslate2's GPU memory allocator. Its default on ROCm (hipMallocAsync)
# crashed every run on an RX 7900 XTX with "illegal memory access"; cub_caching
# passed 30/30 and is equally fine on CUDA (measured 2026-12-16, ADR 0007).
# Must be set before ctranslate2 is imported; the transcription worker process
# inherits it. A value you export yourself wins.
os.environ.setdefault("CT2_CUDA_ALLOCATOR", "cub_caching")

import sys
import subprocess
import shutil
import time
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent))
from postprocess import (  # noqa: E402  (path must be set up first)
    apply_corrections,
    dedup_final,
    ends_sentence,
    load_corrections,
    load_vocabulary_prompt,
    normalize_continuation_case,
    strip_trailing_period,
)
from keymap import LAYOUTS as _YDOTOOL_LAYOUTS, remap_for_ydotool  # noqa: E402
from gpu import ctranslate2_gpu_count, realtimestt_sees_gpu  # noqa: E402

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
# dictate.py is in src/, models are at project root (one level up)
_PROJECT_MODELS = Path(__file__).resolve().parent.parent / "models"
_MODELS_DIR = Path(os.environ.get("VOXTYPE_MODELS_DIR", str(_PROJECT_MODELS)))
DEFAULT_MODEL = str(_MODELS_DIR / "small.en")

# User config lives outside the repo so it survives a reinstall and never gets
# committed by accident — the vocabulary file in particular is personal.
CONFIG_DIR = Path(
    os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
) / "voxtype"
VOCAB_FILE = Path(os.environ.get("VOXTYPE_VOCAB_FILE", str(CONFIG_DIR / "vocabulary.txt")))
CORRECTIONS_FILE = Path(
    os.environ.get("VOXTYPE_CORRECTIONS_FILE", str(CONFIG_DIR / "corrections.txt"))
)

# ---------------------------------------------------------------------------
# Args
# ---------------------------------------------------------------------------
args = sys.argv[1:]
debug = "debug" in args

# A bare digit anywhere in the arguments selects which logs to write:
#   (absent) / 0 = none    1 = session    2 = RealtimeSTT    3 = both
# Everything left over is the model directory.
_log_arg = next((a for a in args if a.isdigit()), None)
_positional = [a for a in args if a != "debug" and not a.isdigit()]
model_dir = _positional[0] if _positional else DEFAULT_MODEL
typing_diag_enabled = debug or os.environ.get("VOXTYPE_TYPING_DIAG", "0") == "1"
_typing_backend_raw = os.environ.get("VOXTYPE_TYPING_BACKEND", "auto").strip().lower() or "auto"
_typing_backend_allowed = {"auto", "xdotool", "wtype", "ydotool"}
typing_backend_mode = _typing_backend_raw if _typing_backend_raw in _typing_backend_allowed else "auto"
typing_backend_invalid = _typing_backend_raw not in _typing_backend_allowed
# ydotool presses US key positions; this names the *active* desktop layout so
# keymap.py can translate characters to the keys that produce them there.
# "us" (default) = no translation. See docs/adr/0006-ydotool-layout-translation.md.
_ydotool_layout_raw = os.environ.get("VOXTYPE_YDOTOOL_LAYOUT", "us").strip().lower() or "us"
ydotool_layout_invalid = _ydotool_layout_raw != "us" and _ydotool_layout_raw not in _YDOTOOL_LAYOUTS
ydotool_layout = "us" if ydotool_layout_invalid else _ydotool_layout_raw


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    """Read a non-negative int env var, falling back to `default` if unset/invalid."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
    except ValueError:
        return default
    return val if val >= minimum else default


def _env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    """Read a float env var clamped to [minimum, maximum]."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError:
        return default
    return val if minimum <= val <= maximum else default


def _env_bool(name: str, default: bool) -> bool:
    """Read a 0/1 (or true/false) env var."""
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


# ---------------------------------------------------------------------------
# Logging destinations and switches
# ---------------------------------------------------------------------------
# Log destination. Defaults to the user's own data directory, which on this
# platform sits inside a home directory only its owner can read. Do NOT default
# this into the repository: the checkout is group- and world-readable, and
# .gitignore has no *.log rule, so a log there would be staged by `git add -A`.
# See docs/adr/0001-logging-model.md.
LOG_DIR = Path(
    os.environ.get("VOXTYPE_LOG_DIR", "").strip()
    or str(Path.home() / ".local" / "share" / "voxtype")
)

# Which log files to write, as independent bits so either can be enabled alone:
#   0 = none (default)   1 = session log   2 = engine diagnostics   3 = both
#
# Writing nothing is the default: dictated text is the most sensitive thing this
# program handles, so recording it is opt-in. The directory is created lazily at
# the first write, so the default leaves no trace on disk at all.
# See docs/adr/0004-logging-off-by-default.md.
_LOG_SESSION = 1
_LOG_DIAGNOSTICS = 2
_LOG_MAX = _LOG_SESSION | _LOG_DIAGNOSTICS

# A command-line digit wins over the environment variable, so a one-off
# `voxtype 3` still works when a wrapper exports a different default.
if _log_arg is not None:
    if not _log_arg.isdigit() or int(_log_arg) > _LOG_MAX:
        sys.exit(
            f"voxtype: invalid log level {_log_arg!r}. Use one of:\n"
            f"  (nothing)  write no log files  [default]\n"
            f"  1          session log — what you dictated\n"
            f"  2          engine diagnostics — no dictated text\n"
            f"  3          both"
        )
    log_mode = int(_log_arg)
else:
    log_mode = _env_int("VOXTYPE_LOG", 0)
    if log_mode > _LOG_MAX:
        log_mode = 0
session_log_enabled = bool(log_mode & _LOG_SESSION)
diagnostics_log_enabled = bool(log_mode & _LOG_DIAGNOSTICS)

# One file per launch, so a single session can be deleted on its own.
_RUN_STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")
LOG_FILE = LOG_DIR / f"session-{_RUN_STAMP}.log"
DIAGNOSTICS_FILE = LOG_DIR / f"diagnostics-{_RUN_STAMP}.log"

# Printing to the terminal is a separate destination from file logging: turning
# the files off still shows the program working. VOXTYPE_QUIET=1 silences it.
quiet = _env_bool("VOXTYPE_QUIET", False)

# --- Typing ----------------------------------------------------------------
# Per-character keystroke delay (ms) for the typing backends. The backends
# historically hardcoded 20ms, which makes a sentence crawl out letter-by-letter
# (~0.5s for a short phrase) and is the most *visible* source of perceived lag.
# 0 is the fast path; raise it (e.g. 5-10) only if an app drops characters.
typing_delay_ms = _env_int("VOXTYPE_TYPING_DELAY_MS", 0)

# --- Segmentation ----------------------------------------------------------
# Trailing silence (ms) required after speech before a phrase is finalized and
# typed. This is the single most important *accuracy* knob, and it trades
# directly against end-of-phrase latency.
#
# Whisper decodes each finalized chunk in isolation, with no memory of the last
# one. A short window slices continuous speech into 1-3 word fragments, and a
# 1-3 word fragment gives the model almost no acoustic or linguistic context to
# disambiguate with — which is exactly when it guesses wrong ("dashboard" ->
# "dashport"). A session log of 474 phrases at the old 300ms default had 35% of
# chunks at three words or fewer. 600ms (also RealtimeSTT's own default) keeps
# natural phrases intact; lower it toward 300 if you value snappiness over
# accuracy, raise toward 800 if it still cuts you off mid-thought.
post_speech_silence_ms = _env_int("VOXTYPE_SILENCE_MS", 600, minimum=50)
post_speech_silence_sec = post_speech_silence_ms / 1000.0

# Shortest audio burst that is worth transcribing. Below this it is far more
# likely to be a lip smack or a door than a word, and Whisper will happily
# hallucinate text for it.
min_recording_ms = _env_int("VOXTYPE_MIN_RECORDING_MS", 300, minimum=50)

# Silence longer than this means the next chunk starts a fresh sentence, so it
# keeps its capital letter instead of being lowercased as a continuation.
sentence_reset_sec = _env_float("VOXTYPE_SENTENCE_RESET_S", 8.0, 0.5, 120.0)

# --- Voice activity detection ----------------------------------------------
silero_sensitivity = _env_float("VOXTYPE_SILERO_SENSITIVITY", 0.4, 0.0, 1.0)
webrtc_sensitivity = _env_int("VOXTYPE_WEBRTC_SENSITIVITY", 2)
if webrtc_sensitivity > 3:
    webrtc_sensitivity = 2
# Use Silero (a neural VAD) rather than WebRTC (an energy/GMM heuristic) to
# decide that speech has *stopped*. WebRTC clips trailing consonants and quiet
# sentence endings, which is where truncated final words come from.
silero_deactivity_detection = _env_bool("VOXTYPE_SILERO_DEACTIVITY", True)

# --- Decoding --------------------------------------------------------------
beam_size = _env_int("VOXTYPE_BEAM_SIZE", 5, minimum=1)

# Peak-normalize each chunk to -0.95 dBFS before transcription. Whisper is
# trained on well-levelled audio and degrades on quiet input; a low-gain mic is
# a common and invisible cause of "it mishears me".
normalize_audio = _env_bool("VOXTYPE_NORMALIZE_AUDIO", True)

# faster-whisper's *own* internal Silero pass, on top of the VAD that already
# segmented the chunk. Double-VAD trims quiet leading/trailing speech and, on a
# short chunk, can discard the audio entirely — the phrase is then silently
# dropped. Off by default; turn it on if background noise leaks through.
whisper_vad_filter = _env_bool("VOXTYPE_WHISPER_VAD_FILTER", False)

# "default" runs the stored float16 weights on CUDA in float16 — already optimal
# on the reference GPU (see docs/performance.md). "int8" is for CPU fallback.
compute_type = os.environ.get("VOXTYPE_COMPUTE_TYPE", "").strip() or "default"

# Spoken language, as a Whisper language code ("en", "it", "de", ...), or
# "auto" to let Whisper detect it per phrase. A fixed language is faster and
# more accurate than detection on short phrases. English-only models (names
# ending in ".en") can only transcribe English.
_language_raw = os.environ.get("VOXTYPE_LANGUAGE", "en").strip().lower() or "en"
language = "" if _language_raw == "auto" else _language_raw
language_invalid = not (_language_raw == "auto" or (_language_raw.isalpha() and 2 <= len(_language_raw) <= 3))
if language_invalid:
    language = "en"

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def log(tag: str, msg: str) -> None:
    """Emit one line to the terminal and, when enabled, to the session log.

    The two destinations are independent: VOXTYPE_QUIET silences the terminal,
    VOXTYPE_LOG decides the file. A logging failure must never stop dictation,
    so a write error is reported once on the terminal and then ignored.
    """
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    line = f"{ts} {tag:<8}| {msg}"
    if not quiet:
        print(line, flush=True)
    if not session_log_enabled:
        return
    global _log_write_failed
    if _log_write_failed:
        return
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a") as f:
            f.write(line + "\n")
    except OSError as exc:
        _log_write_failed = True
        if not quiet:
            print(f"{ts} WARN    | session log disabled, cannot write "
                  f"{LOG_FILE}: {exc}", flush=True)


# Set once when the log file proves unwritable, so the warning is printed once
# rather than on every phrase.
_log_write_failed = False

# ---------------------------------------------------------------------------
# Typing
# ---------------------------------------------------------------------------
def _cmd_exists(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def _run_cmd(args: list[str], *, input_bytes: bytes | None = None) -> tuple[int, str, str]:
    proc = subprocess.run(
        args,
        input=input_bytes,
        capture_output=True,
        text=False,
    )
    out = proc.stdout.decode("utf-8", errors="replace").strip()
    err = proc.stderr.decode("utf-8", errors="replace").strip()
    return proc.returncode, out, err


def type_text(text: str) -> str:
    """Type text at the currently focused window.

        Backend strategy:
            - Wayland session (XDG_SESSION_TYPE=wayland): wtype, then ydotool,
                then xdotool. xdotool goes last because on GNOME 50 / Xwayland
                with -enable-ei-portal it exits 0 while its keystrokes are
                silently dropped, so nothing after it would ever be tried.
                See docs/adr/0005-wayland-typing-order-and-ydotool-stdin.md.
            - X11: xdotool type without --window, matching the original
                behaviour of the old voxtype.sh, then wtype, then ydotool.

    Returns a string token identifying which backend was used.
    """
    payload = (text + " ").encode("utf-8", errors="replace")
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()

    if typing_backend_mode == "auto":
        backend_order = ["wtype", "ydotool", "xdotool"] if session == "wayland" else ["xdotool", "wtype", "ydotool"]
    else:
        backend_order = [typing_backend_mode]

    tried: list[str] = []

    for backend in backend_order:
        tried.append(backend)

        if backend == "wtype":
            if not _cmd_exists("wtype"):
                if typing_diag_enabled:
                    log("WARN", "wtype selected but not installed")
                continue
            # wtype rejects `-d 0` ("Invalid sleep time", exit 1), so the flag
            # is passed only for a positive delay; without it wtype does not wait.
            wtype_cmd = ["wtype"]
            if typing_delay_ms > 0:
                wtype_cmd += ["-d", str(typing_delay_ms)]
            rc, _, err = _run_cmd(wtype_cmd + ["-"], input_bytes=payload)
            if rc == 0:
                return "wtype"
            log("WARN", f"wtype failed rc={rc} err={err or '(no stderr)'}")
            continue

        if backend == "xdotool":
            if not _cmd_exists("xdotool"):
                if typing_diag_enabled:
                    log("WARN", "xdotool selected but not installed")
                continue
            focus_id = ""
            focus_name = ""
            focus_class = ""
            rc_f, out_f, err_f = _run_cmd(["xdotool", "getwindowfocus"])
            if rc_f == 0:
                focus_id = out_f
                if typing_diag_enabled and focus_id:
                    rc_n, out_n, _ = _run_cmd(["xdotool", "getwindowname", focus_id])
                    if rc_n == 0:
                        focus_name = out_n
                    rc_c, out_c, _ = _run_cmd(["xdotool", "getwindowclassname", focus_id])
                    if rc_c == 0:
                        focus_class = out_c
            else:
                log("WARN", f"xdotool getwindowfocus failed rc={rc_f} err={err_f or '(no stderr)'}")

            # `--file -` reads what to type from stdin. Passing the text as an
            # argument instead would publish every dictated phrase in
            # /proc/<pid>/cmdline, which is world-readable on a default Linux
            # mount. See docs/adr/0002-typing-via-stdin.md.
            rc_t, _, err_t = _run_cmd(
                ["xdotool", "type", "--clearmodifiers", "--delay", str(typing_delay_ms),
                 "--file", "-"],
                input_bytes=payload,
            )
            if rc_t == 0:
                if typing_diag_enabled and focus_id:
                    return f"xdotool:{focus_id}:{focus_class}:{focus_name}"
                return "xdotool"
            log("WARN", f"xdotool type failed rc={rc_t} err={err_t or '(no stderr)'}")
            continue

        if backend == "ydotool":
            if not _cmd_exists("ydotool"):
                if typing_diag_enabled:
                    log("WARN", "ydotool selected but not installed")
                continue
            # `--file -` reads the text from stdin, like the other two backends,
            # so it never appears in /proc/<pid>/cmdline (ADR 0002, gap closed
            # by ADR 0005). From a file or stdin ydotool also leaves escape
            # processing off, so a dictated backslash is typed literally.
            # ydotool presses US key positions; translate for the active layout
            # (keymap.py). Characters the layout cannot reach without AltGr are
            # dropped; only the characters themselves are logged, not the phrase.
            keys_text, dropped = remap_for_ydotool(text + " ", ydotool_layout)
            if dropped:
                log("WARN", f"ydotool layout={ydotool_layout} cannot type {dropped!r}; skipped")
            rc, _, err = _run_cmd(
                ["ydotool", "type", "--key-delay", str(typing_delay_ms), "--file", "-"],
                input_bytes=keys_text.encode("utf-8", errors="replace"),
            )
            if rc == 0:
                return "ydotool"
            log("WARN", f"ydotool failed rc={rc} err={err or '(no stderr)'}")

    log("WARN", f"No typing backend succeeded mode={typing_backend_mode} tried={','.join(tried)}")
    return ""

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
# Whether the *previous* chunk left a sentence open. Drives continuation
# lowercasing: only a chunk that genuinely continues an unfinished sentence
# should lose its capital letter.
_sentence_open: bool = False
_last_final_at: float = 0.0
_corrections: list = []


def _continues_previous_sentence(now: float) -> bool:
    """True if this chunk should be treated as mid-sentence continuation."""
    if not _sentence_open:
        return False
    # A long gap means a new thought, not a continuation — even if Whisper left
    # the last chunk unterminated. Without this, everything after the first
    # phrase of a session stays lowercase forever.
    return (now - _last_final_at) <= sentence_reset_sec


def on_final(text: str) -> None:
    """Called when a phrase is complete (trailing silence detected)."""
    global _sentence_open, _last_final_at

    now = time.monotonic()
    raw = dedup_final(text.strip())
    corrected = apply_corrections(raw, _corrections)
    if corrected != raw and typing_diag_enabled:
        log("FIX   ", f"{raw!r} -> {corrected!r}")

    # Read the sentence-boundary signal before punctuation is stripped.
    closes_sentence = ends_sentence(corrected)

    out = normalize_continuation_case(
        strip_trailing_period(corrected),
        _continues_previous_sentence(now),
    )
    if not out:
        return

    log("FINAL ", out)
    _sentence_open = not closes_sentence
    _last_final_at = now
    if debug:
        return
    win = type_text(out)
    log("TYPE  ", f"WIN={win}  TEXT={out!r}")

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def _load_user_config() -> str:
    """Load the vocabulary prompt and correction rules. Returns the prompt.

    Neither file is required. A malformed one is reported and skipped — a config
    typo must never stop dictation from starting.
    """
    global _corrections

    literal = os.environ.get("VOXTYPE_INITIAL_PROMPT", "").strip()
    if literal:
        prompt, warning = literal, None
    else:
        prompt, warning = load_vocabulary_prompt(VOCAB_FILE)
    if warning:
        log("WARN  ", warning)
    if prompt:
        log("VOCAB ", f"{len(prompt.split())} words biasing the decoder")

    _corrections, errors = load_corrections(CORRECTIONS_FILE)
    for err in errors:
        log("WARN  ", f"{CORRECTIONS_FILE.name}: {err}")
    if _corrections:
        log("FIXES ", f"{len(_corrections)} correction rules from {CORRECTIONS_FILE}")

    return prompt


def _attach_diagnostics_handler() -> None:
    """Send the RealtimeSTT library's own diagnostic log to LOG_DIR, on request.

    RealtimeSTT is the library that captures the microphone and drives the
    decoder; it runs on every launch. This function only decides whether its
    internal debug messages are also written to a file — it does not start or
    stop anything.

    RealtimeSTT hardcodes a relative 'realtimesst.log' and would create it in
    whatever directory the program was launched from. Attaching our own handler
    to its logger *before* AudioToTextRecorder is constructed — which is also
    passed no_log_file=True — puts the file where every other voxtype file goes.
    The library adds its own handlers rather than replacing existing ones, so
    this one survives construction.
    """
    if not diagnostics_log_enabled:
        return
    import logging
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(DIAGNOSTICS_FILE)
    except OSError as exc:
        log("WARN  ", f"cannot write {DIAGNOSTICS_FILE}: {exc}")
        return
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s.%(msecs)03d - RealTimeSTT: %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    stt_logger = logging.getLogger("realtimestt")
    stt_logger.setLevel(logging.DEBUG)
    stt_logger.addHandler(handler)
    log("DIAG  ", f"engine diagnostics -> {DIAGNOSTICS_FILE}")


def main() -> None:
    from RealtimeSTT import AudioToTextRecorder

    # Serve Silero VAD from the project-local ONNX file instead of torch.hub's
    # network/cache path (which was wiped, breaking every run). Must run before
    # AudioToTextRecorder() — that constructor is where Silero is loaded.
    # See src/silero_onnx_vad.py for the why.
    from silero_onnx_vad import install_torch_hub_shim

    install_torch_hub_shim(log=log)

    _attach_diagnostics_handler()

    log(
        "START ",
        f"model={model_dir}  debug={debug}  log={log_mode}  quiet={int(quiet)}  "
        f"typing_diag={typing_diag_enabled}  typing_backend={typing_backend_mode}  "
        f"language={language or 'auto'}  ydotool_layout={ydotool_layout}  "
        f"typing_delay={typing_delay_ms}ms  silence={post_speech_silence_ms}ms  "
        f"min_rec={min_recording_ms}ms  beam={beam_size}  compute={compute_type}  "
        f"normalize_audio={int(normalize_audio)}  whisper_vad={int(whisper_vad_filter)}",
    )
    initial_prompt = _load_user_config()
    if typing_backend_invalid:
        log(
            "WARN",
            f"Invalid VOXTYPE_TYPING_BACKEND={_typing_backend_raw!r}; using 'auto'"
        )
    if language_invalid:
        log("WARN", f"Invalid VOXTYPE_LANGUAGE={_language_raw!r}; using 'en' (use a code like 'it', or 'auto')")
    if language != "en" and Path(model_dir).name.endswith(".en"):
        log(
            "WARN",
            f"Model {Path(model_dir).name!r} is English-only but VOXTYPE_LANGUAGE="
            f"{language or 'auto'}; use a multilingual model (e.g. small, large-v3)"
        )
    if ydotool_layout_invalid:
        log(
            "WARN",
            f"Unsupported VOXTYPE_YDOTOOL_LAYOUT={_ydotool_layout_raw!r}; using 'us' "
            f"(supported: us, {', '.join(sorted(_YDOTOOL_LAYOUTS))})"
        )
    if typing_diag_enabled:
        log(
            "ENV   ",
            " ".join([
                f"session={os.environ.get('XDG_SESSION_TYPE', '') or '-'}",
                f"display={os.environ.get('DISPLAY', '') or '-'}",
                f"wayland={os.environ.get('WAYLAND_DISPLAY', '') or '-'}",
                f"xdotool={int(_cmd_exists('xdotool'))}",
                f"wtype={int(_cmd_exists('wtype'))}",
                f"ydotool={int(_cmd_exists('ydotool'))}",
            ]),
        )

    # The GPU is used by CTranslate2; ask it, not PyTorch (gpu.py, ADR 0007).
    gpu_count = ctranslate2_gpu_count()
    log("GPU   ", f"ctranslate2_gpus={gpu_count}  allocator={os.environ.get('CT2_CUDA_ALLOCATOR', '-')}")
    with realtimestt_sees_gpu(gpu_count > 0):
        recorder = AudioToTextRecorder(
            model=model_dir,
            language=language,
            compute_type=compute_type,
            enable_realtime_transcription=False,  # single model only — no live preview
            spinner=False,
            # --- voice activity detection ---
            silero_sensitivity=silero_sensitivity,
            silero_deactivity_detection=silero_deactivity_detection,
            webrtc_sensitivity=webrtc_sensitivity,
            post_speech_silence_duration=post_speech_silence_sec,
            min_length_of_recording=min_recording_ms / 1000.0,
            min_gap_between_recordings=0.1,
            # --- decoding ---
            beam_size=beam_size,
            initial_prompt=initial_prompt or None,
            normalize_audio=normalize_audio,
            faster_whisper_vad_filter=whisper_vad_filter,
            # BatchedInferencePipeline exists to parallelize long files. Dictation
            # feeds it one short utterance at a time, where batching buys nothing
            # and adds a second chunking layer on top of the VAD segmentation.
            batch_size=0,
            # --- output shape ---
            # Let Whisper's own terminal punctuation through: it is the only signal
            # available for telling a finished sentence from a mid-sentence pause,
            # and on_final() needs it to decide about continuation casing.
            ensure_sentence_ends_with_period=False,
            # Always True: RealtimeSTT would otherwise open its own
            # 'realtimesst.log' in the *current working directory*, wherever the
            # program happened to be launched from. When the STT log is wanted,
            # _attach_diagnostics_handler() below writes it beside the session log
            # instead. See docs/adr/0001-logging-model.md.
            no_log_file=True,
        )

    log("READY ", "Listening — speak now. Ctrl+C to stop.")

    try:
        while True:
            recorder.text(on_final)
    except KeyboardInterrupt:
        log("STOP  ", "Interrupted by user")
    finally:
        recorder.stop()

if __name__ == "__main__":
    main()
