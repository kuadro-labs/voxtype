# tests/ — voxtype

> Read the root [README.md](../README.md) first.

```bash
python -m unittest discover -s tests -v
```

The suite is pure Python and needs **no venv, GPU, model or microphone** — it
runs on the system interpreter. Keeping it that way is the reason
`src/postprocess.py` has no side effects.

| File | Covers |
|---|---|
| [test_postprocess.py](test_postprocess.py) | The text pipeline in `src/postprocess.py` — dedup, corrections, punctuation, continuation casing |
| [test_stream_text.py](test_stream_text.py) | Delta computation in `src/stream_text.py` |

## Rules for this folder

- **Only pure modules are tested here.** Anything touching audio, the GPU or the
  typing backends is verified by hand in `./scripts/voxtype.sh debug`, which
  transcribes and logs without typing.
- **The post-processing order is part of the contract** and these tests encode
  it. If a change to `postprocess.py` requires editing an existing assertion,
  that is a behaviour change — say so explicitly rather than adjusting the test.
- New pure module → a matching `test_<module>.py` in the same run.
