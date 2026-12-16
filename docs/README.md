# docs/ — voxtype

> Read the root [README.md](../README.md) first — it is the public overview
> (install, run, configuration).

## Terms used across these documents

Three names appear constantly below. They are separate things, and two of them
are libraries voxtype uses rather than parts of voxtype itself.

| Name | What kind of thing | What it does | Does it always run? |
|---|---|---|---|
| **RealtimeSTT** | a third-party Python library ([source](https://github.com/KoljaB/RealtimeSTT)) | Captures the microphone continuously, decides where each spoken phrase begins and ends, and hands the finished phrase to the speech model. It is the engine voxtype is built on | **Yes — on every launch, at every setting.** Without it there is no dictation |
| **faster-whisper** | a third-party Python library ([source](https://github.com/SYSTRAN/faster-whisper)) | Turns one phrase of audio into text, on the GPU. RealtimeSTT calls it; voxtype never calls it directly | Yes |
| **`diagnostics-*.log`** | a file voxtype can write | RealtimeSTT's internal debug messages — timings and state, **no transcribed text**. Requested with `voxtype 2`, off by default | No |

⚠️ **`voxtype 2` switches on a log file, not the engine.** RealtimeSTT is running
whether or not you ask for its log. The message `RealtimeSTT shutting down`, in
red when you press Ctrl+C, is the library confirming it closed cleanly — it
appears at every setting. See [privacy.md](privacy.md#the-switches).

---

Topic documents. Each one owns its subject; a fact stated here is not repeated
in the root README beyond a one-line pointer.

| Document | Owns the question | Read it when |
|---|---|---|
| [accuracy.md](accuracy.md) | "Why did it mishear me, and what do I change?" | Wrong words, fragments, or invented sentences appear in the output. **Read before proposing any model or decoder change.** |
| [../finetune/README.md](../finetune/README.md) | "How do I train a model on my own voice?" | The prompt and correction layers are exhausted and specific vocabulary is still wrong |
| [architecture.md](architecture.md) | "What are the components and how does data move between them?" | Changing structure, adding a module, or tracing a value end to end |
| [performance.md](performance.md) | "Where does the delay come from?" | It feels slow. Contains the GPU verification and the benchmark procedure |
| [development.md](development.md) | "How do I work on this repo?" | Adding a module, running the tests, adding a model, troubleshooting the venv |
| [launcher.md](launcher.md) | "How does the `voxtype` command work, and how does typing work on GNOME?" | Changing settings permanently, a desktop hotkey, or nothing gets typed on GNOME Wayland |
| [privacy.md](privacy.md) | "What does it write down, and how do I stop it?" | Turning logging on or off, erasing what exists, or checking what leaves the machine |
| [adr/](adr/) | "Why is it built this way, and what was rejected?" | Before changing a decision — the record says what was already tried |

## Documents outside this folder

| Document | Holds |
|---|---|
| [../README.md](../README.md) | What voxtype is, install, models, run, configuration, credits |
| [../install.sh](../install.sh) | The guided installer; `./install.sh --help` lists its options |
| [../CHANGELOG.md](../CHANGELOG.md) | Version history |

## File placement

- A new tunable or a new failure mode → the document that already owns that
  question; do not open a new file for it.
- A decision worth keeping ("we chose X because Y") → a numbered record in
  [adr/](adr/), immutable once accepted. The topic document says how to *use* the
  result; the record says why it was chosen and what was rejected. Do not write
  the rationale in both — that is how the two drift apart.
- Superseded documents move to `docs/_archive/` — kept for history, never cited
  as current.
