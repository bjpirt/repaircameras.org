---
name: identify
description: Identify the next batch of `new` library rows by reading their PDFs, writing each answer into library.json (State → guessed) for review in the library app. Usage — /identify [N=60] [agents=4] [type=film-cameras] [exclude=S] [nodups] [state=guessed|later], or /identify 5h=80 7d=70 [type=…] [exclude=S] [nodups] [state=guessed|later] to keep going in batches of 10 until plan usage reaches a limit
---

# /identify — Claude identifies new rows

Everything happens through `process_library.py identify`, which keeps the rules
(what may be written, State → guessed, re-deriving Title etc.) in code.

## Arguments: one batch, or until a usage limit

- **One batch** — `/identify [N=60] [agents=4]`: `N` rows, `agents` in parallel
  (max 4). Do steps 1–3 once.
- **Until a usage limit** — `/identify 5h=80`, `/identify 7d=70`, or both:
  percentages of the plan's 5-hour and 7-day limits. Work in **batches of 10
  rows** (2 agents of 5), repeating steps 1–2 until a stop condition below, then
  do step 3 once for the whole run. `N`/`agents` don't apply in this mode.
- **Skip some files** — add `exclude=S` to either mode: pass `--exclude S` to every
  `--list`, which leaves out rows whose *filename* contains `S` (case ignored), e.g.
  `exclude=Oleson` to leave Rick Oleson's notes for later.
- **Skip suspected duplicates** — add `nodups` to either mode: pass `--no-duplicates`
  to every `--list`, leaving out rows with a DuplicateOf (they may be set aside rather
  than needing reading).
- **Only one product type** — add `type=film-cameras` (or any other product type:
  `lenses`, `shutters`, `flashes`, …) to either mode: pass `--product-type <type>` to every
  `--list`. It matches the type of the row's current first product, so it only finds rows
  that already have one (from `scan` or `/quick-identify`); agents still correct it as
  usual — a "lens" that turns out to be a camera gets the camera's id or proposal in
  `Products`. When the filtered list comes back `[]`, that type has no `new` rows left: stop.
- **Identify guessed rows again** — add `state=guessed` to either mode: pass
  `--state guessed` to `--list`. Re-identified rows stay `guessed`, so "the next N"
  would return the same rows every time: take the **whole list once**
  (`--list 100000 --state guessed …`) and work through it in slices of N (or of 10 in
  limit mode), stopping when the list is used up. Tell the agents the current values
  came from an earlier identification, to be checked against the document and
  overwritten where wrong.
- **Identify rows you parked** — add `state=later` to either mode: pass `--state later`
  to `--list`. Each row identified becomes `guessed`, so the next N would work, but
  take the whole list once as for `state=guessed`. Many have values and a `claude:`
  note from an earlier identification: tell the agents to check them against the
  document and overwrite where wrong. Other Notes segments (`TODO: …`, `dup: …`) are
  the user's and are kept.

### The usage check (limit mode only)

Before **every** batch, the first included:

```sh
python3 ~/.claude/skills/usage-check/check_usage.py --max-5h <5h> --max-7d <7d> --max-age 30
```

passing only the limits the user gave. Then:

- exit 0 — under every limit: run the batch.
- exit 1 — at or over a limit: **stop**. Don't start another batch.
- exit 2 — no reading, or it's over 30 minutes old: **stop**. The usage is
  unknown, not low. Say the user needs a terminal `claude` session active for
  the status line to refresh it (see the `usage-check` skill).
- If the script itself is missing, stop and say so — never run limit mode blind.

Also stop when `--list` returns `[]` (no `new` rows left).

After each batch, print one line: batch number, rows written, and the 5h/7d
figures from the check. Stop by just ending the loop — the current batch always
finishes, since each agent's rows are saved as it goes.

## 1. Get the work and the brief

Run from `importer/` (`cd importer` from the repo root), writing into this session's scratchpad (not the repo):

```sh
uv run python process_library.py identify --list N > <scratchpad>/identify-batch.json
uv run python process_library.py identify --brief  > <scratchpad>/identify-brief.md
```

(In limit mode `N` is 10, and the brief only needs writing once per run.)

`--list` takes one library backup before the batch. If it returns `[]`, there are
no `new` rows left: say so and stop.

## 2. Fan out

Split the batch into slices of about 15 rows (5 in limit mode), then spawn the
agents (at most `agents`; 2 in limit mode) **in a single message** so they run in
parallel. Use the `general-purpose` type. Give each agent this prompt, with its
slice inlined:

> You are identifying camera-repair PDFs for a library. Read the brief at
> `<scratchpad>/identify-brief.md` first and follow it exactly. Work from the
> `importer/` folder. Render page images into `<scratchpad>/identify-img/`.
> Your rows (FileID, path, values identified from the filename):
> `<the slice as JSON>`
> For each row, in order: read the document, then **immediately** run the
> `identify <FileID> --set …` command from the brief before moving on, so your
> progress is saved. Never edit library.json or any repo file directly. When done,
> reply with one line per row: FileID, the Products you wrote, and the note (if any).

## 3. Report

When every agent has finished (in limit mode, once, after the last batch):

- Count how many of the batch are now `guessed`:
  `uv run python -c "import process_library as pl; print(sum(r['State']=='guessed' for r in pl.load_library()))"`
  and name any batch row still `new` (an agent failed on it — it will be picked up
  by the next run).
- List the rows whose note says `suggests out-of-scope`, `suggests error` or `unsure`, since those need the
  closest look.
- In limit mode, say why it stopped (which limit, stale reading, or no rows left),
  how many batches ran, and the last 5h/7d figures.
- Point the user at `uv run python -m library_app` (filter State = guessed) to review
  and confirm. In one-batch mode, remind them `/usage-check` shows usage for sizing
  the next one.
