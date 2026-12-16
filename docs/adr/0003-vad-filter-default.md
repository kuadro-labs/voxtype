# 0003 — `VOXTYPE_WHISPER_VAD_FILTER=1` is the recommended setting for suppressing invented sentences

- **Status:** accepted
- **Date:** 2026-09-06

## Context

Whisper cannot report "there was no speech here". Handed a chunk of audio
containing only silence, a keyboard click or a breath, it emits the most
probable text for such audio in its training material, which was largely
YouTube. Measured on `~/.local/share/voxtype/session.log` covering 2026-07-17 to
2026-09-06: of 7,055 finalized phrases, roughly 181 were invented, including 53
occurrences of "Thanks for watching".

The first voice-activity pass, inside RealtimeSTT, decides *where a phrase
starts and ends*. It cannot decide *whether the chunk it cut out contains speech
at all*, and when it is wrong the chunk is transcribed anyway.

faster-whisper has four guards against this — `no_speech_threshold`,
`log_prob_threshold`, `compression_ratio_threshold` and `temperature`.
RealtimeSTT forwards only four decoding arguments to `model.transcribe()`:
`beam_size`, `initial_prompt`, `suppress_tokens` and `vad_filter`. None of the
guards is among them. Patching around that from `dictate.py` does not work
either: RealtimeSTT calls `multiprocessing.set_start_method("spawn")` and runs
the decoder in a child process that never sees a monkey-patch applied in the
parent.

## Decision

We will recommend `VOXTYPE_WHISPER_VAD_FILTER=1`, which enables faster-whisper's
own voice-activity pass over the already-segmented chunk and discards it before
any text is generated. It is set in the user's `~/bin/voxtype` wrapper.

The **default in the code stays `0`.** The measurement below is specific to one
voice, one microphone and one room; a default that ships to strangers should not
rest on a single setup's numbers.

Measured 2026-09-06 against 179 recordings of one speaker's own voice:

| What was measured | `=0` | `=1` |
|---|---|---|
| Word error rate, 179 recordings | 4.59% | 4.95% |
| Empty results, 179 recordings | 2 | 1 |
| Empty results, 63 recordings of 0.3–2.5 s | 1 | **0** |

Every one of six synthetic non-speech inputs produced an invented sentence with
the filter off and an empty string with it on.

## Alternatives considered

- **`no_speech_threshold=0.4`** — measured, and it suppressed every case just as
  well. Not reachable: RealtimeSTT does not forward it.
- **`temperature=0.0`, `log_prob_threshold=-0.7`, `condition_on_previous_text=False`**
  — each measured individually with the vocabulary prompt active. **None** of
  them suppressed anything. They are also unreachable, so this is moot, but it
  is recorded so no one spends time trying to reach them.
- **Forking or vendoring RealtimeSTT** to expose the guards. Rejected: the one
  reachable guard already works, and this project has been bitten before by
  patching an installed package — every `pip install` silently reverted it,
  which is why [src/silero_onnx_vad.py](../../src/silero_onnx_vad.py) exists.
- **A blocklist in `postprocess.py`** deleting known invented phrases after the
  fact. Kept only as a fallback: it cannot generalize to a phrase not yet seen,
  and the deletion is not clean — verified that `"Thanks for watching!"` becomes
  `"!"`, because the punctuation is outside the matched words.
- **Retraining the model.** Measured and rejected: the custom fine-tune and
  stock `small.en` both invent text on digital silence, so the behaviour
  survives fine-tuning.

## Consequences

- Word error rate rises by 0.36 percentage points. Accepted.
- The filter acts on audio, so it cannot catch an invented sentence produced
  from a chunk that does contain speech. The correction dictionary remains the
  fallback for a specific recurring phrase.
- **A vocabulary prompt must not be enabled without this filter.** Measured:
  with a ten-term `initial_prompt` and the filter off, all four synthetic
  non-speech inputs produced invented sentences, where two of them had produced
  nothing without the prompt. With the filter on, all four produced nothing even
  with the prompt. `~/.config/voxtype/vocabulary.txt` does not yet exist on this
  machine; [accuracy.md](../accuracy.md) now warns before telling anyone to
  create it.
- The measurement is per-microphone. Changing microphone or room means re-running
  it — the scripts are in
  [accuracy.md](../accuracy.md#reproducing-these-measurements).
