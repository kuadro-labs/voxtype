#!/usr/bin/env python3
"""
convert.py — Turn a fine-tuned checkpoint into a model folder voxtype can use.
Usage: finetune/.venv/bin/python finetune/convert.py [--name NAME] [--checkpoint DIR]

Input:  finetune/data/checkpoints/final/   (made by train.py)
Output: models/NAME/   (CTranslate2 format, float16; default NAME: my-whisper)

The folder gets every file voxtype needs to run fully offline, tokenizer.json
included. Then: ./scripts/voxtype.sh models/NAME debug
"""

import argparse
import shutil
import sys
from pathlib import Path

FT_DIR = Path(__file__).resolve().parent
REPO_ROOT = FT_DIR.parent
DEFAULT_CHECKPOINT = FT_DIR / "data" / "checkpoints" / "final"
REQUIRED = ["config.json", "model.bin", "tokenizer.json"]


def main() -> None:
    ap = argparse.ArgumentParser(description="Convert a fine-tuned Whisper checkpoint for voxtype.")
    ap.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    ap.add_argument("--name", default="my-whisper", help="model folder name under models/ (default: my-whisper)")
    ap.add_argument("--quantization", default="float16",
                    help="float16 (default, best on GPU), int8_float16 (smaller), float32")
    ap.add_argument("--force", action="store_true", help="overwrite an existing models/NAME")
    args = ap.parse_args()

    ckpt = args.checkpoint.resolve()
    if not (ckpt / "config.json").exists():
        sys.exit(f"ERROR: no checkpoint in {ckpt}. Run train.py first, or pass --checkpoint.")
    out = REPO_ROOT / "models" / args.name
    if out.exists() and not args.force:
        sys.exit(f"ERROR: {out} already exists. Choose another --name, or add --force to replace it.")

    from ctranslate2.converters import TransformersConverter
    from transformers import WhisperTokenizerFast

    # The checkpoint may hold only the "slow" tokenizer files. faster-whisper
    # needs tokenizer.json, or it would download one at run time — so write it.
    if not (ckpt / "tokenizer.json").exists():
        print("Writing tokenizer.json into the checkpoint…")
        WhisperTokenizerFast.from_pretrained(str(ckpt)).save_pretrained(str(ckpt))

    copy = [f for f in ("tokenizer.json", "preprocessor_config.json") if (ckpt / f).exists()]
    print(f"Converting {ckpt} -> {out} ({args.quantization})…")
    TransformersConverter(str(ckpt), copy_files=copy).convert(
        str(out), quantization=args.quantization, force=args.force)

    missing = [f for f in REQUIRED if not (out / f).exists()]
    if not any((out / v).exists() for v in ("vocabulary.json", "vocabulary.txt")):
        missing.append("vocabulary.json")
    if missing:
        shutil.rmtree(out, ignore_errors=True)
        sys.exit(f"ERROR: conversion incomplete, missing {missing}; nothing was kept.")

    rel = out.relative_to(REPO_ROOT)
    print(f"\n✓ {rel} is ready.")
    print("  Try it without typing:  ./scripts/voxtype.sh", rel, "debug")
    print("  Compare it with the stock model on recordings it never trained on:")
    print(f"    .venv/bin/python finetune/compare.py models/small.en {rel}")
    print(f"  Use it every day: change the model folder in ~/.local/bin/voxtype to {rel}")


if __name__ == "__main__":
    main()
