# Fine-tuning: teach the model your voice

**Optional.** voxtype works well with the stock models. Fine-tuning is for when
it keeps mishearing *you*: your accent, your names, your jargon. You record
yourself reading sentences, a short training run adapts a Whisper model to those
recordings, and voxtype then uses the adapted model.

How much it helps depends on your voice, your words and your recordings, so
the last step measures it: [compare.py](#5-check-that-it-helped) tests both
models on recordings the new one never trained on. One measured example: with
179 recordings of one voice and a 2-minute training run on an AMD RX 7900 XTX,
the words wrong on held-out recordings fell from 18.6% (stock `small.en`) to 11.0%.

> **Before you start, try the cheap fixes.** A vocabulary file and a corrections
> file fix most wrong words in five minutes ([docs/accuracy.md](../docs/accuracy.md)).
> Fine-tuning takes an evening.

**Contents:** [What you need](#what-you-need) · [1. Set up](#1-set-up) ·
[2. Record](#2-record-your-voice) · [3. Train](#3-train) · [4. Convert](#4-convert-for-voxtype) ·
[5. Check](#5-check-that-it-helped) · [6. Use it](#6-use-it-every-day) ·
[Other languages](#other-languages) · [Sharing a model](#sharing-or-downloading-a-fine-tuned-model) ·
[Privacy](#your-recordings-stay-private) · [Troubleshooting](#troubleshooting)

```mermaid
flowchart LR
    S["sentences/en.txt<br/>or your own list"] --> R["record.py<br/>you read them aloud"]
    R --> D[("finetune/data/<br/>recordings — private")]
    D --> T["train.py<br/>adapts Whisper on the GPU"]
    T --> C["convert.py<br/>to voxtype's format"]
    C --> M[("models/my-whisper")]
    M --> X["compare.py<br/>did it help?"]
    M --> V["voxtype"]
```

## What you need

| | Needed |
|---|---|
| voxtype installed | with `./install.sh` ([README](../README.md#install)) |
| A graphics card with **8 GB or more** | NVIDIA, or AMD with ROCm. Less can work with `--batch-size 2`. Training runs on the card, so a different card from the one voxtype uses is fine |
| Disk | about 16 GB for the training environment on AMD (about 6 GB on NVIDIA), plus 10 GB of free space while training (1 GB is kept afterwards) |
| Time | about an hour to record 150 sentences, 10–30 minutes to train |
| A quiet room and **the microphone you dictate with** | the model learns the microphone too |

All commands below are typed in a terminal **inside the voxtype folder**
(`cd ~/voxtype` first).

## 1. Set up

Once. Creates a separate environment, `finetune/.venv`, with what training
needs (it downloads 2–4 GB, which take up to 16 GB once installed):

```bash
./finetune/setup.sh
```

If you have both an NVIDIA and an AMD card, it asks which one to train on. It
ends with `✓ Ready.`

## 2. Record your voice

```bash
finetune/.venv/bin/python finetune/record.py
```

It shows one sentence at a time. Press `Enter`, read the sentence aloud the way
you normally dictate, then press `Enter` again. `r` re-records the last one, `s`
skips one, `q` stops. **You can stop at any time and continue later**: run the
same command again and it resumes where you left off.

Tips that matter more than anything else:

- **150 recordings is a good start**, 300 is better. Fewer than 50 teaches
  the model very little.
- **Use your own sentences.** The included list ([sentences/en.txt](sentences/en.txt))
  is general. Sentences with *your* words (names, products, jargon, the phrases
  you dictate every day) help most. Copy the file, edit it, and record with
  `--sentences finetune/sentences/mine.txt`.
- Speak as you do when dictating, not slower or more carefully.
- Each recording must match its sentence. If you stumble, press `r`.

Recordings are saved in `finetune/data/recordings/` as `0001.wav` + `0001.txt`.

## 3. Train

```bash
finetune/.venv/bin/python finetune/train.py
```

It starts from `openai/whisper-small.en` (downloaded once, about 1 GB), trains
on 90% of your recordings and keeps 10% aside to measure progress. Lines with
`eval_wer` show the error rate on those held-out recordings; it should go down.
It ends with `Fine-tuned model saved to: …/final`.

Useful options (`--help` lists them all):

| Option | When |
|---|---|
| `--batch-size 2` | it stops with "out of memory" |
| `--gpu 1` | to train on the second graphics card |
| `--base-model openai/whisper-medium.en` | for a bigger, more accurate model (needs more memory and time) |
| `--steps 400` | to train longer than the automatic choice |

## 4. Convert for voxtype

```bash
finetune/.venv/bin/python finetune/convert.py --name my-whisper
```

This creates `models/my-whisper/`, in the format voxtype runs.

## 5. Check that it helped

```bash
.venv/bin/python finetune/compare.py models/small.en models/my-whisper
```

(Note the different environment: `.venv`, voxtype's own.) It transcribes the
held-out recordings, the ones the model never trained on, with each model and
prints the **WER**, the share of words wrong. Lower is better. If your model is
not clearly better, record more (or better-matching) sentences and train again.

Then try it live, without typing anything:

```bash
./scripts/voxtype.sh models/my-whisper debug
```

## 6. Use it every day

Open `~/.local/bin/voxtype` in a text editor and change the model folder on the
last line from `models/small.en` to `models/my-whisper`. Run `voxtype` as usual.

## Other languages

Use a multilingual base model, and write your sentences in your language:

```bash
finetune/.venv/bin/python finetune/record.py --sentences finetune/sentences/mine-it.txt
finetune/.venv/bin/python finetune/train.py --base-model openai/whisper-small --language it
finetune/.venv/bin/python finetune/convert.py --name my-whisper-it
.venv/bin/python finetune/compare.py models/small models/my-whisper-it --language it
```

and dictate with `VOXTYPE_LANGUAGE=it`. (Download the stock `small` model for the
comparison first: `./scripts/voxtype.sh download small`.)

Any Whisper model on [Hugging Face](https://huggingface.co/models?search=whisper)
in the Transformers format can be the `--base-model`, including one someone else
already fine-tuned for your language.

## Sharing or downloading a fine-tuned model

**Downloading.** People publish Whisper models fine-tuned for a language, an
accent or a field. If one is in CTranslate2 format (often named
`faster-whisper-…`), voxtype downloads it directly:

```bash
./scripts/voxtype.sh download someone/faster-whisper-small-xx
```

If it is in the Transformers format, convert it: `convert.py --checkpoint` accepts
a local folder; download one with `finetune/.venv/bin/hf download someone/model --local-dir finetune/data/base`.

**Sharing yours** is optional and needs a free [Hugging Face](https://huggingface.co)
account. A model fine-tuned on your voice is safe to share in the sense that it
does not contain your recordings, but it is trained on them: share it only if you
are comfortable with that. Upload **only the `models/my-whisper` folder**, never
`finetune/data/`:

```bash
finetune/.venv/bin/hf auth login
finetune/.venv/bin/hf upload your-name/faster-whisper-my-voice models/my-whisper --repo-type model --private
```

`--private` keeps it visible only to you until you decide otherwise on the
website.

## Your recordings stay private

- Everything in `finetune/data/` (your recordings and the training checkpoints)
  stays on your computer. It is excluded from git by `.gitignore`, so it cannot
  be committed or pushed by accident.
- Training and comparing run locally. The network is used only to download the
  base model and the libraries.
- To delete everything: `rm -rf finetune/data finetune/.venv`. A converted model
  in `models/` is deleted separately.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `out of memory` during training | `--batch-size 2`, or `1`. Close other programs using the graphics card |
| `No NVIDIA or AMD GPU is usable` | Run `./finetune/setup.sh` again; on AMD check `rocminfo` lists your card |
| The recording is silent | Choose the right input in the system's sound settings; check the microphone is not muted |
| `eval_wer` does not go down | More recordings, closer to what you dictate; check that each `.wav` matches its `.txt` |
| The fine-tuned model is worse | Usually too few recordings, or too many steps for them. Record more, or try `--steps` lower |
| `models/my-whisper already exists` | Another `--name`, or add `--force` to replace it |

## Credits

Training uses Hugging Face [Transformers](https://github.com/huggingface/transformers),
[Datasets](https://github.com/huggingface/datasets) and
[Accelerate](https://github.com/huggingface/accelerate) (Apache-2.0),
[PyTorch](https://pytorch.org) (BSD-3-Clause), [jiwer](https://github.com/jitsi/jiwer)
(Apache-2.0), [librosa](https://librosa.org) (ISC) and [soundfile](https://github.com/bastibe/python-soundfile)
(BSD-3-Clause); conversion uses [CTranslate2](https://github.com/OpenNMT/CTranslate2)
(MIT). The base models are [OpenAI Whisper](https://github.com/openai/whisper) (MIT).
