# docs/adr/ — voxtype

> Read [docs/README.md](../README.md) first.

**Architecture Decision Records** — one file per durable decision: what was
decided, why, and what was rejected. Immutable once accepted; this is the
project's memory of *why* it looks the way it does. (ADR = Architecture Decision
Record — [Fowler](https://martinfowler.com/bliki/ArchitectureDecisionRecord.html),
[adr.github.io](https://adr.github.io/).)

This folder answers one question: *what did we decide, and why?* How to **use**
the resulting behaviour belongs in the topic documents — an ADR is not a guide.

## Records

| # | Decision | Status |
|---|---|---|
| [0001](0001-logging-model.md) | Which log files are written, where they live, and how they are switched off | **superseded by 0004** |
| [0002](0002-typing-via-stdin.md) | Typing backends receive text on standard input, never as a command-line argument | accepted |
| [0003](0003-vad-filter-default.md) | `VOXTYPE_WHISPER_VAD_FILTER=1` is the recommended setting for suppressing invented sentences | accepted |
| [0004](0004-logging-off-by-default.md) | Logging is off by default and selected by a bare digit argument | accepted |
| [0005](0005-wayland-typing-order-and-ydotool-stdin.md) | On Wayland, try ydotool before xdotool; ydotool receives text on standard input | accepted |
| [0006](0006-ydotool-layout-translation.md) | Translate characters for the active keyboard layout before ydotool types them | accepted |
| [0007](0007-amd-rocm-support.md) | AMD GPUs: ROCm CTranslate2 with CPU-only PyTorch, GPU detection through CTranslate2, `cub_caching` allocator | accepted |

## Conventions

- **One decision per file**, numbered `NNNN-short-title.md` — a stable short ID
  (ADR-0002) for cross-referencing from code and other documents. Start from
  [0000-template.md](0000-template.md).
- **Required sections:** Status, Context, Decision, Alternatives considered,
  Consequences.
- **Immutable once accepted.** Do not rewrite an accepted record when things
  change — write a new ADR that supersedes it, set the old one's status to
  `superseded by NNNN-…`, and add a one-line pointer at its top.
- **Superseded records** move to `_archive/` — kept for history, never cited as
  current.
