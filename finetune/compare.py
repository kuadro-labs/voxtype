#!/usr/bin/env python3
"""
compare.py — Did fine-tuning help? Compare models on recordings held out from training.
Usage: .venv/bin/python finetune/compare.py MODEL_DIR [MODEL_DIR ...] [--language en]

Runs with voxtype's own environment (.venv), on the GPU, fully offline. It uses
the recordings listed in finetune/data/checkpoints/eval_files.txt (written by
train.py): the model never trained on them, so the comparison is fair. Without
that file it uses every recording, which flatters a fine-tuned model.

Prints the word error rate (WER) of each model: the share of words it got
wrong. Lower is better.
"""

import argparse
import os
import re
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("CT2_CUDA_ALLOCATOR", "cub_caching")  # ADR 0007

FT_DIR = Path(__file__).resolve().parent
DATA = FT_DIR / "data"


def words(text: str) -> list[str]:
    return re.sub(r"[^\w\s']", " ", text.lower()).split()


def edit_distance(ref: list[str], hyp: list[str]) -> int:
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return prev[-1]


def main() -> None:
    ap = argparse.ArgumentParser(description="Compare Whisper models on your held-out recordings.")
    ap.add_argument("models", nargs="+", type=Path)
    ap.add_argument("--language", default="en")
    ap.add_argument("--recordings", type=Path, default=DATA / "recordings")
    ap.add_argument("--eval-list", type=Path, default=DATA / "checkpoints" / "eval_files.txt")
    args = ap.parse_args()

    if args.eval_list.exists():
        names = [l.strip() for l in args.eval_list.read_text().splitlines() if l.strip()]
        wavs = [args.recordings / n for n in names]
        print(f"{len(wavs)} held-out recordings (from {args.eval_list.name})")
    else:
        wavs = sorted(args.recordings.glob("*.wav"))
        print(f"WARNING: no {args.eval_list}; using all {len(wavs)} recordings, "
              "including ones a fine-tuned model trained on.")
    pairs = [(w, w.with_suffix(".txt")) for w in wavs if w.exists() and w.with_suffix(".txt").exists()]
    if not pairs:
        sys.exit(f"ERROR: no NNNN.wav + NNNN.txt pairs found in {args.recordings}")

    from faster_whisper import WhisperModel
    import ctranslate2

    device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
    print(f"Device: {device}\n")
    print(f"{'model':40s} {'WER':>7s} {'exact':>9s} {'s/phrase':>9s}")
    for model_dir in args.models:
        lang = None if model_dir.name.endswith(".en") else args.language
        m = WhisperModel(str(model_dir), device=device, compute_type="default")
        errors = total = exact = 0
        t0 = time.time()
        for wav, txt in pairs:
            ref = words(txt.read_text(encoding="utf-8"))
            segs, _ = m.transcribe(str(wav), language=lang or "en", beam_size=5)
            hyp = words(" ".join(s.text for s in segs))
            errors += edit_distance(ref, hyp); total += len(ref); exact += ref == hyp
        dt = (time.time() - t0) / len(pairs)
        print(f"{str(model_dir):40s} {100 * errors / max(total, 1):6.1f}% {exact:4d}/{len(pairs):<4d} {dt:8.2f}")
        del m


if __name__ == "__main__":
    main()
