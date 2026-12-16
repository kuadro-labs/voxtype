#!/usr/bin/env python3
"""
Local, offline Silero VAD backed by ONNX Runtime.

Why this exists
---------------
RealtimeSTT loads its Silero voice-activity-detection model with
``torch.hub.load("snakers4/silero-vad", ...)``. In its default form that
reaches out to GitHub; the patched form on this machine pointed at
``~/.cache/torch/hub/snakers4_silero-vad_master`` — a global cache directory
that is trivially wiped (and was), which breaks every run with a
``FileNotFoundError`` before the recorder ever reaches READY.

voxtype's contract is "100% local, no network, owned by the project". This
module honours that: it wraps the ``silero_vad.onnx`` file that ships *inside
the project* (``models/silero_vad.onnx``) with a thin object exposing exactly
the two members RealtimeSTT uses on the Silero model:

    * ``model(audio_tensor, sample_rate).item()``  -> speech probability
    * ``model.reset_states()``                     -> clear LSTM state

No torch.hub, no cache directory, no download — ever.

The bundled ONNX is the Silero v4 graph (LSTM ``h``/``c`` state, 64-dim).
Its I/O signature is fixed:
    inputs : input[batch, seq] float, sr int64 scalar, h[2,batch,64], c[2,batch,64]
    outputs: output[batch, 1] float, hn[2,batch,64], cn[2,batch,64]
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch

# ---------------------------------------------------------------------------
# Model file resolution — project-owned first, packaged copy as a fallback.
# Layout-agnostic so the *same* file works in both project layouts:
#   * Linux voxtype:  dictate.py + this module in src/, model in ../models/
#   * Windows port:   dictate.py + this module in the root, model in ./models/
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent


def _resolve_model_path() -> Path:
    """Return the path to a local silero_vad.onnx, or raise with guidance."""
    # 1. Explicit override.
    env = os.environ.get("VOXTYPE_SILERO_ONNX", "").strip()
    if env:
        p = Path(env).expanduser()
        if p.is_file():
            return p
        raise FileNotFoundError(
            f"VOXTYPE_SILERO_ONNX points at a missing file: {p}"
        )

    # 2. Project-vendored copy (the intended, version-controlled location).
    #    Try both the flat and the src/ layouts.
    for vendored in (_HERE / "models" / "silero_vad.onnx",
                     _HERE.parent / "models" / "silero_vad.onnx"):
        if vendored.is_file():
            return vendored

    # 3. Fallback: the copy bundled inside the openwakeword package, if present.
    try:
        import openwakeword  # noqa: F401

        pkg_copy = (
            Path(openwakeword.__file__).resolve().parent
            / "resources"
            / "models"
            / "silero_vad.onnx"
        )
        if pkg_copy.is_file():
            return pkg_copy
    except Exception:
        pass

    raise FileNotFoundError(
        "silero_vad.onnx not found. Vendor it at <project>/models/silero_vad.onnx "
        "to keep the project self-contained, or set VOXTYPE_SILERO_ONNX to an "
        "existing file."
    )


class OnnxSileroVAD:
    """Drop-in replacement for the torch.hub Silero VAD model.

    Only the surface RealtimeSTT relies on is implemented:
    ``__call__(x, sr)`` returning a tensor whose ``.item()`` is the speech
    probability, and ``reset_states()``.
    """

    def __init__(self, model_path: str | os.PathLike) -> None:
        opts = ort.SessionOptions()
        # Single-threaded: VAD runs on tiny 30–60 ms chunks in the audio
        # worker thread; extra threads only add scheduling overhead.
        opts.inter_op_num_threads = 1
        opts.intra_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
        self.reset_states()

    def reset_states(self) -> None:
        # Silero v4 LSTM state: shape [2, batch=1, 64].
        self._h = np.zeros((2, 1, 64), dtype=np.float32)
        self._c = np.zeros((2, 1, 64), dtype=np.float32)

    def __call__(self, x, sr) -> torch.Tensor:
        if isinstance(x, torch.Tensor):
            x = x.detach().cpu().numpy()
        x = np.asarray(x, dtype=np.float32)
        if x.ndim == 1:
            x = x[None, :]  # -> [batch=1, seq]

        out, hn, cn = self._session.run(
            ["output", "hn", "cn"],
            {
                "input": x,
                "sr": np.array(int(sr), dtype=np.int64),
                "h": self._h,
                "c": self._c,
            },
        )
        self._h, self._c = hn, cn
        # Return a tensor so callers can do `.item()`, matching the JIT model.
        return torch.from_numpy(np.asarray(out, dtype=np.float32).reshape(-1))


def load_local_silero_vad() -> OnnxSileroVAD:
    """Instantiate the project-local ONNX Silero VAD."""
    return OnnxSileroVAD(_resolve_model_path())


def install_torch_hub_shim(log=None) -> None:
    """Redirect RealtimeSTT's ``torch.hub.load(... 'silero_vad' ...)`` to the
    local ONNX model.

    RealtimeSTT builds the Silero model inside ``AudioToTextRecorder.__init__``
    via ``torch.hub.load``. Rather than edit the installed package (which any
    ``pip install`` would revert) we replace ``torch.hub.load`` *before*
    constructing the recorder. Only silero_vad requests are intercepted; any
    other hub load (there are none in this app) falls through untouched.

    Call this once, before creating the recorder.
    """
    original_hub_load = torch.hub.load

    def _patched_hub_load(*args, **kwargs):
        model_name = kwargs.get("model")
        if model_name is None and len(args) >= 2:
            model_name = args[1]
        repo = kwargs.get("repo_or_dir")
        if repo is None and len(args) >= 1:
            repo = args[0]

        is_silero = (model_name == "silero_vad") or (
            isinstance(repo, str) and "silero" in repo.lower()
        )
        if is_silero:
            model = load_local_silero_vad()
            if log is not None:
                log("VAD   ", "Silero VAD loaded locally from ONNX (offline)")
            # torch.hub silero returns (model, utils); RealtimeSTT unpacks the
            # tuple but ignores utils, so None is fine.
            return model, None

        return original_hub_load(*args, **kwargs)

    torch.hub.load = _patched_hub_load
