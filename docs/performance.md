# Performance & Latency

This document records the GPU verification and latency analysis for the
dictation runtime, and the tunables that control perceived responsiveness.

## Summary

The GPU path is confirmed working on NVIDIA and AMD and is **not** the
bottleneck. Transcription compute is ~160 ms (NVIDIA RTX 3070) to ~210 ms (AMD
RX 7900 XTX) per phrase with a `small` model, 20–30× real time. Perceived
"slowness" comes almost entirely from two non-GPU sources: the trailing-silence
wait before a phrase is finalized, and the per-character typing delay.

## GPU verification

Measured on the reference machine (2026-07-13):

| Check | Result |
|---|---|
| GPU / driver | NVIDIA GeForce RTX 3070, driver 535.309.01, CUDA 12.2 |
| GPU check | CTranslate2 sees the device (launcher preflight aborts otherwise; see [ADR 0007](adr/0007-amd-rocm-support.md)) |
| RealtimeSTT device | `"cuda"`, which CTranslate2 also uses for ROCm |
| CTranslate2 CUDA devices | `1` |
| Model precision | `model.bin` = 483 MB → stored in **float16** (int8 would be ~242 MB) |
| Effective compute type | `compute_type="default"` runs a float16 model on CUDA in float16 (fast path) |

### Benchmark — a `small.en`-sized model, 5 s audio, `beam_size=5`, RTX 3070

| compute_type | model load | transcribe (avg) | transcribe (min) |
|---|---|---|---|
| `default` | 0.43 s | 163.6 ms | 156.8 ms |
| `float16` | 0.34 s | 157.2 ms | 150.0 ms |
| `int8_float16` | 0.64 s | 162.9 ms | 154.2 ms |

`default`, `float16`, and `int8_float16` all land at ~155–165 ms, so the stored
float16 model with `compute_type="default"` is already optimal — there is no
speed to gain by changing the compute type.

### NVIDIA and AMD side by side (2026-12-16)

Ten real dictation phrases (2–8 s each), `small.en`-sized model, float16,
`beam_size=5`, `CT2_CUDA_ALLOCATOR=cub_caching`:

| GPU | Average per phrase | Exact transcripts |
|---|---|---|
| NVIDIA GeForce RTX 3070 (CUDA) | 0.17 s | 10/10 |
| AMD Radeon RX 7900 XTX (ROCm 7.2.4) | 0.21 s | 10/10, in each of 3 runs |

The bigger AMD card is slightly slower here: a `small` model is too small to
use it fully, and the ROCm build is younger. Both are far below the silence
wait described next.

## Where perceived latency comes from

End-to-end delay after you stop speaking:

```
[you stop talking]
   └─ post_speech_silence_duration  (VAD confirms the phrase ended)   ← tunable
        └─ GPU transcription  (~160 ms, not tunable in practice)
             └─ typing at N ms/char  (text appears on screen)         ← tunable
```

1. **Trailing-silence wait — dominant end-of-phrase lag.**
   Nothing is transcribed until `post_speech_silence_duration` of silence is
   observed. This is the delay you feel at the *end* of each phrase.

2. **Per-character typing — most *visible* drag.**
   The typing backends inject keystrokes with a per-character delay. At the old
   hardcoded 20 ms/char, a ~28-character sentence crawled out over ~0.55 s.
   Confirmed in a session log: `FINAL` at `09:56:04.106` → `TYPE` at
   `09:56:04.442` ≈ 336 ms spent purely typing.

3. **No live preview.** `enable_realtime_transcription=False`, so nothing shows
   on screen until the phrase is finalized. Even sub-second total latency
   *feels* slower because there is no incremental feedback. (Left disabled by
   design — the final full model is more accurate than a live `tiny.en` preview.)

## Tunables

`VOXTYPE_TYPING_DELAY_MS` was chosen for snappy response.
`VOXTYPE_SILENCE_MS` was **raised** from `300` to `600` after the measurement in
[accuracy.md](accuracy.md) showed 35% of chunks arriving at three words or fewer —
it is the one tunable here where the default deliberately spends latency to buy
accuracy. Override both via environment variables.

| Variable | Default | Effect |
|---|---|---|
| `VOXTYPE_TYPING_DELAY_MS` | `0` | Per-character keystroke delay for xdotool/wtype/ydotool. `0` removes the letter-by-letter crawl. Raise to `5`–`10` only if an app drops characters. |
| `VOXTYPE_SILENCE_MS` | `600` | Trailing silence (ms, min 50) before a phrase finalizes. **This is an accuracy setting before it is a latency setting** — it decides how much speech lands in one chunk, and Whisper decodes each chunk with no memory of the previous one. Lowering it toward `300` buys end-of-phrase snappiness and costs accuracy; [accuracy.md](accuracy.md) has the measured fragmentation. |

Examples:

```bash
# Default (fast) behaviour
./scripts/voxtype.sh

# An app drops fast keystrokes — add a small per-char delay
VOXTYPE_TYPING_DELAY_MS=8 ./scripts/voxtype.sh

# You pause mid-thought and it cuts you off — widen the silence window
VOXTYPE_SILENCE_MS=800 ./scripts/voxtype.sh

# You want end-of-phrase snappiness and accept more fragments
VOXTYPE_SILENCE_MS=300 ./scripts/voxtype.sh
```

The values chosen at startup are logged on the `START` line in
the session log (`typing_delay=…ms  silence=…ms`).

## Reproducing the benchmark

Run inside the voxtype environment (`.venv`), on NVIDIA or AMD:

```python
import time, glob, os
import numpy as np, soundfile as sf, ctranslate2
from faster_whisper import WhisperModel

print("GPUs:", ctranslate2.get_cuda_device_count())
print("ct2 compute types:", ctranslate2.get_supported_compute_types("cuda"))

m = WhisperModel("models/small.en", device="cuda", compute_type="default")
warm = glob.glob(os.path.join(os.path.dirname(__import__("RealtimeSTT").__file__), "warmup_audio.wav"))[0]
a, sr = sf.read(warm, dtype="float32")
if a.ndim > 1: a = a[:, 0]
audio = np.tile(a, int(16000 * 5 / len(a)) + 1)[:16000 * 5]

list(m.transcribe(audio, language="en", beam_size=1)[0])  # warm up
t = []
for _ in range(5):
    t0 = time.time(); list(m.transcribe(audio, language="en", beam_size=5, vad_filter=True)[0]); t.append(time.time() - t0)
print(f"avg={sum(t)/len(t)*1000:.1f}ms  min={min(t)*1000:.1f}ms")
```
