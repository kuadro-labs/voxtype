#!/usr/bin/env python3
"""
train.py — Fine-tune a Whisper model on your own recorded voice.
Usage: finetune/.venv/bin/python finetune/train.py [options]

Run finetune/setup.sh once first; it creates finetune/.venv with a GPU build
of PyTorch for your card (NVIDIA or AMD). See finetune/README.md.

Input:  finetune/data/recordings/  (NNNN.wav + NNNN.txt, made with record.py)
Output: finetune/data/checkpoints/final/  (Hugging Face format)
Next:   finetune/.venv/bin/python finetune/convert.py
"""

import argparse
import math
import os
import shutil
import sys
import torch
import jiwer
import numpy as np
import soundfile as sf
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Union

from datasets import Dataset
from transformers import (
    WhisperFeatureExtractor,
    WhisperTokenizer,
    WhisperProcessor,
    WhisperForConditionalGeneration,
    Seq2SeqTrainingArguments,
    Seq2SeqTrainer,
)

# ─── Config ───────────────────────────────────────────────────────────────────

DATA_DIR        = Path(__file__).parent / "data"
RECORDINGS_DIR  = DATA_DIR / "recordings"
CHECKPOINT_DIR  = DATA_DIR / "checkpoints"
SAMPLE_RATE     = 16000

# Training hyperparameters — measured on 358 recordings of one voice.
# The number of steps is chosen from the dataset size (about 5 passes over the
# training set), unless --steps is given.
TRAIN_BATCH_SIZE    = 4
EVAL_BATCH_SIZE     = 4
LEARNING_RATE       = 1e-5
GRADIENT_ACCUMULATION = 2      # effective batch = 8
EPOCHS_TARGET       = 5
MIN_STEPS, MAX_STEPS_AUTO = 100, 2000

# Graphics memory below which training a `small` model may run out (fp16,
# batch 4, gradient checkpointing). A warning, not a stop: lower --batch-size.
MIN_GPU_VRAM_GB     = 8


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Fine-tune Whisper on your own recordings.")
    p.add_argument("--base-model", default="openai/whisper-small.en",
                   help="Hugging Face model to start from (default: openai/whisper-small.en). "
                        "For another language use a multilingual one, e.g. openai/whisper-small")
    p.add_argument("--language", default="en",
                   help="language code of your recordings, e.g. en, it, de (default: en). "
                        "Ignored by English-only .en models")
    p.add_argument("--recordings", type=Path, default=RECORDINGS_DIR)
    p.add_argument("--output", type=Path, default=CHECKPOINT_DIR)
    p.add_argument("--steps", type=int, default=0, help="training steps (default: from dataset size)")
    p.add_argument("--batch-size", type=int, default=TRAIN_BATCH_SIZE,
                   help=f"lower it (2 or 1) if the GPU runs out of memory (default: {TRAIN_BATCH_SIZE})")
    p.add_argument("--gpu", type=int, default=int(os.environ.get("FINETUNE_GPU_INDEX", "0")),
                   help="which GPU, counted from 0 (default: 0, or $FINETUNE_GPU_INDEX)")
    return p.parse_args()

# ─── Dataset Loading ──────────────────────────────────────────────────────────

def load_recordings(recordings_dir: Path, feature_extractor, tokenizer) -> Dataset:
    wav_files = sorted(recordings_dir.glob("*.wav"))
    if not wav_files:
        print(f"ERROR: No .wav files found in {recordings_dir}")
        print("Run 'finetune/.venv/bin/python finetune/record.py' first.")
        sys.exit(1)

    examples = []
    skipped = 0
    for wav_path in wav_files:
        txt_path = wav_path.with_suffix(".txt")
        if not txt_path.exists():
            skipped += 1
            continue
        transcript = txt_path.read_text().strip()
        if not transcript:
            skipped += 1
            continue
        examples.append({"audio": str(wav_path), "sentence": transcript})

    print(f"Loaded {len(examples)} recordings ({skipped} skipped).")
    if len(examples) < 50:
        print("WARNING: Very few recordings. Fine-tuning may overfit. Aim for 150 or more.")

    # Preprocess inline — avoids datasets.map() subprocess/pickle deadlock
    processed = []
    for i, ex in enumerate(examples):
        array, sr = sf.read(ex["audio"], dtype="float32", always_2d=False)
        if sr != SAMPLE_RATE:
            import librosa
            array = librosa.resample(array, orig_sr=sr, target_sr=SAMPLE_RATE)
        input_features = feature_extractor(array, sampling_rate=SAMPLE_RATE).input_features[0]
        labels = tokenizer(ex["sentence"]).input_ids
        processed.append({"input_features": input_features, "labels": labels,
                          "file": Path(ex["audio"]).name})
        if (i + 1) % 20 == 0:
            print(f"  Preprocessed {i + 1}/{len(examples)}...")

    ds = Dataset.from_list(processed)
    return ds


# ─── Data Collator ────────────────────────────────────────────────────────────

@dataclass
class DataCollatorSpeechSeq2SeqWithPadding:
    processor: Any
    decoder_start_token_id: int

    def __call__(self, features: List[Dict[str, Union[List[int], torch.Tensor]]]) -> Dict[str, torch.Tensor]:
        input_features = [{"input_features": f["input_features"]} for f in features]
        batch = self.processor.feature_extractor.pad(input_features, return_tensors="pt")

        label_features = [{"input_ids": f["labels"]} for f in features]
        labels_batch = self.processor.tokenizer.pad(label_features, return_tensors="pt")
        labels = labels_batch["input_ids"].masked_fill(
            labels_batch.attention_mask.ne(1), -100
        )
        # Trim decoder_start_token_id prepended by tokenizer
        if (labels[:, 0] == self.decoder_start_token_id).all().cpu().item():
            labels = labels[:, 1:]

        batch["labels"] = labels
        return batch


# ─── Metrics ─────────────────────────────────────────────────────────────────

def make_compute_metrics(processor):
    def compute_metrics(pred):
        pred_ids = pred.predictions
        label_ids = pred.label_ids
        label_ids[label_ids == -100] = processor.tokenizer.pad_token_id
        pred_str = processor.tokenizer.batch_decode(pred_ids, skip_special_tokens=True)
        label_str = processor.tokenizer.batch_decode(label_ids, skip_special_tokens=True)
        wer = 100 * jiwer.wer(label_str, pred_str)
        return {"wer": wer}
    return compute_metrics


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    args = parse_args()
    english_only = args.base_model.endswith(".en")
    print(f"\n{'='*60}")
    print(f"  Whisper Fine-Tuning")
    print(f"  Base model : {args.base_model}")
    print(f"  Language   : {'en (English-only model)' if english_only else args.language}")
    print(f"  Output     : {args.output}")
    print(f"{'='*60}\n")

    # GPU check (AMD ROCm appears through the torch.cuda API too)
    if not torch.cuda.is_available():
        print("ERROR: No NVIDIA or AMD GPU is usable from this environment. Training on the CPU")
        print("would take many hours, so it is not started. Run finetune/setup.sh again.")
        sys.exit(1)

    if torch.cuda.device_count() <= args.gpu:
        print(f"ERROR: --gpu {args.gpu} is out of range. Available GPUs: {torch.cuda.device_count()}")
        sys.exit(1)

    torch.cuda.set_device(args.gpu)
    device_name = torch.cuda.get_device_name(args.gpu)
    vram = torch.cuda.get_device_properties(args.gpu).total_memory / 1e9
    print(f"GPU[{args.gpu}]: {device_name} ({vram:.1f} GB)")
    for i in range(torch.cuda.device_count()):
        if i != args.gpu:
            print(f"  (also available: --gpu {i} = {torch.cuda.get_device_name(i)})")

    if vram < MIN_GPU_VRAM_GB:
        print(f"WARNING: {vram:.1f} GB of graphics memory is little for training. If it stops with")
        print("'out of memory', run again with --batch-size 2 (or 1).")

    # Load model components first — needed for preprocessing
    print(f"\nLoading {args.base_model} (downloaded once from Hugging Face)...")
    feature_extractor = WhisperFeatureExtractor.from_pretrained(args.base_model)
    tokenizer = WhisperTokenizer.from_pretrained(args.base_model)
    processor = WhisperProcessor.from_pretrained(args.base_model)
    model = WhisperForConditionalGeneration.from_pretrained(args.base_model)

    if english_only:
        # English-only models take no language/task tokens
        model.generation_config.forced_decoder_ids = None
    else:
        # Multilingual: every label starts with the language and task tokens
        tokenizer.set_prefix_tokens(language=args.language, task="transcribe")
        processor.tokenizer.set_prefix_tokens(language=args.language, task="transcribe")
        model.generation_config.language = args.language
        model.generation_config.task = "transcribe"
        model.generation_config.forced_decoder_ids = None

    # Load dataset (preprocessing happens inline, no subprocess)
    print("Loading recordings and preprocessing...")
    dataset = load_recordings(args.recordings, feature_extractor, tokenizer)

    # Train/eval split (90/10). The held-out files are listed so that
    # compare.py can test on recordings the model never trained on.
    split = dataset.train_test_split(test_size=0.1, seed=42)
    train_ds = split["train"].remove_columns("file")
    eval_ds  = split["test"]
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "eval_files.txt").write_text("\n".join(sorted(eval_ds["file"])) + "\n")
    eval_ds = eval_ds.remove_columns("file")
    print(f"Train: {len(train_ds)}  Eval: {len(eval_ds)}")

    effective_batch = args.batch_size * GRADIENT_ACCUMULATION
    steps = args.steps or min(MAX_STEPS_AUTO, max(MIN_STEPS,
                              math.ceil(len(train_ds) * EPOCHS_TARGET / effective_batch)))
    eval_steps = max(10, steps // 4)
    print(f"Steps: {steps} (evaluation every {eval_steps})")

    data_collator = DataCollatorSpeechSeq2SeqWithPadding(
        processor=processor,
        decoder_start_token_id=model.config.decoder_start_token_id,
    )

    compute_metrics = make_compute_metrics(processor)

    # Training args
    training_args = Seq2SeqTrainingArguments(
        output_dir=str(args.output),
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=EVAL_BATCH_SIZE,
        gradient_accumulation_steps=GRADIENT_ACCUMULATION,
        learning_rate=LEARNING_RATE,
        warmup_steps=max(1, steps // 10),
        max_steps=steps,
        gradient_checkpointing=True,
        fp16=True,
        eval_strategy="steps",
        eval_steps=eval_steps,
        save_steps=eval_steps,
        save_total_limit=3,
        load_best_model_at_end=True,
        metric_for_best_model="wer",
        greater_is_better=False,
        predict_with_generate=True,
        generation_max_length=225,
        logging_steps=max(1, eval_steps // 2),
        report_to=["none"],       # disable wandb/tensorboard
        push_to_hub=False,
    )

    trainer = Seq2SeqTrainer(
        args=training_args,
        model=model,
        train_dataset=train_ds,
        eval_dataset=eval_ds,
        data_collator=data_collator,
        compute_metrics=compute_metrics,
        processing_class=processor.feature_extractor,
    )

    print("\nStarting training...")
    trainer.train()

    # Save final model
    final_dir = args.output / "final"
    trainer.save_model(str(final_dir))
    processor.save_pretrained(str(final_dir))
    # The intermediate checkpoints (about 3 GB each, optimizer state included)
    # only serve to resume an interrupted run; the final model is all convert.py needs.
    for ckpt in args.output.glob("checkpoint-*"):
        shutil.rmtree(ckpt, ignore_errors=True)
    print(f"\nFine-tuned model saved to: {final_dir}")
    print("\nNext step: convert it for voxtype")
    print("  finetune/.venv/bin/python finetune/convert.py")


if __name__ == "__main__":
    main()
