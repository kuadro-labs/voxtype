# config/ — voxtype

> Read the root [README.md](../README.md) first.

**Templates only.** The files the program actually reads live in
`~/.config/voxtype/`; these are the copy-sources, and they are the only files in
this folder that git tracks.

| Template | Copy to | Read by |
|---|---|---|
| [vocabulary.example.txt](vocabulary.example.txt) | `~/.config/voxtype/vocabulary.txt` | Whisper's `initial_prompt` — biases decoding toward your terms. Capped at 180 words |
| [corrections.example.txt](corrections.example.txt) | `~/.config/voxtype/corrections.txt` | The `misheard => intended` substitution list, applied top to bottom before typing |

```bash
mkdir -p ~/.config/voxtype
cp config/vocabulary.example.txt  ~/.config/voxtype/vocabulary.txt
cp config/corrections.example.txt ~/.config/voxtype/corrections.txt
```

Override either location with `VOXTYPE_VOCAB_FILE` / `VOXTYPE_CORRECTIONS_FILE`,
or replace the vocabulary file for one run with `VOXTYPE_INITIAL_PROMPT`.

Neither file is required — voxtype runs without both. What each one buys, and
how to decide which of the two a given error belongs to, is in
[docs/accuracy.md](../docs/accuracy.md).

## Rules for this folder

- `config/vocabulary.txt` and `config/corrections.txt` are gitignored on
  purpose: a real, personal config file must never be committed here.
- A new user-editable file gets a `*.example.txt` template here, a gitignore
  entry for its real name, and a row in the table above.
