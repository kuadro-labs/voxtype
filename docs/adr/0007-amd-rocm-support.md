# 0007 — AMD GPUs: ROCm CTranslate2, CPU-only PyTorch, cub_caching allocator

- **Status:** accepted
- **Date:** 2026-12-16

## Context

voxtype supported NVIDIA only. The GPU work, Whisper inference, is done
entirely by CTranslate2 through faster-whisper. PyTorch is installed only
because RealtimeSTT imports it: for `torch.multiprocessing`, for
`torch.from_numpy` on audio chunks, for `torch.hub.load` (which voxtype
redirects to a local ONNX Silero model), and for one device check,
`torch.cuda.is_available()`, made in the `AudioToTextRecorder` constructor.

Since v4.7.1 CTranslate2 publishes official ROCm builds
(`rocm-python-wheels-Linux.zip` on its GitHub release, cp39–cp314). They link
against the system ROCm in `/opt/rocm` (tested with 7.2.4) and call the device
`"cuda"`, so faster-whisper needs no change.

Measured on a Radeon RX 7900 XTX (gfx1100), ROCm 7.2.4, Ubuntu 26.04:

1. **A ROCm build of PyTorch cannot share the process.** torch 2.9.1+rocm6.4
   bundles its own `libamdhip64.so` and `libhsa-runtime64.so`. With torch
   imported first, CTranslate2 fails to load:
   `undefined symbol: hsa_amd_memory_get_preferred_copy_engine` in the system
   `libamdhip64.so.7`. With CTranslate2 first, torch reports no GPU.
2. **CTranslate2's default allocator crashes on ROCm.** Transcribing 10
   recordings ended in `CUDA failed with error an illegal memory access was
   encountered` in 3 of 3 runs. With `CT2_CUDA_ALLOCATOR=cub_caching` all
   3 runs passed, 30/30 transcripts exact, 0.21 s per phrase. The same setting
   on an RTX 3070 gave 20/20 exact at 0.17 s, against 0.15 s with the default.
3. **`av` 19 breaks faster-whisper 1.1.1** audio decoding
   (`open() got an unexpected keyword argument 'metadata_errors'`). A fresh
   install pulls it in, because faster-whisper only requires `av>=11`.

## Decision

- On AMD, install **CPU-only PyTorch** and the **ROCm CTranslate2 build**
  from the official release asset, replacing the CUDA build that
  `requirements.txt` installs. `install.sh` does this.
- Ask **CTranslate2**, not PyTorch, whether a GPU is usable, both in the launcher
  preflight and in `dictate.py` (`src/gpu.py`). Around the `AudioToTextRecorder`
  constructor only, `torch.cuda.is_available()` is made to report that answer,
  so RealtimeSTT picks `"cuda"` for its transcription worker. It is restored
  afterwards. Nothing changes on NVIDIA, where both already agree.
- Default **`CT2_CUDA_ALLOCATOR=cub_caching`** on every GPU, set in
  `dictate.py` before CTranslate2 is imported. A value the user exports wins.
- Pin **`av==17.0.1`** in `requirements.txt`.
- Select the environment, and thereby the GPU, with `VOXTYPE_VENV`; by default
  the launcher uses the first existing of `.venv`, `.venv-nvidia`, `.venv-rocm`.

## Alternatives considered

- **A PyTorch build for the same ROCm as the system.** It would have to match
  the system ROCm exactly and be replaced at every ROCm upgrade, at 4–5 GB per
  install, to serve one boolean check. Rejected.
- **Putting `/opt/rocm/lib` first with `LD_LIBRARY_PATH` or `LD_PRELOAD`.**
  This mixes the PyTorch build with a ROCm version it was not built for. It is
  fragile and invisible to the user. Rejected.
- **Patching RealtimeSTT's device check in the installed package.** Any
  `pip install` reverts it. The scoped substitution in `gpu.py` lives in
  voxtype. Rejected.
- **Setting the allocator only on AMD.** It needs a vendor check, and
  `cub_caching` costs nothing measurable on NVIDIA. One default is simpler.

## Consequences

- AMD installs are smaller (CPU PyTorch is about 200 MB instead of 4.5 GB).
- The supported AMD chips are those the CTranslate2 ROCm build targets. This
  was tested on gfx1100; `install.sh` warns for chips outside its list.
- `gpu.realtimestt_sees_gpu` depends on RealtimeSTT reading
  `torch.cuda.is_available()` in its constructor. If a RealtimeSTT upgrade
  moves that check, AMD falls back to the CPU. The `GPU` log line and the GPU
  memory use show this.
- Upgrading CTranslate2 means downloading the matching ROCm asset: keep
  `CT2_VERSION` in `install.sh` equal to the pin in `requirements.txt`.
