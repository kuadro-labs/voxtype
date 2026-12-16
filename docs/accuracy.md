# Accuracy — why it mishears you, and what to do about it

Dictation errors are rarely "the model is bad". In this pipeline they come from
five distinct places, and each has a different fix.

**Two failure modes, and they are not the same problem.** Read the one you have:

| What you see | What it is | Go to |
|---|---|---|
| A word you said came out as a different word — "dashboard" → "dashport" | **Mishearing.** The decoder had too little context | [The root cause](#the-root-cause-fragments-have-no-context), then steps 1–5 |
| A sentence you never said appears — "Thanks for watching!", "click click click" | **Hallucination.** The decoder was handed audio with no speech in it and invented fluent text to fill the gap | [Step 0](#0-invented-sentences--hallucination) — one environment variable |

Work down in order: step 0 and the first two cost nothing and fix most of it.

## 0. Invented sentences — hallucination

Whisper never returns "I heard nothing". Handed a chunk containing only silence,
a keyboard click, a breath or room tone, it emits the most probable text for
such audio in its training data — and its training data is largely YouTube. So
you get video sign-offs you never spoke:

```
Thanks for watching!
you can help me to find the link in the description
click click click
That's it for this video. Thanks for watching. See you next time
```

**This is not a fine-tuning problem and not a microphone problem.** Measured on
one setup (2026-09-06) by feeding synthetic non-speech directly to the
decoder: the stock `small.en` model and the custom fine-tune both invent text on
digital silence, and the fine-tune does so slightly *less* often. Retraining will
not remove it.

### The fix — one variable

`VOXTYPE_WHISPER_VAD_FILTER` switches on faster-whisper's **own** internal
voice-activity pass, which runs inside the decoder and discards a chunk it
judges to contain no speech, before any text is generated.

```bash
VOXTYPE_WHISPER_VAD_FILTER=1 ./scripts/voxtype-custom.sh
```

To make it permanent, set it in your `~/bin/voxtype` wrapper (see
[launcher.md](launcher.md)):

```bash
export VOXTYPE_WHISPER_VAD_FILTER=1
```

Measured effect on the six non-speech cases above: **every invented sentence
became an empty string.** Nothing was typed.

### What it costs — measured, not assumed

This document previously warned that the filter can trim a short chunk to
nothing and silently drop a real phrase. That risk was measured against 179
recordings of one speaker's own voice (a dataset made with `finetune/`). **Re-run it
on your own recordings — these numbers describe one voice, one microphone and
one room:**

| Test set | What was measured | `=0` (today) | `=1` |
|---|---|---|---|
| 179 full recordings | Word error rate | 4.59% | 4.95% |
| 179 full recordings | Phrases returned empty | 2 | 1 |
| 63 recordings of dictation length (0.3–2.5 s) | Phrases returned empty | 1 | **0** |
| 59 sub-second mid-utterance slices (0.8 s) | Phrases returned empty | 1 | 1 |

The filter dropped **nothing that the current setting does not also drop**, on
that voice and that microphone. The cost was 0.36 percentage points of word
error rate. Re-measure for your own setup, and again if you change microphone or
record in a noisier room — the
commands are in [Reproducing these measurements](#reproducing-these-measurements).

### Warning — the vocabulary prompt multiplies hallucination

Read this before doing step 1. Whisper conditions its output on
`initial_prompt` — the text `~/.config/voxtype/vocabulary.txt` supplies — and on
a chunk with no speech that conditioning gives it *more* to build on, not less.
Same audio, same model, measured 2026-09-06:

| Non-speech chunk | No vocabulary prompt | With a 10-term vocabulary prompt |
|---|---|---|
| 1.0 s digital silence | `You` | `Thank you for watching.` |
| 1.0 s faint hiss | *(empty)* | `And that's it for this video.` |
| 0.5 s keyboard click | `You` | `And now, let's get started.` |
| 0.8 s breath | *(empty)* | `See you next time.` |

**Set `VOXTYPE_WHISPER_VAD_FILTER=1` before you create `vocabulary.txt`.** With
the filter on, every one of those four returned an empty string even with the
prompt active. The two settings are a pair; the prompt alone makes dictation
worse in a way that is easy to blame on the wrong thing.

### Why the usual Whisper fixes are not available here

faster-whisper has purpose-built hallucination guards —
`no_speech_threshold` (reject a segment the model itself flags as non-speech),
`log_prob_threshold` (reject low-confidence output), `temperature` (how much the
decoder is allowed to invent), `compression_ratio_threshold` (catch repetition
loops such as "click click click"). **RealtimeSTT does not expose any of them.**
Its `AudioToTextRecorder` constructor forwards exactly four decoding arguments to
`model.transcribe()`: `beam_size`, `initial_prompt`, `suppress_tokens` and
`vad_filter`.

Patching around this from `src/dictate.py` does not work either: RealtimeSTT
calls `multiprocessing.set_start_method("spawn")` and runs the decoder in a
separate child process, which re-imports its own modules and never sees a
monkey-patch applied in the parent. (The `torch.hub` shim in
`src/silero_onnx_vad.py` works only because Silero VAD loads in the parent.)

Measured individually with the vocabulary prompt active, on the same four
chunks — which of the guards would actually have helped:

| Guard | Reachable from voxtype? | Suppressed the hallucination? |
|---|---|---|
| `vad_filter` | ✅ `VOXTYPE_WHISPER_VAD_FILTER=1` | ✅ all four |
| `no_speech_threshold=0.4` | ❌ | ✅ all four |
| `temperature=0.0` | ❌ | ❌ none |
| `log_prob_threshold=-0.7` | ❌ | ❌ none |
| `condition_on_previous_text=False` | ❌ | ❌ none |

The one guard that works is the one you can already reach. Nothing needs to be
written, forked or patched.

### If something still gets through

`VOXTYPE_WHISPER_VAD_FILTER=1` acts on the audio, so it cannot catch an invented
sentence produced from a chunk that *does* contain speech. For a specific phrase
that keeps recurring, the correction dictionary (step 2) accepts an **empty**
right-hand side, which deletes the match:

```
thanks for watching =>
click click click   =>
```

⚠️ **Deletion is not clean, so use it only as a fallback.** The rule removes the
words it matched and nothing else. Verified 2026-09-06:
`"Thanks for watching!"` becomes `"!"` — the exclamation mark was not part of the
matched phrase, so a lone `!` is still typed. A match in the middle of a real
sentence leaves a double space. Prefer the audio-level fix above.

## The root cause: fragments have no context

Whisper decodes each finalized phrase **in isolation**. It has no memory of the
phrase before it. So the amount of audio in one chunk is the amount of context
it gets to disambiguate with — and a three-word chunk gives it almost none.
"dashboard" becomes "dashport", "max attention" becomes "mass attention".

A chunk is finalized after `VOXTYPE_SILENCE_MS` of trailing silence. Set that
too low and normal speech gets sliced into fragments. Measured on a real
474-phrase session at the old 300 ms default:

| Words in chunk | Share of chunks |
|---|---|
| 1–3 | 35% |
| 4–6 | 35% |
| 7+ | 30% |

A third of everything transcribed was a fragment. The default is now **600 ms**
(also RealtimeSTT's own default), which keeps natural phrases intact.

```bash
VOXTYPE_SILENCE_MS=800 ./scripts/voxtype-custom.sh   # still fragmenting
VOXTYPE_SILENCE_MS=300 ./scripts/voxtype-custom.sh   # prefer speed over accuracy
```

Check your own distribution any time:

```bash
grep -h FINAL ~/.local/share/voxtype/session*.log \
  | sed 's/.*FINAL  *| //' | awk '{print NF}' | sort -n | uniq -c
```

If the 1–3 word band is much above ~15%, raise `VOXTYPE_SILENCE_MS` before
touching anything else.

## 1. Teach it your words — vocabulary prompt

> ⚠️ **Set `VOXTYPE_WHISPER_VAD_FILTER=1` first.** A vocabulary prompt sharply
> increases invented sentences on non-speech audio — measured, with the numbers,
> in [step 0](#warning--the-vocabulary-prompt-multiplies-hallucination). The two settings
> belong together.

Whisper accepts an `initial_prompt` that biases decoding toward the words it
contains. This is the intended mechanism for names, jargon and spellings, and it
needs no retraining.

```bash
mkdir -p ~/.config/voxtype
cp config/vocabulary.example.txt ~/.config/voxtype/vocabulary.txt
$EDITOR ~/.config/voxtype/vocabulary.txt
```

Keep it short, current, and written as natural text. It shares the decoder's
context window (capped at 180 words here); a prompt stuffed with terms you are
not saying today only dilutes the ones you are.

Confirm it loaded — the startup log prints `VOCAB | <n> words biasing the decoder`.

Override the file with a one-off string via `VOXTYPE_INITIAL_PROMPT`.

## 2. Fix the words it always gets wrong — correction dictionary

For a term that comes out wrong *consistently*, stop negotiating with the
decoder and just substitute it:

```bash
cp config/corrections.example.txt ~/.config/voxtype/corrections.txt
```

```
dashport      => dashboard
vox type      => voxtype
see translate => CTranslate2
```

Case-insensitive, word-boundary anchored, capitalization-preserving, multi-word
phrases supported, applied top to bottom. Malformed lines are logged and
skipped, never fatal. Applied fixes appear as `FIX` lines with
`VOXTYPE_TYPING_DIAG=1`.

Mine your own list from a session log:

```bash
grep -h FINAL ~/.local/share/voxtype/session*.log
```

## 3. Check the audio going in

Whisper is trained on well-levelled audio and degrades on quiet input. A
low-gain mic is a common and completely invisible cause of "it mishears me".

voxtype peak-normalizes every chunk to −0.95 dBFS before transcription
(`VOXTYPE_NORMALIZE_AUDIO=1`, on by default), which compensates for a quiet
signal — but not for a bad one. Normalization amplifies room noise and hiss
along with your voice.

Worth checking at the source:

```bash
arecord -f cd -d 5 /tmp/mictest.wav && aplay /tmp/mictest.wav
alsamixer   # F4 for capture, raise the mic level if it is low
```

A headset or directional mic 10–20 cm from your mouth beats a laptop array mic
by more than any software setting in this document.

## 4. Decoder and VAD knobs

Only worth touching once the above are done.

| Variable | Default | Effect on accuracy |
|---|---|---|
| `VOXTYPE_SILENCE_MS` | `600` | **The main lever.** Trailing silence before a phrase finalizes. Higher = more context = fewer errors, at the cost of end-of-phrase latency. |
| `VOXTYPE_BEAM_SIZE` | `5` | Beam search width. `1` is greedy and faster but measurably worse; above `5` the returns are negligible. |
| `VOXTYPE_NORMALIZE_AUDIO` | `1` | Peak-normalize each chunk. Set `0` if your mic is already hot and normalization is amplifying noise. |
| `VOXTYPE_MIN_RECORDING_MS` | `300` | Shortest burst worth transcribing. Below this it is more likely a lip smack than a word — and Whisper will hallucinate text for it. |
| `VOXTYPE_SILERO_DEACTIVITY` | `1` | Use neural Silero VAD (not the WebRTC energy heuristic) to detect that speech *stopped*. WebRTC clips quiet trailing consonants. |
| `VOXTYPE_SILERO_SENSITIVITY` | `0.4` | Speech-detection threshold, 0–1. Lower = more eager to hear speech. |
| `VOXTYPE_WEBRTC_SENSITIVITY` | `2` | WebRTC VAD aggressiveness, 0–3. Higher discards more non-speech — and more quiet speech with it. |
| `VOXTYPE_WHISPER_VAD_FILTER` | `0` | faster-whisper's *own* internal VAD, on top of the one that already segmented the chunk. **Set this to `1`** — it is the only reachable suppressor of invented sentences, and its measured cost on this voice is 0.36 pp of word error rate with no extra dropped phrases. See [step 0](#0-invented-sentences--hallucination). The default stays `0` only because the measurement is per-microphone. |
| `VOXTYPE_SENTENCE_RESET_S` | `8` | Silence after which the next phrase is treated as a new sentence and keeps its capital letter. |
| `VOXTYPE_COMPUTE_TYPE` | `default` | `default` runs the stored float16 weights in float16 on CUDA — already optimal (see [performance.md](performance.md)). Use `int8` only on CPU fallback. |

Every value in use is echoed on the `START` line of
the session log (see [privacy.md](privacy.md)).

## 5. Use a bigger model

If the pipeline is tuned and errors persist, the model is genuinely the limit.
`small.en` is 483 MB and the accuracy floor of this setup.

- **`medium.en`** — roughly 1.5 GB in float16, a clear accuracy step up, still
  comfortable on 8 GB of VRAM. Expect transcription to go from ~160 ms to
  ~400 ms per phrase.
- **`distil-large-v3`** — near large-v3 accuracy at a fraction of the cost, and
  the best quality-per-millisecond option available today.

Point voxtype at any CTranslate2 model directory:

```bash
./scripts/voxtype.sh /path/to/ct2-medium-en
```

If you have fine-tuned a model on your own voice, note that a bigger generic
model gives that up — a fine-tune is worth a lot on *your* speech patterns. Test
both on the same phrases before deciding; if the bigger base model wins, the
right end state is to fine-tune *that* one ([finetune/](../finetune/README.md)).

## What will not help

- **Changing `compute_type`.** Benchmarked: `default`, `float16` and
  `int8_float16` all land within 10 ms of each other. Precision is not your
  problem.
- **A faster GPU.** Transcription is ~160 ms of a multi-second round trip.
- **Enabling live preview.** `enable_realtime_transcription` runs a *tiny*
  model for on-screen feedback. It makes the system feel faster and the text
  it shows is less accurate, not more.
- **Retraining, if the problem is invented sentences.** Hallucination on
  non-speech audio is behaviour inherited from Whisper's pre-training, and it
  survives fine-tuning: measured here, the custom fine-tune and stock `small.en`
  both invent text on digital silence. Fix it at the audio level
  ([step 0](#0-invented-sentences--hallucination)); fine-tune for *vocabulary*
  ([finetune/](../finetune/README.md)).

## Reproducing these measurements

Everything in [step 0](#0-invented-sentences--hallucination) was measured on this
machine, not assumed. Both scripts run inside the voxtype environment (`.venv`) from the repo root.

**Does the decoder invent text on non-speech, and does the filter stop it?**

```python
import numpy as np
from faster_whisper import WhisperModel

SR = 16000
rng = np.random.default_rng(0)
def norm(a):                                   # what dictate.py does
    p = np.max(np.abs(a)); return (a / p) * 0.95 if p > 0 else a

cases = {
    "silence 1.0s": np.zeros(SR, dtype=np.float32),
    "hiss 1.0s":    norm(rng.normal(0, 1e-4, SR).astype(np.float32)),
    "click 0.5s":   norm(np.concatenate([np.zeros(int(.2 * SR), dtype=np.float32),
                         rng.normal(0, .3, 400).astype(np.float32),
                         np.zeros(int(.28 * SR), dtype=np.float32)])),
    "breath 0.8s":  norm(np.convolve(rng.normal(0, 1, int(.8 * SR)),
                         np.ones(60) / 60, "same").astype(np.float32)),
}
PROMPT = "voxtype, CTranslate2, RealtimeSTT, Silero VAD, xdotool, Wayland."

m = WhisperModel("models/small.en", device="cuda", compute_type="default")
for label, kw in (("prompt, filter off", dict(vad_filter=False)),
                  ("prompt, filter on",  dict(vad_filter=True))):
    print(f"--- {label} ---")
    for name, audio in cases.items():
        segs, _ = m.transcribe(audio, language="en", beam_size=5,
                               suppress_tokens=[-1], initial_prompt=PROMPT, **kw)
        print(f"  {name:14s} -> {' '.join(s.text for s in segs).strip()!r}")
```

**What does the filter cost on real speech?** Point it at any folder of
`NNNN.wav` + `NNNN.txt` pairs, such as the recordings made with
[finetune/](../finetune/README.md):

```python
import glob, re, numpy as np, soundfile as sf
from faster_whisper import WhisperModel

REC = "finetune/data/recordings"   # your own NNNN.wav + NNNN.txt pairs

def words(t): return re.sub(r"[^a-z0-9 ]", "", t.lower()).split()
def edits(ref, hyp):                           # Levenshtein over words
    r, h = words(ref), words(hyp)
    d = np.zeros((len(r) + 1, len(h) + 1), dtype=int)
    d[:, 0] = np.arange(len(r) + 1); d[0, :] = np.arange(len(h) + 1)
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i-1, j] + 1, d[i, j-1] + 1,
                          d[i-1, j-1] + (r[i-1] != h[j-1]))
    return d[len(r), len(h)], len(r)

pairs = []
for w in sorted(glob.glob(f"{REC}/*.wav")):
    a, sr = sf.read(w, dtype="float32")
    if a.ndim > 1: a = a[:, 0]
    p = np.max(np.abs(a))
    pairs.append((open(w[:-4] + ".txt").read().strip(),
                  (a / p) * 0.95 if p > 0 else a))

m = WhisperModel("models/small.en", device="cuda", compute_type="default")
for vf in (False, True):
    err = tot = empty = 0
    for ref, audio in pairs:
        segs, _ = m.transcribe(audio, language="en", beam_size=5,
                               suppress_tokens=[-1], vad_filter=vf)
        hyp = " ".join(s.text for s in segs).strip()
        if not hyp: empty += 1
        e, n = edits(ref, hyp); err += e; tot += n
    print(f"vad_filter={vf!s:5s} WER={err/tot*100:5.2f}%  empty={empty}/{len(pairs)}")
```

Re-run both after changing microphone, room, or model.
