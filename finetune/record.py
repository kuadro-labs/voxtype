#!/usr/bin/env python3
"""
record.py — Record your voice reading sentences, for fine-tuning Whisper.
Usage: finetune/.venv/bin/python finetune/record.py [--sentences FILE]

Controls:
  Enter        → start recording
  Enter again  → stop and save
  s            → skip sentence
  q            → quit (run again later to continue where you stopped)
  r            → re-record last sentence

Output: finetune/data/recordings/  (stays on your computer; never committed)
  - 0001.wav   (16kHz mono)
  - 0001.txt   (transcript)
"""

import argparse
import os
import sys
import wave
import threading
import time

FINETUNE_DIR = os.path.dirname(os.path.abspath(__file__))
SENTENCES_FILE = os.path.join(FINETUNE_DIR, "sentences", "en.txt")
RECORDINGS_DIR = os.path.join(FINETUNE_DIR, "data", "recordings")
SAMPLE_RATE = 16000
CHANNELS = 1

try:
    import pyaudio
except ImportError:
    print("ERROR: pyaudio is missing. Run finetune/setup.sh first, then use")
    print("  finetune/.venv/bin/python finetune/record.py")
    sys.exit(1)


def load_sentences(path: str) -> list[str]:
    sentences = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                sentences.append(line)
    return sentences


def find_start_index(recordings_dir: str) -> int:
    """Resume from where we left off."""
    if not os.path.exists(recordings_dir):
        return 0
    existing = [f for f in os.listdir(recordings_dir) if f.endswith(".wav")]
    if not existing:
        return 0
    nums = [int(f.replace(".wav", "")) for f in existing if f.replace(".wav", "").isdigit()]
    return max(nums) if nums else 0


def save_wav(path: str, audio_data: list, sample_rate: int) -> None:
    with wave.open(path, "w") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"".join(audio_data))


def record_pyaudio() -> list:
    """Record until Enter is pressed. Returns audio chunks."""
    pa = pyaudio.PyAudio()
    stream = pa.open(format=pyaudio.paInt16, channels=CHANNELS,
                     rate=SAMPLE_RATE, input=True, frames_per_buffer=1024)
    chunks = []
    stop_flag = threading.Event()

    def record_loop():
        while not stop_flag.is_set():
            chunks.append(stream.read(1024, exception_on_overflow=False))

    t = threading.Thread(target=record_loop, daemon=True)
    t.start()
    input()  # wait for Enter to stop
    stop_flag.set()
    t.join()
    stream.stop_stream()
    stream.close()
    pa.terminate()
    return chunks


def main():
    ap = argparse.ArgumentParser(description="Record sentences for fine-tuning.")
    ap.add_argument("--sentences", default=SENTENCES_FILE,
                    help="text file, one sentence per line (default: sentences/en.txt)")
    ap.add_argument("--output", default=RECORDINGS_DIR)
    args = ap.parse_args()
    recordings_dir = args.output

    os.makedirs(recordings_dir, exist_ok=True)
    sentences = load_sentences(args.sentences)
    start_idx = find_start_index(recordings_dir)

    total = len(sentences)
    idx = start_idx  # sentence index
    rec_num = start_idx + 1  # file number (1-based)

    print(f"\n{'='*60}")
    print(f"  Whisper Voice Recording Tool")
    print(f"{'='*60}")
    print(f"  Sentences: {total}  |  Already recorded: {start_idx}")
    print(f"  Output: {recordings_dir}")
    print(f"{'='*60}")
    print(f"  Enter = start/stop recording")
    print(f"  s     = skip   |  r = re-record   |  q = quit")
    print(f"{'='*60}\n")

    while idx < total:
        sentence = sentences[idx]
        wav_path = os.path.join(recordings_dir, f"{rec_num:04d}.wav")
        txt_path = os.path.join(recordings_dir, f"{rec_num:04d}.txt")

        print(f"\n[{rec_num}/{total}]  {sentence}")
        print(f"  Press Enter to record...", end=" ", flush=True)

        cmd = input().strip().lower()

        if cmd == "q":
            print(f"\nSaved {rec_num - 1} recordings. Bye!")
            break
        elif cmd == "s":
            print(f"  Skipped.")
            idx += 1
            continue
        elif cmd == "r" and rec_num > 1:
            rec_num -= 1
            idx -= 1
            wav_path = os.path.join(recordings_dir, f"{rec_num:04d}.wav")
            txt_path = os.path.join(recordings_dir, f"{rec_num:04d}.txt")
            sentence = sentences[idx]
            print(f"  Re-recording: {sentence}")
            print(f"  Press Enter to record...", end=" ", flush=True)
            input()

        # Recording
        print(f"\n  🔴 RECORDING — speak now — press Enter to stop")
        start_time = time.time()

        chunks = record_pyaudio()

        duration = time.time() - start_time
        print(f"  Saved ({duration:.1f}s) → {os.path.basename(wav_path)}")

        save_wav(wav_path, chunks, SAMPLE_RATE)
        with open(txt_path, "w", encoding="utf-8") as f:
            f.write(sentence)

        idx += 1
        rec_num += 1

    done = rec_num - 1
    print(f"\n{'='*60}")
    print(f"  Done! {done} recordings saved in {recordings_dir}")
    print(f"  Total duration estimate: ~{done * 5 // 60}–{done * 8 // 60} minutes")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    main()
