"""GPU detection for voxtype, NVIDIA (CUDA) and AMD (ROCm) alike.

The GPU work in voxtype is done by CTranslate2 (through faster-whisper), so the
question "is there a usable GPU?" is asked of CTranslate2, not PyTorch. On an
AMD setup PyTorch is the CPU-only build: a ROCm build of PyTorch bundles its own
ROCm runtime, which conflicts with the system ROCm that the CTranslate2 ROCm
build links against (ADR 0007). CTranslate2 calls the device "cuda" on both.

RealtimeSTT, however, decides the device itself in its constructor with
`torch.cuda.is_available()`, which is False with CPU-only PyTorch, and would
silently fall back to the CPU. `realtimestt_sees_gpu()` answers that one check
from CTranslate2 for the duration of the constructor only, then restores it.
"""

from __future__ import annotations

import contextlib


def ctranslate2_gpu_count() -> int:
    """Number of GPUs CTranslate2 can use (CUDA or ROCm build); 0 on error."""
    try:
        import ctranslate2

        return int(ctranslate2.get_cuda_device_count())
    except Exception:
        return 0


@contextlib.contextmanager
def realtimestt_sees_gpu(gpu_available: bool):
    """While active, make torch.cuda.is_available() report `gpu_available`.

    Used only around AudioToTextRecorder(...), whose constructor picks the
    transcription device once and passes it to its worker process. Does
    nothing when PyTorch already agrees (the NVIDIA setup).
    """
    import torch

    original = torch.cuda.is_available
    if bool(original()) == gpu_available:
        yield
        return
    torch.cuda.is_available = lambda: gpu_available  # type: ignore[assignment]
    try:
        yield
    finally:
        torch.cuda.is_available = original  # type: ignore[assignment]
