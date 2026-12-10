---
name: quick-identify
description: First-pass identify every `new` library row from its filename and folder alone (no PDF reading) — its Products (ids, or proposals for products with no record), DocType and whatever else the name supports — leaving the rows `new` for /identify and review. Usage — /quick-identify [only=S] [agents=4] [scan=no]
---

# /quick-identify — fill `new` rows from their filenames

Cheap first identification for a big import: Claude reads only each row's path
(`Nikon/Nikon Afs VR70 300F45G - repair manual.pdf`), never the PDF, and writes
what the name supports. Rows **stay `new`**, so `/identify` still reads every
document later; each answer is marked `claude: from filename …` in Notes, which is
also how a re-run skips rows already done.

Everything goes through `process_library.py identify --quick`, which keeps the
rules in code: only `new` rows, a blank never clears a cell, Title etc. re-derived.

## Arguments

- `only=S` — only rows whose RawPath contains `S` (e.g. `only=swiss-files`).
- `agents=N` — parallel agents for a large run (default 4, max 6).
- `scan=no` — skip step 1 (the files already have rows).

## 1. Make sure the files have rows

Unless `scan=no`: files added to `raw-files/` since the last scan have no rows yet.
From `importer/` (`cd importer` from the repo root), back up, then scan:

```sh
cp library.json "library-backups/$(date +%Y-%m-%d-%H%M%S)-scan-before-quick-identify.json"
uv run python process_library.py scan
```

The first scan of a big folder fingerprints every new file and can take a long
while: run it in the background and wait for it to finish. It's cached and
resumable, so an interrupted scan just carries on next time.

## 2. Get the work and the brief

Still from `importer/`, into this session's scratchpad (not the repo):

```sh
uv run python process_library.py identify --list 100000 --quick [--only S] > <scratchpad>/quick-batch.json
uv run python process_library.py identify --brief --quick > <scratchpad>/quick-brief.md
```

`--list` takes one library backup. `[]` means every `new` row has a filename
answer already: say so and stop.

## 3. Answer

- **Up to ~100 rows**: do it yourself. Read the brief, write the answers file(s)
  and apply them as the brief says.
- **More**: split `quick-batch.json` into `agents` slice files in the scratchpad
  (`quick-slice-1.json` …), in RawPath order so each agent gets whole folders.
  Spawn the agents **in a single message**: `general-purpose` type, `model:
  "sonnet"` (it's name parsing, not document reading). Prompt:

  > You are identifying camera-repair PDFs from their filenames alone, as a first pass.
  > Read the brief at `<scratchpad>/quick-brief.md` first and follow it exactly —
  > don't open the PDFs. Work from the `importer/` folder. Your rows are in
  > `<scratchpad>/quick-slice-K.json` (FileID, RawPath, current values). Work
  > through them in chunks of 50: write each chunk's answers to
  > `<scratchpad>/quick-answers-K-<chunk>.json` and apply it with
  > `uv run python process_library.py identify --quick --answers <that file>`
  > before starting the next, so progress is saved. Answer every row (an empty
  > `"set": {}` is fine). Never edit library.json or any repo file directly.
  > When done, reply with: rows answered, rows skipped, and any filename
  > conventions you were unsure about.

A row an agent misses is simply listed again by the next run.

## 4. Report

- How many rows have a filename answer now, and how many `new` rows still don't:
  `uv run python process_library.py identify --list 100000 --quick [--only S]`
  should print `[]` (it takes no backup when there's nothing to do).
- Rows the answers flagged `suggests out-of-scope` or with an empty answer —
  a quick count of blank DocTypes and Products is enough (a make with no product goes in the note, `make: Contax`).
- Conventions the agents were unsure about, worth a decision before `/identify`.
- Next steps: review in `uv run python -m library_app` (filter State = new), or
  `/identify` to have the PDFs read.
