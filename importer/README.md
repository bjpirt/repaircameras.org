# Camera-manual import pipeline

Ingests raw camera-repair PDFs from `raw-files/` (at the repaircameras.org repo root,
beside this `importer/` folder, gitignored), tracks them in `library.json`, and
compresses/tags/publishes them to the Internet Archive and repaircameras.org.

**`library.json` is the source of truth, not the filesystem.** Every file is keyed by
`FileID` (a short SHA-256 of the raw bytes), so rows survive renames and moves. Browse and
edit it in the **library app** (`uv run python -m library_app`), not by hand; `git diff
library.json` shows exactly which fields any run changed. (It replaced `library.xlsx` —
see CLAUDE.md for why.)

See [CLAUDE.md](CLAUDE.md) for the design notes, column meanings and known limitations.

## Setup

Dependencies are managed with [uv](https://docs.astral.sh/uv/). One command creates the
venv (`.venv/`) and installs everything pinned in `uv.lock`:

```sh
uv sync
```

There's one system dependency, needed only for the perceptual-fingerprint (dedup) pass —
poppler, which provides `pdftoppm` and `pdfinfo`:

```sh
brew install poppler
```

Without it, `scan` still works; it just skips fingerprinting.

**Compression** needs [pdfCompress](file:///Users/bjpirt/Documents/personal/projects/pdfCompress)
and the tools it drives. It's a separate project with its own venv, so it isn't in
`uv.lock`; `process` finds its binary via `$PDFCOMPRESS`, then `PATH`, then that checkout's
`venv/bin/pdfcompress`.

```sh
brew install ghostscript qpdf poppler jbig2enc coherentpdf
```

Rows with nothing staged need it — without it, `process` still handles the rest, and
tells you to pass `--no-compress` for those.

## Running

Prefix everything with `uv run` — no need to activate the venv:

```sh
uv run python process_library.py <subcommand>
```

The `State` column drives the phases:

```
new → guessed → ready → uploaded → archived → processed
```

Claude moves rows to `guessed` (`/identify`); you check them in the library app and confirm
them to `ready`; from there **`process` does the rest**, one step per state:

| State       | Means                                                | What moves it on                                                                         |
| ----------- | ---------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| `ready`     | confirmed, waiting to go up                          | `process` compresses, tags and uploads it → `uploaded`                                   |
| `uploaded`  | IA has the file (`ArchiveId`)                        | IA indexes it and generates the thumbnail; the next `process` sees that → `archived`     |
| `archived`  | IA has the thumbnail                                 | the next `process` links it on the site → `processed`                                    |
| `processed` | the site points at the IA copy                       | nothing — the published ledger                                                           |
| `corrected` | one of those three, edited in the app since          | the next `process` sends the changes to IA (and the site) and returns it to where it was |
| `withdrawn` | on IA, but a better copy has replaced it on the site | nothing — the app's **Restore** puts it back (see "Withdrawing a published document")    |

`uploaded`, `archived` and `processed` are read-only in the app, and only `process` sets
them. To change one's metadata, **Reopen** it and save — that makes it `corrected` (see
"Changing metadata after upload").

`later` (the app's **Later** button) parks a row to come back to: it stays live — edits
still re-derive its Title etc. — but `/identify` skips it unless asked (`state=later`, which
makes each row it reads `guessed`); filter State = later to find them again. `error`, `out-of-scope`, `duplicate` and `multifile` are sidings — no command
picks those rows up. `out-of-scope` is for a file that's fine but isn't a repair document
(an owner's manual, a brochure, a price list); `error` is for something wrong with the
file itself.

| Command                                           | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `uv run python process_library.py scan`           | **Run 1.** Add a row for every new PDF anywhere under `raw-files/`, identify the key columns from the filename, and derive Category / Author / Description / Keywords / OutputPath from them. State = `new`. Also prunes rows for deleted files and flags content-duplicates. Safe to re-run. (`process` runs it too, unless `--no-scan`; the app's **Scan for new files** button runs it on its own, with `--backup --status-lines`.) `--backup` backs `library.json` up first, as `process` does. `--settle-duplicates` also sets aside _certain_ duplicates (see "How sure a duplicate is"); `--dry-run` writes nothing, so `scan --settle-duplicates --dry-run` lists what it would set aside; `--prefer FOLDER` keeps that folder's copies. |
| `/identify [N]` (Claude Code)                     | Claude reads the next N `new` PDFs and writes Products, DocType etc. into each row, setting `State = guessed`. `/identify 5h=80 7d=70` instead runs batches of 10 until plan usage reaches either limit; add `type=film-cameras` (any product type) to either form to work on one product type, `exclude=S` to skip files whose name contains `S`, `nodups` to skip rows with a suspected duplicate, and `state=guessed` to identify `guessed` rows again (or `state=later` for rows you parked, which become `guessed`). See "Identify with Claude, then review" below.                                                                                                                                                                         |
| `/quick-identify [only=S]` (Claude Code)          | Claude fills every `new` row's Products, DocType etc. from its **filename and folder only** (no PDF reading), leaving it `new` and noting `claude: from filename` in Notes. Cheap first pass over a big import; scans first unless `scan=no`. See "Quick first pass from filenames" below.                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `uv run python -m library_app`                    | The library app: a searchable table of every record, an edit page with the PDF beside its fields (Confirm moves a row to `ready`), a **Scan for new files** button that runs `scan`, and a **Process files** button that runs `process --no-scan`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `/identify-products [N]` (Claude Code)            | Claude looks up products missing a style, film, lens mount, focal length or aperture and fills them in. `type=lenses`, `only=nikon/` narrow it; `unsure` goes back to those it couldn't settle. See "Filling in products' details" below.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `uv run python process_library.py identify …`     | What `/identify` drives: `--list N [--only S] [--exclude S] [--no-duplicates] [--product-type T] [--state guessed                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | later]` (`--exclude`matches the filename;`--no-duplicates`skips rows with a DuplicateOf;`--state guessed`lists guessed rows to identify again,`--state later`the rows you parked),`--brief`, `<FileID> --set Col=Val …`to write one row,`--answers FILE`to write many in one save,`--answers FILE --text [--dry-run] [--rename]`to rewrite titles and descriptions on rows in any state, and`--text --prepare DIR`to prepare a run of that rewriting for agents (see "Rewriting titles and descriptions").`--quick`(what`/quick-identify`drives) makes each filename-only: names-only list, a brief that says not to open the PDFs, and answers that leave rows`new`. `--products`(what`/identify-products`drives) works on product records instead:`--list N [--product-type T] [--only S] [--unsure]`, `--brief`and`--answers FILE [--dry-run]`. |
| `uv run python process_library.py recompute`      | Rebuild the derived columns on rows you've ticked `Recompute`, whatever their `State`. The per-row way to pick up an improved deriver without unfreezing everything.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| `uv run python process_library.py process`        | **Run 2.** Move every row as far as it can go: scan, send corrections, upload `ready` rows, check `uploaded` ones for IA's thumbnail, link `archived` ones on the site. Re-run (or click the button) until everything is `processed`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `uv run python process_library.py archive-status` | Show IA's current rate-limit view for your account.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |

### process

`process` needs the repaircameras.org checkout — the repo this folder is in. Name it
once in `config.json` beside `library.json` (gitignored — it's per machine; a relative
path is relative to this folder):

```json
{ "repo_path": ".." }
```

or pass `--repo <path>`, which wins. Each run backs up `library.json` first, then works
through these stages in order, each picking its own rows by State:

1. **scan** — as `scan` above (`--no-scan` skips it; `--no-fingerprint` speeds it up).
2. **reconcile** — staged files follow any OutputPath change (below).
3. **correct** — `corrected` rows: the changed fields go to IA, then the row returns to
   where it was. The site reads the row itself.
4. **upload** — `ready` rows: compress if needed, tag, upload → `uploaded`.
5. **check** — `uploaded` rows: once IA lists the file and has made the thumbnail → `archived`.
6. **link** — `archived` rows: Products checked, IA's thumbnail fetched for the site → `processed`.
7. **covers** — published rows without a cover: a 600px picture of the PDF's first page → `site/_data/covers/` (below).
8. **consistency** — every `processed` row checked against its item, staged copy, thumbnail, cover and product records (reports only).

So a single run can take a corrected row all the way back to `processed`,
and a file uploaded today is usually picked up by a run an hour or two later. Nothing is
lost by stopping a run part-way: every stage saves after each row.

The upload stage writes the library's Title / Description / Author / Keywords into the PDF,
linearizes it, saves it to `processed-files/<OutputPath>`, and uploads it to the Internet
Archive as its own item. It takes the PDF from the first of these that exists:

1. `processed-files/<OutputPath>` — whatever is already staged here.
2. The raw scan under `raw-files/` — **compressed first**, keeping whichever is smaller:
   the compressed copy or the cleaned original (some scans are already compact Acrobat
   files that compression only makes bigger). The raw file itself is never uploaded as-is.

#### Compression

A row with nothing staged has never been compressed, so `process` does it on the way
through, using [pdfCompress](file:///Users/bjpirt/Documents/personal/projects/pdfCompress).
That binary isn't on `PATH`; it's found in its own checkout's venv, or set `$PDFCOMPRESS`.

It is **slow** — about 4½ minutes for a 24-page 13MB scan, and there are 711 rows / 9GB to
get through. So:

- `process` tells you up front how many rows it's about to compress, before doing any of it.
- Output is staged at `<OutputPath>`, so a re-run **picks up where the last one stopped**.
  A file already staged is used as-is and never recompressed; delete it to redo one.
- `--no-compress` skips those rows, for a quick upload-only pass over already-published ones.
- **The next file is compressed while this one uploads.** One background worker prepares
  (compresses and tags) the file after the one going up, never more than one ahead and never
  past `--limit`. The report still reads one file at a time: what the worker prints is held
  back until its file's turn, and the progress line adds "· compressing next: <file>"
  while it works. If the run stops early (a spam flag, IA rate limiting), the file
  prepared ahead is finished and kept ("prepared ahead; uploads next run"); Ctrl-C drops it
  without waiting, leaving nothing half-written. `--verbose` turns the overlap off, since
  pdfCompress's own output would interleave with the uploads.
- Nothing is left behind by a failure, so it retries next time.
- **The copy pdfCompress gets is cleaned first** (`pipeline/pdf_repair.py`): decrypted, and with an
  empty form removed. Many scans carry an owner password that restricts editing but opens
  without a prompt, which `pdfunite` (inside pdfCompress) refuses to merge ("Could not
  merge encrypted files"). And Acrobat's empty form (`/AcroForm` with no fields) comes out
  of `pdfunite` pointing at the wrong object, which IA rejects as "Syntax error detected
  in pdf data". IA rejects layers (`/OCProperties`) without their required default
  settings (`/D`) the same way; Word's Acrobat plug-in writes them for headers and footers,
  so they're given settings that show every layer. Tagging repairs forms and layers too, so
  a file already staged with either is fixed by the next run without recompressing. A file that needs a password to _open_
  still fails. To check a file the way IA does, `pdftotext file.pdf /dev/null` should
  print nothing.

**Resolution defaults are `--mono-dpi 300` and `--color-dpi 200`, with colour always
preserved** (`--grayscale` is never passed unless you ask for it). Measured on this corpus:

| Case                        | 150         | 200     | 300     | 600 |
| --------------------------- | ----------- | ------- | ------- | --- |
| Colour, 12pp RGB @300dpi    | 63% smaller | **36%** | 1%      | —   |
| Bilevel, 13pp CCITT @600dpi | —           | —       | **73%** | 43% |

150 for colour is screen resolution; 300 does no downsampling at all on a 300 DPI source.
200 keeps enough for print while still halving the 400–600 DPI tail. For bilevel, 300 is
already print quality for line art and 600 doubles the file.

Two things worth knowing before you reach for a flag:

- **`--color-dpi` also affects mono pages** on the Ghostscript path — it sets their target
  to `color_dpi × 2`. Raising it to 200 means _less_ downsampling of bilevel, not more.
- **Bilevel pages stored with FlateDecode used to barely compress** — pdfCompress took its
  JBIG2 path only for `ccitt`/`jbig2` input, so those fell through to Ghostscript, which
  can't beat Flate on 1-bit data. Fixed in pdfCompress (it now classifies by bit depth, not
  encoding name), which took `kodak-retina-iiis-parts-list.pdf` from 13.1MB → 11.1MB (15%)
  to 13.1MB → 2.0MB (85%), and 27× faster. **Anything compressed before that fix is worth
  redoing** — 39 staged files qualified at the time.

`--grayscale` is the lever if a colour batch is still too big, but it's irreversible — try
one file first:

```sh
uv run python process_library.py process --only kodak-retina --skip-upload --grayscale
```

**Internet Archive credentials** are needed for the upload. Get IAS3 keys from
[archive.org/account/s3.php](https://archive.org/account/s3.php) and run:

```sh
uv run ia configure
```

That writes `~/.config/internetarchive/ia.ini`. Nothing is stored in this repo. Without
credentials `process` stops before touching anything and tells you so — or use
`--skip-upload` to do the copy+tag half only (nothing is sent to or read from IA, and
nothing is linked).

Start small — dry-run one file to see the identifier and the exact metadata payload:

```sh
uv run python process_library.py process --only nikon-f4-parts --dry-run
```

then drop `--dry-run` to actually upload it, and inspect the item before batching. A dry
run doesn't scan, and writes, uploads and sends nothing.

Files are staged at `processed-files/<type>/<manufacturer>/<file>` — e.g.
`film-cameras/Nikon/nikon-f4-parts-list.pdf` (files staged before the product types were
split keep `cameras/`). **The filename is the title**, so a Title override renames the file
too ("Nikon F3 Manual (Russian)" → `nikon-f3-manual-russian.pdf`). The edit page's
**Filename** field shows it and follows the title; type over it to choose another name.
Publications group by journal instead: `publications/spt-journal/nikon-f4-spt-article.pdf`
for an article about a camera. Journal issues and course lessons keep names built to sort
instead of their titles: `publications/spt-journal/1976-05-spt-journal-may-june-1976.pdf`
for a whole issue, `national-camera-lesson-02-assignment.pdf` for a lesson.

Flags: `--repo`, `--no-scan`, `--no-fingerprint`, `--skip-upload`, `--no-upload` (every stage
but the upload: ready rows stay ready while finished items are still checked and linked —
for when IA is throttling uploads), `--force-upload`
(re-upload a row already on IA), `--adopt`, `--rederive`, `--allow-incomplete`, `--dry-run`,
`--limit N` (uploads only), `--only <substring>` (matched against the raw, published and
output paths and the ArchiveId, at every stage), `--status-lines` (for the app), plus the
compression ones above.

**Rows with incomplete metadata are skipped with a warning.** A row needs `Title`,
`Description`, `Products` and `DocType` before `process` will touch it, because each gets
baked into the PDF, the output path, or the Archive item (the first product gives the make,
model and product type):

```
upload: holding back 1 row(s) with incomplete metadata (not counted against --limit):
           pentax/pentax-mz-s-parts-list.pdf
             missing: Description, Products
```

Fill those columns in the library, or pass `--allow-incomplete`. `Author` isn't required:
it's legitimately blank on some documents.

**Rows that would share a file or an Archive item with another row are held back too.**
The staged file (`processed-files/<OutputPath>`) and the IA identifier
(`repaircameras-<filename>`) both come from the filename, which comes from the title — so two
F2 repair manuals get the same one. Uploading the second would send the first's PDF, replace a published
item's file, and put two documents on one site page. So a row whose OutputPath or identifier
another `ready` or on-Archive row already has is skipped (and never adopted), and the app
won't let you confirm it:

```
upload: holding back 1 row(s) whose file or IA item another row already has:
           f2-gdrive/MD-1 repair manual and parts list.pdf
             OutputPath accessories/Nikon/nikon-f2-repair-manual.pdf is also 381c18fec057 (processed)'s
         Give each a different Filename in the app.
```

Guessed rows may share a name for now (the edit page's preview warns); whichever is
confirmed second is stopped. Give it a different **Filename**.

**A whole issue of a journal needs only `Title` and `Description`.** It has no main
product — it carries articles on a dozen bodies, all of them covered in `Products` — and
it's filed under `publications/<journal>/` rather than by product type and make.

**`process` also tidies staged files first.** If you correct a DocType or Products on a
row that's already been staged, its `OutputPath` is stale — derivation doesn't reach
`ready` rows. Every run recomputes the paths and moves the staged PDFs to match, pruning
emptied folders. It's a no-op once everything agrees. Rows already on IA are left alone:
their OutputPath records the name they were uploaded under.

`--limit` counts **uploads only**, and rows held back don't count against it — so
`--limit 10` uploads ten new files. The check and link stages always cover every row, so
a small batch never leaves earlier uploads waiting.

**`--force-upload` also reaches rows already on IA** (`uploaded`, `archived`, `processed`),
so you can still re-push a file after it's been linked — by then the repo's PDF has been
deleted, and `process` falls back to the tagged copy already in `processed-files/`. Use it
with `--only`. A re-pushed row keeps its State.

Uploads request IA's **interactive** derive queue
(`x-archive-interactive-priority: 1`). The default bulk queue runs at priority -6 and has
been days behind, which matters because the derive is what generates the thumbnail
the link stage needs. This applies to new uploads only — items uploaded before this change
keep their original queue position.

#### If IA rate-limits you

IA rejects uploads two different ways. Ordinary `503 SlowDown` is retried automatically,
and `process` also asks IA whether we're over limit before each upload and waits it out.
But **"appears to be spam"** — triggered by creating new items too quickly — is _not_
retried by the library, so `process` stops the batch when it sees it. Wait a while (hours,
not minutes), then retry with a smaller batch:

```sh
uv run python process_library.py process --limit 5
```

Already-uploaded rows are recorded, so a re-run resumes where it stopped. To see IA's
current view of your account:

```sh
uv run python process_library.py archive-status
```

#### Uploaded ≠ indexed ≠ thumbnail

IA accepts the bytes immediately (checksum-verified during transfer), which is when the
row becomes `uploaded` with `ArchiveId` and `ArchiveUploaded` set. But IA doesn't _list_
the file until it has indexed it, which can take **an hour or more**, and generates the
thumbnail (`__ia_thumb.jpg`) **separately from, and later than,** that. The site needs the
thumbnail, so a row waits at `uploaded` until both are there; then the check stage stamps
`ArchiveVerified` and `ArchiveThumbnail` and moves it to `archived`.

Each run lists what's still waiting, with how long since upload:

```
check: 3 now archived, 2 still waiting on IA.
  … repaircameras-nikon-f3-repair-manual  [indexed] nikon-f3-repair-manual.pdf (812345 bytes); uploaded 2026-11-26, 1 day(s) ago
  … repaircameras-pentax-mx-parts-list  [pending] item exists, pentax-mx-parts-list.pdf not listed yet (3 file(s)); uploaded 2026-11-27, 0 day(s) ago
```

`pending` is normal shortly after upload. `missing` — the item isn't there at all — is
normal for a few minutes; after two days a row gets an `ia: not on IA …` note, and means the
upload didn't stick: set the row back to `ready` and clear its `ArchiveId` by hand (in
`library.json` — back it up first), and re-run.

#### When a thumbnail never arrives

IA occasionally finishes a derive without emitting `__ia_thumb.jpg`, or the derive
errors outright. Those rows wait at `uploaded` for ever. `process` only reports them;
**`--rederive`** re-submits `derive.php` for each `uploaded` row still without a thumbnail:

```sh
uv run python process_library.py process --rederive --dry-run
uv run python process_library.py process --rederive
```

It tells the two cases apart, because they need different requests:

- **the derive errored** — a plain re-submit runs it again.
- **the derive completed with no thumbnail** — a plain re-submit does nothing, since
  IA skips steps whose outputs already exist. It passes `remove_derived="*"` to force a
  rebuild, which also regenerates the jp2 zip and djvu text.

Items with a task already queued or running are left alone rather than piled on. The new
derives queue like anything else — watch with `archive_queue.py`; a later `process` run
picks the thumbnails up.

#### Which pages list a document

The site builds its pages from the published rows of `library.json` (State `processed` or
`corrected`) and the records in the repo's `data/`, so linking writes no pages. A row lists
products in two columns, each comma-separated:

- **`Products`**: what the document _covers_, the headline first. `nikon/f2, nikon/f2as`
  puts it in the documents on `/products/nikon/f2/` and `/products/nikon/f2as/`. A camera
  manual's own lenses and finders are covered too.
- **`RelatedProducts`**: what it's useful for but doesn't document, such as the bodies a
  motor drive fits. They're listed under "Related documents" on those products' pages.

A product id is its record's path under `data/products/` (`data/products/nikon/f2.md`). A
product with no record yet is written as a **proposal**, `(Make, Model, product-type)`, where
its id would go: `(Nikon, F3HP, film-cameras), nikon/f3` keeps a proposed headline first.

**The first product names the document.** A row has no make, model or product type
columns: they're its first product's (its record's, or the proposal's own three values),
worked out whenever they're needed for the title, folder, author, keywords and Internet
Archive fields, and shown as "About" in the edit page's preview. A document covering several
products equally lists the most representative first, or gets a Title override. Issues and
lessons have no main product: their titles come from the series, issue or lesson, and every
product in Products is covered. Any other row with no products is either not identified yet
or, once confirmed, a Library document (below). To reclassify
a product, change its record's type (below): every unpublished row it heads follows when
next derived.

**Working it out.** The edit page's preview shows both lists, each known product with its
type. A proposal is matched against the records the way the product migration matched
them: case, spaces, hyphens and accents don't matter (`AE1` = `AE-1`, `Voigtlander` =
`Voigtländer`), and a make's aliases and a product's aliases count.

**Confirming makes the proposals.** Clicking Confirm (or saving a correction) writes a
record for each proposal, `data/products/<make>/<model>.md` with its model and type, plus
`data/makes/<make>.md` for a new make, and swaps the proposal for its id. A proposal whose
name or alias matches an existing record uses that one instead (the preview warns first).
The records are left uncommitted, like process's: write a description in the body when you
commit them.

**Adding and reclassifying products.** The **Add a product** panel under the form takes a
make (an existing one or new), a model, a type, other names and its specifications (below),
writes the record straight away and adds its id to Products or RelatedProducts. In the
preview, each known product has a type menu: changing it rewrites the record's
`productType`, which reclassifies the product on the site and, when next derived, every row
it heads.

**Specifications.** A product's record can say its styles, the film it takes, its lens
mounts and, for a lens, its focal length and maximum aperture, which the site groups and
filters by. What's offered depends on the type (a tool has none), from `taxonomy/styles.json`,
`film.json` and `mounts.json`. The preview shows each known product's beside its type, and
**Edit** changes them; that saves to the product's record at once, not with the row. Type a
focal length as `50`, or `70-210` for a zoom. Changing a product's type takes off what the
new type can't have, and asks first, naming it. A product made by confirming a proposal has
none until you add them, or `/identify-products` does.

**Filling in products' details.** In Claude Code, **`/identify-products 60`** takes the next
60 products missing a specification, looks each up (what Claude knows of it, its
documents, the web) and fills in what's certain. It never changes one a product has, and
writes only `data/products/`, which it leaves uncommitted for you to look over. What stays
blank gets a note in the product's record saying why, so later runs pass over it:

```yaml
specsChecked:
  film: "unsure: perhaps 35mm, but no source shows its film"
  mounts: fixed
```

A camera with no lens mount is `fixed`, or `board` when its lenses are fitted on boards.
Other notes start `none:` or `unsure:` and give the reason.

**Edit** shows these notes. Filling in the field removes its note, and changing the
product's type removes them all. `/identify-products unsure` goes back to the unsure ones,
for example after adding a mount to `taxonomy/mounts.json`; a product looked up for a new
blank has its unsure ones looked at again as well.

**Missing records.** An id with no record would fail the site's build, so the link stage
leaves the row `archived` and the correct stage leaves it `corrected`, saying which id is
missing: add the record, or correct the row. A proposal still on a row is made into a
record by either stage. A row with no Products links into the Library (below); a lesson
with none still links, but only its own `/files/<stem>/` page shows it, so the summary
lists those.

#### Library documents (about no product)

A book, article, guide or table that isn't about any one product (Dan Mitchell's bellows
book, how shutters work, lens serial numbers) goes in the site's **Library** (`/library/`).
There's no column for it: a confirmed row with an empty Products, that isn't an issue or a
lesson, is a Library document. Its DocType still says what kind it is; `book`, `reference`
(tables and lookup lists) and `report` (technical or institutional papers) exist for these,
though any doc type can be used, and a book about one camera lists that camera instead.

With no product to name or describe it, it needs a **Title override** (the title as printed,
which also names the file) and a **Description override** before it can be confirmed: the
app refuses Confirm without them and the preview says so. Its file goes to
`library/<title>.pdf`, its author is blank unless you set an Author override, and `process`
holds it back without the two overrides instead of without Products. Until it's confirmed,
an empty Products can also just mean not identified yet: `/identify` notes `library: …` for
the ones it thinks are general.

#### Issues of a journal

An issue reaches the site through its series rather than a product page. Its place in the
run comes from two stored columns, derived from `IssueDate`: `IssueMonth` (`1972-05`, which
sorts the issues and groups them by year) and `IssueLabel` (`May-June`, shown under the
year heading; blank for an annual index, where the site falls back to the full title). The
series is the row's `Series`, not its output folder: SPT Service Notes shares the SPT
Journal's folder but is a separate run.

Two things leave an issue showing up nowhere, so both are warned about per row and in the
summary:

- no `data/series/<id>.md` for the series it claims
- no `IssueMonth`: the site can't place it in the run

Articles aren't placed in a run: an article is a document about a camera that happened to
appear in a journal, so it's listed on its products' pages like anything else.

`--adopt` checks `ready` rows with no `ArchiveId` **before** uploading, and records one if
the file turns out to be on IA already — use it if an upload succeeded but the library
didn't get updated, so it isn't uploaded twice:

```sh
uv run python process_library.py process --adopt
```

#### Where am I in IA's queue?

An upload lands immediately, but IA queues a _derive_ task per item — that's what
produces the full-text search, the jp2 zip, and the `__ia_thumb.jpg` that the link stage
needs. Until it runs, the item exists with none of that.

```sh
uv run python archive_queue.py
```

It reads `archive.org/catalog.php?whereami=1` (the global outstanding-task list, ~8MB of
HTML) and reports how many of ours are queued, where they sit, and an estimate of when
they'll start, based on the age of what's currently running at the same priority. Tasks
stuck "running" for over 30 days are excluded — one has been going for four years and
would wreck the average. Flags: `--prefix` (default `repaircameras-`), `--show N`.

Note the estimate assumes IA works roughly in submission order, which is only loosely
true — treat it as an order of magnitude, not a deadline.

**Needs the login cookies** that `ia configure` writes, not just the S3 keys. If it parses
zero rows, expired cookies are the likely cause and it says so.

#### Changing metadata after upload

A row on IA (`uploaded`, `archived` or `processed`) is read-only, because its metadata is on
the Archive — and once `processed`, on the site too. To correct one, open it in the app and
click **Reopen to correct**. That only unlocks the form — nothing is saved, and **Cancel**
puts it back as it was. Edit it (the Title/Description overrides are usually what you want,
since a frozen row doesn't re-derive) and **Save**: the edits and State `corrected` are
saved together. A `corrected` row can be edited again until `process` has sent it.

The next `process` run, in its **correct** stage:

- compares the item field by field and sends **only what differs**, so it won't churn
  items that are already correct; fields the pipeline has since stopped writing (e.g. the
  old `cameramanufacturer`) are cleared
- refuses a row listing a product with no record (it stays `corrected`), and makes any
  proposal still on it into a record
- returns the row to the state its dates say it had reached: `processed` if it has
  `RepoUpdated`, else `archived` if it has `ArchiveThumbnail`, else `uploaded`

If sending fails the row stays `corrected` and the next run tries again. Until then it
can only stay `corrected` — the app won't confirm or set it aside, as that would strand an
item on IA. The PDF already on IA keeps its embedded metadata; `--force-upload --only …` replaces
the file too.

#### A published document's PDF name

An archive.org item's identifier is `repaircameras-` plus its PDF's name, so a
published PDF is always named after its item: `repaircameras-nikon-f3-repair-manual`
holds `nikon-f3-repair-manual.pdf`. Some old uploads hold a PDF under another name. To
put one right, Reopen the row and save it (leave the Filename as it is): the next `process`
moves the file to the item's name inside the item, sets OutputPath and the staged copy
under `processed-files/` to match. Only links
straight to the old PDF name stop working.

The name can't be chosen: the Filename on a published row can only be the item's.
archive.org can't rename an item, so a document whose identifier is wrong needs a new
item. `process` refuses to link a row whose item holds a differently named PDF, and the
message says to correct the row.

Every `process` ends with a consistency check of the published rows. It reports any
whose PDF isn't named after its item, whose staged copy under `processed-files/` is
missing or isn't the uploaded file (a different size from the item's), whose
OutputPath another published row shares, whose thumbnail `site/_data/ia/<stem>.jpg` is
missing (the site shows a placeholder), that have no cover, that list a product with no record or still carry
a proposal. It changes nothing.

#### Withdrawing a published document

When a better copy of a `processed` document is published (a cleaner scan of the same
parts list, say), the old one stays on the Archive but shouldn't be on the site. Open it
in the app and click **Withdraw**: it asks why — name the copy that replaces it — and
saves that to Notes with State `withdrawn`. A withdrawn row is read-only, `process`
never picks it up, it's never pruned, and no other row can take its IA identifier.
**Restore** returns it to `processed`. The site shows only `processed` and `corrected`
rows, so the next build drops a withdrawn one.

Rows not yet uploaded need nothing — `process` sends the current metadata when it uploads.

### Covers

A cover is a picture of a document's first page, 600 pixels wide, for its page on the
site: `site/_data/covers/<stem>.jpg`, named like its thumbnail. `process` makes one for
every published row that hasn't got one, from the staged copy, and leaves them
uncommitted. To make one again, delete it and run `process`.

`process --covers` does only that: no scan, nothing sent to the Internet Archive and
`library.json` untouched. In a checkout without the PDFs (a git worktree, say), add
`--pdfs <another checkout>/processed-files` to read them from there:

```sh
uv run python process_library.py process --covers --repo .. --pdfs ~/repaircameras.org/processed-files
```

`--only` and `--dry-run` work with it too.

### Linking the site

Once a row is `archived` — on IA _and_ with its thumbnail — the link stage puts it on the
site. Per file it:

- checks the item holds the row's PDF, and records its size in `ArchiveSize`
- makes any proposal still on the row into a record, and checks every id in `Products`
  and `RelatedProducts` has one (see "Which pages list a document" above)
- downloads IA's own `__ia_thumb.jpg` to `site/_data/ia/<stem>.jpg`, where `<stem>` is the
  identifier without `repaircameras-`
- stamps `RepoUpdated` and sets the row `processed`

The site reads everything else (title, description, file, issue fields) from the row.

**Changes are left uncommitted** in the checkout so you can review them:

```sh
git -C "$R" status
```

To undo one, `git checkout` the modified page and deleted PDF, delete the two
`site/_data/ia/` files, and in `library.json` clear `RepoUpdated` and set the row's State
to `archived` — the next `process` links it again.

Useful `scan` flags:

- `--force-refresh` — re-identify key columns on still-`new` rows (e.g. after improving the taxonomy).
- `--no-prune` — preview which rows _would_ be removed, without removing them.
- `--no-fingerprint` — skip the hashing pass (much faster on a big first ingest).

Full help: `uv run python process_library.py --help`.

`scan` reports progress as it goes — a counter that rewrites in place on a terminal, so
a first ingest that spends minutes rendering a page per PDF doesn't look like a hang:

```
scan: reading library.json …
      1268 row(s) in the library, 1278 PDF(s) under raw-files/ (s3-upload, found-files)
      scanning 642/1278  50%  Nikkor-28-300-VR-Parts.pdf
```

Redirected to a file or a pipe it prints one plain line every 50 files instead.

If a row's file leaves `raw-files/`, the row is pruned — except one already on the Archive
(`uploaded`, `archived`, `processed`), which is the ledger of that item, so it's kept,
flagged in `Notes`, and listed at the end of the run:

```
      note: 1 row(s) on the Internet Archive kept though their raw is gone (published ledger):
        - Contax 167MT Repair Guide  [replaced by a different file at the same path]
          raw:     s3-upload/learncamerarepair.com/downloads/pdf/contax-167mt-Assembly.pdf
          archive: repaircameras-contax-167mt-exploded-diagrams
```

Rows are keyed by `FileID` (a hash of the bytes), so "gone" can mean two different
things, and the listing says which. **deleted** — the file really isn't there any more.
**replaced** — a file with different bytes now sits at that same path, typically a
re-download of a different version; the old row orphans and a fresh `new` row appears
alongside it for the new file. That second case is worth a look: you may now have two
rows for one document, and the copy on the Archive is the older one.

### How the columns update

Derivation is reactive — there's no separate enrich step. Every `scan` recomputes
Category, Author, Description, Keywords and OutputPath from the key columns, so
correcting a row's Products, or the first product's record, propagates everywhere on the
next run.

Author comes from the first product's make for manuals, the journal for publications, and
`National Camera` for National Camera's guides, articles and course lessons. Guides and
articles by a named person are blank unless **`AuthorOverride`** says who wrote them
(Claude fills it when the document names an author; the edit page has a field for it).
Like `NewFilename`, an override is never overwritten.

**`TitleOverride`** and **`DescriptionOverride`** do the same for the Title and
Description, for when the generated wording doesn't fit even with every key column right
(`Nikon F3 Service Manual (Russian)`, an update to another manual). Blank means
"generate it". A Title override also renames the file (and so the Internet Archive
identifier of a row not yet uploaded), unless the Filename field says otherwise. The edit
page has a field for each, and saving one on a frozen `ready` row copies it straight
in. `/identify` agents may set them too, but only when the generated text would
misdescribe the document.

**`scan` only touches rows in `new` and `guessed`.** It guesses blank key columns only on
`new` rows — never on `guessed` ones, so Claude's answers aren't guessed over — and
re-derives the derived columns on both. Move a row to `ready` and it's frozen — that's how
you keep a hand-written Description. Key columns you type are never overwritten even while
`new`; they're the input derivation reads.

#### The dropdown vocabularies

A product's type (in its record, or a proposal's third value) is the kind of equipment: `film-cameras`, `digital-cameras`, `cine-cameras`,
`lenses`, `shutters`, `flashes`, `meters`, `camera-accessories` (motor drives, winders,
finders, backs, bellows, grips), `projectors`, `darkroom` (enlargers, processors),
`scanners-printers` or `tools` (collimators, testers). It's the top level of the output
path. The filename rules (`taxonomy/product-type-identification.json`, first match wins) knows everything but
`digital-cameras` — there's no reliable filename signal for digital vs film, so set that
by hand; the app uses them for the default type of a product you add. An accessory is
**its own product** (`(Nikon, MD-3, camera-accessories)`, `(Nikon, SB-600, flashes)`) and the
bodies it fits go in `RelatedProducts`.

`DocType` says what a document **is** — `service-manual`, `service-bulletin`, `repair-manual`,
`repair-guide`, `service-notes`, `parts-list`, `adjustment-guide`, `installation-guide`,
`exploded-diagram`, `wiring-diagram`, `guide`, `article`, `lesson` or `issue` — and
**`Series`** says whose, for the documents that belong to a publication or course:
`spt-journal`, `spt-service-notes`, `camera-craftsman` or `national-camera` (blank for
everything else). An SPT article is DocType `article` + Series `spt-journal`; a Camera
Craftsman issue is `issue` + `camera-craftsman`; a course lesson is `lesson` +
`national-camera`. A series lists the doc types it has (its record, `data/series/<slug>.md`); any other
pairing is treated as a document with no series.

Identifying is **priority-ordered** (`taxonomy/doc-type-identification.json`): the first rule whose keyword appears
in the filename, or whose `paths` fragment appears in the file's path, wins. The course lesson entry sits near the top because those files are
named `repair-course-Lesson-8-…` — left lower down, `repair` would claim all 43 of them.
A rule can also name the `author`, which identifying writes into `AuthorOverride`: everything
under `oleson-tech-notes/` is `service-notes` by Rick Oleson (his BrightScreen screen sheets
`installation-guide`), and a `ProSeal` file is an `installation-guide` by ProSeal.

**Authors with their own titles.** A doc type's `authorTitles` (in `taxonomy/doc-types.json`)
titles that author's documents of the kind `{make} {model} {label}`, matching
`AuthorOverride` exactly, and leads with the author when it's `named`:

| DocType              | AuthorOverride | `named` | Title                                               |
| -------------------- | -------------- | ------- | --------------------------------------------------- |
| `service-notes`      | `Rick Oleson`  | no      | Mamiya C330 Service Note                            |
| `installation-guide` | `Rick Oleson`  | no      | Hasselblad 500CM Focusing Screen Installation Guide |
| `installation-guide` | `ProSeal`      | yes     | ProSeal Canon Canonet Light Seal Installation Guide |

The description follows (`Service Note for the Mamiya C330`), and so does the filename. The
site shows the author on its own line either way ("Author: Rick Oleson"). Rick Oleson's
notes were named until December 2026, so the ones identified before then have filenames
and IA identifiers beginning `rick-oleson-`; those stay. His titles and descriptions are
being rewritten without his name, with the note's topic (`Argus C3 Service Note: Cleaning
and Lubrication`) — see "Rewriting titles and descriptions".

`service-notes` (`Service Notes`, Category `articles`) is a repairer's own notes on one
camera — e.g. Rick Oleson's hand-drawn sheets: access, adjustments, fixes — as opposed to
the manufacturer's `service-manual`. Like a repair guide it has no default Author: set
`AuthorOverride` to the repairer. It's titled `Contax IIa Service Notes`, or
`Contax IIa Service Note` for Rick Oleson's. Filenames rarely
say so (only `service-notes` / `tech-notes` are guessed), so expect to set it by hand or via
`/identify`. Don't confuse it with Series `spt-service-notes`, whole issues of the SPT
periodical.

#### Course lessons

A course lesson isn't about one camera, so it carries three columns of its own instead of a
make and model: **`Lesson`** (`13`, or `16-17` for a double lesson), **`LessonPart`**
(`Text`, `Study Procedures`, `Assignment`, `Vocabulary`, `Supplement`, …) and
**`LessonTitle`** (the lesson's subject as printed, e.g. `35mm Disassembly Technique`).
`scan` fills the first two from the filename; Claude (`/identify`) or you on the edit page
fill the title. They give each file its own title and path:

    National Camera Lesson 13: 35mm Disassembly Technique (Study Procedures)
    courses/national-camera/national-camera-lesson-13-study-procedures.pdf

A lesson doesn't need a product to be processed. An unnumbered course booklet (e.g.
_Testing Shutter Speeds_) uses the same DocType with `Lesson` left blank, and is named from
its `LessonTitle` — so fill that in, or its path clashes with the others.

Adding a value to either list doesn't reclassify existing rows: identifying only fills blank cells.
To push a new DocType onto rows that already have one, tick `Recompute` on them and run:

```sh
uv run python process_library.py recompute --force-refresh --only lesson --dry-run
```

The library app reads both lists from the code, so a new value appears in its dropdowns
as soon as the app is restarted.

#### Journals: articles vs. issues

A publication row is one of two quite different things, and the **DocType** says which
(the Series says which publication).
The Title, Description and OutputPath all hang off it:

|             | Article about a camera                | Whole issue                                            |
| ----------- | ------------------------------------- | ------------------------------------------------------ |
| DocType     | `article`                             | `issue`                                                |
| Series      | `spt-journal`, `camera-craftsman`     | `spt-journal`, `spt-service-notes`, `camera-craftsman` |
| Title       | `Nikon FG SPT Article`                | `SPT Journal 1976, May-June`                           |
| Description | `SPT Journal article on the Nikon FG` | `The May-June 1976 issue of the SPT Journal`           |
| Filename    | `nikon-fg-spt-journal.pdf`            | `1976-05-spt-journal-may-june-1976.pdf`                |

**Issue titles and filenames lead with the date**, year first, so a list of them is in
publication order whether you're looking at the library, the folder or an Archive search.
`IssueDate` is stored numerically as `1975-0910` (September–October 1975) rather than as
month names, so the column sorts; the readable form is rendered back out of it. A library
written before that is converted on load, so you don't have to retype anything.

An issue's filename **names the date twice, doing two different jobs**:

```
1975-09-spt-journal-september-october-1975.pdf
└──┬──┘             └────────┬────────────┘
 sorts                 says what it is
```

`1975-09` sorts but can't show the issue ran to October; `september-october-1975` says so
but sorts April before January. Spelling the months out is also how the Archive names
multi-month issues of a serial (`sim_journal-of-aircraft_september-october-1966`).

The months are run together in the column (`0910`, not `09-10`) because every separator is
either ambiguous or unusable: `1975-09-10` reads as 10 September to anything that knows ISO
8601; EDTF's interval separator is `/`, which can't go in a filename; `|` is reserved on
Windows and illegal in an Archive identifier; and `_` — like every non-alphanumeric — is
collapsed back to `-` by `normalise_filename()`. A four-digit group can't be an ISO date
part, so it can only read as two months.

An issue is worth finding for what's _inside_ it, so the description lists every camera in
its `Products`:

```
The May-June 1976 issue of the SPT Journal, with articles on the
Nikon Nikkormat EL, Canon AE-1 and Minolta SRT-101
```

On an issue the camera never takes over the title —
it's an issue of the journal, and the camera is a note about what's in it.

**SPT published two periodicals** and they share `publications/spt-journal/`, because the
filename leads with the date and then names the series, so a run of both sorts together
chronologically: `1971-01-spt-journal-january-february-1971.pdf` sits next to
`1971-01-spt-service-notes-january-february-1971.pdf`. An annual index has no months to
name and is just `1971-spt-service-notes.pdf`.

`scan` fills `IssueDate` from the filename, publication rows only — a year anywhere else is
usually a model or a decade. Separators are optional, so all of these parse:
`SPT-Journal-September-October-1975`, `SPT-ServiceNotes-JanFeb1970`,
`SPT-ServiceNotes-SeptemberOctober1972`, `SPT-ServiceNotes-MarApril1970`. A bare year
counts only on a whole issue, where it means an annual index. `SPT-Canon-F1-1970s` is
deliberately _not_ a 1970 issue.

An _article_ is named after its first product. One about several bodies equally lists the
most representative first, or gets a Title override (`Yashica FR I and FR II SPT Article`).

#### Rewriting titles and descriptions

To improve the wording of rows already reviewed or published (Rick Oleson's notes, so far),
write an answers file whose answers set only `TitleOverride` and `DescriptionOverride`,
review it, then apply it:

```sh
uv run python process_library.py identify --answers text.json --text --dry-run > review.md
uv run python process_library.py identify --answers text.json --text
```

```json
[
  {
    "FileID": "…",
    "set": {
      "TitleOverride": "Argus C3 Service Note: Cleaning and Lubrication",
      "DescriptionOverride": "Photographs and step-by-step text for …"
    },
    "note": "a reviewer's note, if any"
  }
]
```

`--dry-run` prints each row's title and description, old and new, as Markdown, and writes
nothing. Applying takes a backup, then edits each row by the app's rules: a row on the
Internet Archive becomes `corrected`, as the app's Reopen and Save make it, so the next
`process` sends the new title and description; any other row keeps its State. **A rewrite
doesn't change a filename** unless you ask: a published one is its item's, and an
unpublished row's current name is pinned in `NewFilename`, since the title would otherwise
rename it. With `--rename`, an unpublished row's file takes its new title's name instead
(nothing is on the Internet Archive yet). Set-aside and withdrawn rows are skipped.

To write the answers for many rows, prepare the work first (`text_work.py`):

```sh
uv run python process_library.py identify --text --prepare runs/text-1 --list 200
uv run python process_library.py identify --text --prepare runs/pilot --ids pilot-ids.json
```

It picks published and guessed rows (`--state` narrows that; `--only S`, `--doc-type T`
and `--ids FILE` pick rows), leaving out issues, lessons and rows that already have a
written description of 12 words or more (`--include-written` keeps them). Into the folder
go:

- `batch-NN.json` (`--per-batch`, default 25): for each row, its values, its products'
  names, /identify's note, whether another row has the same title, and either the text of
  its cover, contents page and a few pages through it, or, for a PDF with no text layer,
  `sheets/<FileID>.png`, the cover and five pages tiled into one small image. An agent
  reads one batch file instead of opening the PDFs a page at a time.
- `covers-NN.png` and `.json`: a document the library files as its maker's own (an
  official type: service or repair manual, parts list, exploded diagram, service bulletin,
  adjustment guide or wiring diagram, whose Author is its make, and not marked
  third-party; or a repair guide whose author, written in, is its make. A published
  row goes by its stored Author) needs no agent when it really is the maker's, but the library only
  assumes so. Their covers are tiled 16 to an image, labelled with their FileIDs, and
  the `.json` lists them with any cover text. An agent writes `verdicts-NN.json` beside
  them: `[{"FileID": "…", "official": "yes" | "no" | "unsure", "note": "…"}]`.

Then the second pass reads the verdicts:

```sh
uv run python process_library.py identify --text --prepare runs/text-1 --verdicts
```

- `factory-answers.json`: each yes gets the formula "The original factory service manual
  from Nikon covering the F2 and F2AS cameras". Each model is named for what it is
  (camera, lens, shutter, flash, meter, projector), in the plural when there are several,
  and the languages its title names are added.
- `source-answers.json`: each no is marked `Source` = `third-party`. A manual marked so
  no longer has its maker as its author (its AuthorOverride still can), and is never
  checked again.
- more `batch-NN.json` files: every no and unsure, with the verdict as `CoverCheck`, to
  be described like the other rows.

Apply each answers file with `--answers FILE --text` (`--rename` for unpublished rows).
A text answer may set `Source` as well as the title and description.

#### Re-deriving a frozen row

Freezing protects hand-written text, but it also means improving `build_title()` can never
reach a row you've already reviewed. The `Recompute` column is the per-row exception: set
it to `yes` (there's a dropdown) on the rows you want rebuilt, then

```sh
uv run python process_library.py recompute --dry-run          # show every before/after
uv run python process_library.py recompute                    # apply
uv run python process_library.py recompute --cols Title,Description
uv run python process_library.py recompute --force-refresh --only SPT-ServiceNotes
```

A ticked row is one you've explicitly handed back to the script, so `State` doesn't hold it
back — **except rows on the Archive (`uploaded`, `archived`, `processed`), which are always
skipped**. Their Title and Description are the ones on IA (and on the site once processed),
and `recompute` updates neither. Re-deriving would just leave the library quietly
disagreeing with both. Ticked rows in those states are listed and their ticks left alone;
if you really mean it, correct the row in the app instead (Reopen, edit, Save) — the next
`process` then sends the change.

**Always dry-run first**: it prints the old and new value of every cell it would
touch, and regeneration can lose information the generator never knew. A real example from
this library:

```
        Description:
          was: 'SPT Journal article on updates to the Minolta XG models'
          now: 'SPT Journal article on the Minolta XG-A and XG-E'
```

The generator knows which bodies the article covers, because they're in
`Products` — it has no way to know it was an _update_ piece.

`--cols` limits which derived columns are rebuilt; the default is all of them, so `Keywords`
and `OutputPath` move too.

**It re-identifies the key columns as well**, because a derived column is only as good as its
inputs — improved filename rules are no use if `IssueDate` stays blank on the row that needed it.
Blank cells only, exactly as `scan` does, so anything you typed survives. Pass `--cols` and
it sticks to those columns and leaves the key ones alone.

`--force-refresh` re-identifies key columns **even where they're already filled in**. That's
how a corrected taxonomy reaches a row you've already reviewed — it's what moved the 21
Service Notes files off the SPT Journal series — and unlike `scan --force-refresh`, which
re-identifies every `new` row in the library, it only touches rows you ticked. It still
overwrites hand-set values with a value identified from the filename, which is weaker than you are:
`SPT-Canon-FTb-service.pdf` goes from a hand-set SPT article back to `service-manual`. So
scope it with `--only` and read the diff. The command prints a warning to that effect.

The tick is **cleared once the run has acted on the row**, so it's a one-shot instruction,
not a setting. That makes a ticked cell mean "still to do" — tick rows as you spot them and
run the command whenever. A backup of the library is taken automatically before it writes.

A `corrected` row is on the Archive too, so `recompute` skips it like the others; the
next `process` sends its new values.

### Typical loop

1. Drop PDFs anywhere under `raw-files/`.
2. Click **Scan for new files** in the app (or `uv run python process_library.py scan`) —
   registers them as `new`.
3. `/identify 60` in Claude Code — Claude fills in the key columns, rows become `guessed`.
4. `uv run python -m library_app` — filter State = guessed, check each against its PDF,
   Confirm → `ready`.
5. Click **Process files** (or `uv run python process_library.py process --limit 5`) —
   uploads the `ready` rows to the Internet Archive.
6. An hour or two later, click it again — uploads whose thumbnails have appeared become
   `archived` and are linked on the site in the same run. Repeat until nothing is waiting,
   then review and commit the checkout.

## Finding duplicates

### How sure a duplicate is

Every suggestion in DuplicateOf gets a level, worked out from the evidence whenever it's
shown (never stored, so a fresh `find_duplicates.py` run re-rates everything):

| Level        | Means                                                                                                                                                            |
| ------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **certain**  | Same scan: equal page counts and at least 95% of pages matched, in order, page by page.                                                                          |
| **probable** | Same scan for most of it: at least 90% of the smaller file matched — one file inside the other, an extra cover, a few pages that don't match.                    |
| **possible** | Anything less: a partial page overlap, or only make + model + similar page count (perhaps with scan's one-page fingerprint, noted as "the middle page matches"). |

A page match is close to proof: accidental page matches between different documents measure
about 1 in 60,000 once blank pages are excluded, and only runs of 5+ pages in order count.
What the share measures is how much of the _content_ is the same. Pages that don't match —
a rotated fold-out, a missing page — lower it, deliberately: rotation isn't matched, so such
a pair asks you rather than being settled.

The table shows the level beside each link in **Duplicate of?**, and that column's filter
takes `certain`, `probable` or `possible` as well as yes/no. The compare page heads each
pair with its level and reason ("certain — same scan: 176 of 176 pages match in order"), and
after a decision moves on to the most certain pair left.

**`scan --settle-duplicates`** sets aside the _certain_ ones without asking. Certain pairs
form groups (same scan is transitive); each keeps one row — on the Archive first, then
`ready`, `guessed`, `new`, then the most pages, the larger file — and every `new`/`guessed`
row in it becomes `duplicate` with the same `duplicate of <FileID>` note the compare page
writes. A `ready`, `later` or on-Archive row is never set aside, and a dismissed pair never
joins. Probable and possible pairs are left for the compare page. `--prefer FOLDER`
(repeatable, highest priority first) keeps the copy under that `raw-files/` folder over
`new`/`guessed` copies elsewhere — e.g. `--prefer oleson-tech-notes` for a better source of
a set you already have; on-Archive and `ready` copies still win. Preview first:

```sh
uv run python find_duplicates.py raw-files --json page-duplicates.json
cp library.json "library-backups/$(date +%Y-%m-%d-%H%M%S)-settle-duplicates.json"
uv run python process_library.py scan --settle-duplicates --dry-run
uv run python process_library.py scan --settle-duplicates
```

### The checks

Three checks, from cheapest to most thorough:

- **`DuplicateOf`** (`duplicates.py`), filled in by `scan`, `identify` and every app save,
  for `new` and `guessed` rows. It suggests any other row with the same make and model
  and a page count within 10% (at least 2 pages). It's the only check that catches
  _separate scans_ of one manual. It's a suggestion: settle each one on the app's compare
  page (see "Identify with Claude, then review"). On its own it can't see a combined file
  (a repair manual plus a parts list in one PDF), and two documents about one accessory can
  match each other.

  It also reads **`find_duplicates.py`'s saved results**, when they exist, and lists
  those matches first. That catches compilations and twins whose make or model was
  recorded differently. To refresh them after new files arrive:

  ```sh
  uv run python find_duplicates.py raw-files --json page-duplicates.json
  uv run python process_library.py scan
  ```

  It includes identical and contained documents, and overlaps covering at least half of the
  smaller file. The compare page then opens both PDFs at the first matching page, with the
  offset already set. `page-duplicates.json` holds absolute paths, so it's gitignored.

- **The fingerprint pass in `scan`** flags a re-compressed copy of the same scan as
  `content-dup of …` in Notes.
- **`find_duplicates.py`** compares every page — _content_, including documents that
  contain or overlap each other:

```sh
uv run python find_duplicates.py raw-files
uv run python find_duplicates.py raw-files/s3-upload ~/Downloads/new-dump   # cross-tree
uv run python find_duplicates.py raw-files --only nikon
```

It hashes every page and reports three kinds of relationship:

| Verdict     | Meaning                                                                                          |
| ----------- | ------------------------------------------------------------------------------------------------ |
| `identical` | same page count, ≥90% of pages matching at the same offset                                       |
| `contains`  | ≥90% of the smaller document's pages appear inside the larger — a `multifile` PDF, or an extract |
| `overlap`   | a shared run of ≥5 consecutive pages, e.g. common front matter                                   |

**What counts as the same:** the same _digitisation_, including at a different
resolution or re-compressed. Two independent scans of the same manual are treated
as different documents — that's a deliberate decision, and also the only workable
one (see CLAUDE.md).

**Cost.** The first run over `raw-files/` hashes ~131k pages — budget a couple of
hours on 6 workers. Page hashes are cached per file in `page-fingerprint-cache.json`
and written as it goes, so an interrupted run resumes rather than restarting, and
later runs are near-instant. Safe to run on a small tree while a big one is going;
cache writes merge rather than overwrite.

The findings themselves are printed, not saved — pass `--json <path>` to keep them.

It reads only: nothing is written to `library.json`, and the `Pages` /
`Fingerprint` columns and the existing content-dedup pass in `scan` are untouched.

Flags: `--distance` (page match threshold), `--min-run`, `--max-docs-per-hash`,
`--ink-floor`, `--jobs`, `--only`, `--limit`, `--json`, `--rehash`, `--self-check`.

## Adding another folder of files

`raw-files/` holds one folder per collection. Copy the new PDFs into a new folder there
(e.g. `raw-files/originals`) and run `scan` — it walks the whole of `raw-files/`, so a new
folder needs no registering. `scan` collapses byte-identical copies (same `FileID`) and
flags near-identical ones; run `find_duplicates.py` across the old and new trees first if
you'd rather not copy in what you already have.

## Files

- `process_library.py` — the pipeline.
- `library.json` — the library: one record per file, sorted by FileID, one field per line.
- `library_store.py` — reads and writes `library.json`; merges concurrent saves so the app,
  Claude's agents and a long `scan`/`process` never undo each other.
- `identify.py` — the `identify` command (Claude's answers → `guessed`; `--quick`
  filename answers stay `new`).
- `product_details.py` — `identify --products`: finding products' missing details and writing them.
- `../.claude/skills/identify/` (at the repo root, so they load from there) — the `/identify` Claude Code skill that drives it;
  `../.claude/skills/quick-identify/` — `/quick-identify`, the filename-only pass; `../.claude/skills/identify-products/` —
  `/identify-products`.
- `pipeline/` — the `process` command, one module per stage: `run.py` (order, shared
  context, reconcile), `upload.py`, `archive.py` (adopt, correct, check, rederive),
  `repo.py` (linking the site), `covers.py` (first-page pictures), `site_records.py` (reading `data/`), `consistency.py`, `pdf_repair.py`
  (strips encryption and empty/broken forms that break pdfCompress's page join or IA's
  PDF check), plus `config.py` (`config.json`) and `progress.py` (the `@@status` lines).
- `config.json` — per-machine settings for `process` (`repo_path`). Gitignored.
- `library_app/` — the browser app (`python -m library_app`): `records.py` holds the
  editing rules, `compare.py` duplicate decisions, `jobs.py` the Scan and Process Files runs,
  `server.py` the HTTP routes, `static/` the pages.
- `tests/` — pytest suite; see "Tests" below.
- `library-backups/` — timestamped copies. **Always drop one here before running anything
  that rewrites the library**, named for the change that's about to happen:
  `cp library.json "library-backups/$(date +%Y-%m-%d-%H%M%S)-pre-enrich.json"`.
  Timestamp first so the folder sorts chronologically. Gitignored. (`identify --list`,
  `recompute`, `process` and the app take their own.)
- `raw-files/` — input tree (gitignored).
- `vocabularies.py` — loads and validates the repo's shared `taxonomy/*.json` (product
  types, doc types, topics, and the identifying rules) and the make and series records in
  `data/makes/` and `data/series/`. Identifying a make and model from a filename reads the
  make and product records (lenses left out), once per run.
- `find_duplicates.py` — page-level duplicate / containment / overlap detection over any
  tree of PDFs. Read-only; caches to `page-fingerprint-cache.json`.
- `archive_queue.py` — reports where our IA derive tasks sit in the global queue. Read-only.
- `fingerprint-cache.json` — perceptual-hash cache, created on first fingerprinting run
  (gitignored; safe to delete, just slow to rebuild).
- `thumbnail-cache/` — the app's page-1 thumbnails (`library_app/thumbs.py`), rendered on
  first view (gitignored; safe to delete).
- `pyproject.toml` / `uv.lock` — dependency definition and lockfile.
- One-off scripts are deleted once they've run; git history has them.

## Quick first pass from filenames

A big import (thousands of files) is worth a cheap pass before `/identify` reads each PDF.
**`/quick-identify`** (`only=swiss-files` to limit it) scans, then has Claude look only at
each `new` row's path — `Nikon/Nikon Afs VR70 300F45G - repair manual.pdf` → Nikon, lenses,
repair-manual, `AF-S VR 70-300mm f/4.5-5.6G` — and write what the name supports through
`identify --quick --answers FILE`. Rows stay `new`, so `/identify` still reads them; Notes
gets `claude: from filename[: …]`, which is also how a re-run skips rows already done.
`--quick` never touches a `guessed` row, and `/identify` replaces the note when it reads
the PDF. Since scan only identifies into _blank_ key columns, the next scan keeps these values.

## Identify with Claude, then review

`new` rows only carry values identified from their filenames. Claude reads the PDFs and does better:

1. In Claude Code, run **`/identify 60`** (`/identify N agents`, up to 4 agents). It lists the
   next N `new` rows, has agents read each PDF's text and page images, and writes every
   answer as it goes with `process_library.py identify <FileID> --set …`. Each row becomes
   `guessed`. Claude **overwrites** key columns it disagrees with — the old values are in
   the backup `--list` takes and in git. Anything it wasn't sure about, or thinks is out of
   scope (an owner's manual, a brochure), goes in a `claude: …` segment of Notes.
2. Check `/usage` afterwards to size the next batch (~5k tokens a document). Or let it run
   to a limit: **`/identify 5h=80`**, **`/identify 7d=70`**, or both, works in batches of 10
   and checks plan usage before each one, stopping once a figure is at or over its limit
   (or the reading is over 30 minutes old). The figures come from the terminal `claude`
   status line's cache via the `usage-check` skill in `~/.claude/skills/`, so keep a
   terminal session active during a long run — it only refreshes while that's in use.
3. **`uv run python -m library_app`** opens the app:
   - The **table** searches everything, filters per column (dropdowns for State,
     ProductType, DocType, Source; Make, Model and ProductType are worked out from each
     row's first product) and sorts on a header click. The filter lives in the URL.
   - Each row opens its **edit page**: the PDF on the left, the fields on the right, and a
     live preview of the Title / Description / OutputPath they'll produce.
   - Between them, **Published for this camera** shows a page-1 thumbnail of every record
     already on the Archive with the same make and model (matched loosely, `OM-10` = `OM10`;
     a row with no products matches nothing). Each opens the compare page against this record — the quick
     way to spot a new scan of something already published.
   - **Save** keeps the State; **Confirm → ready** saves and opens the next record in the
     list, so with State = guessed filtered, the list empties as you go. **Out of scope**,
     **Error**, **Duplicate** and **Multifile** do the same with those states. A Claude
     note saying "suggests out-of-scope" gets a **Mark out of scope** button of its own,
     and "suggests error" (an unreadable file) a **Mark error** one.
   - Keys: `Ctrl+Enter` confirm & next, `Ctrl+S` save, `Alt+↓/↑` next/prev.
   - A record with an `ArchiveId` has a **View on Internet Archive ↗** link by its State.
   - The **Title** and **Description** fields show the current values (also when you
     Reopen a record). Until you type in one, it follows the generated value and saving
     stores no override; edit it to override (edit it back to the generated value and
     the override is dropped). Series shows only for the doc types a series lists
     (issues, articles, lessons, guides), Issue date only for journal issues, and the
     Lesson fields only for National Camera lessons — or when they already hold a value.
   - `ready` rows can be edited but keep their Title/Description (they're frozen);
     rows on the Archive (`uploaded`, `archived`, `processed`) are read-only, with a
     **Reopen to correct** button (see "Changing metadata after upload"); a `processed`
     one also has **Withdraw** (see "Withdrawing a published document"). The State
     dropdown never offers those, `corrected` or `withdrawn` — `process`, Save and
     Withdraw set them.
4. **Suspected duplicates.** Filter the table on **Duplicate of? = yes** (with State =
   guessed if you like), or on a level — `certain`, `probable`, `possible` (see "How sure a
   duplicate is"); each link shows its level. Each link in that column opens the **compare page**: the two PDFs
   side by side, paged together with ◀ ▶ or ←/→ (plus a right-hand offset for a scan with
   an extra cover), and each record's details underneath.
   - **Keep this one** sets the _other_ record to `duplicate`, with a
     `duplicate of <FileID>` note.
   - **Not duplicates** adds a `not-dup: <FileID>` note so the pair isn't suggested again.
   - Either way it opens the next suspected pair in the list — the most certain one left —
     and goes back to the table when there are none left. The level and its reason head
     the page. The edit page also lists a record's suspects, with a
     Compare link for each.
   - A record on the Archive is never set aside. Keeping a new scan _instead of_ an
     archived one would mean replacing the file on the Archive and the site, which the app
     doesn't do, so that button is disabled.
5. **Scan for new files** and **Process files.** The buttons in the table's header run
   `scan` and `process --no-scan` on the server: the scan, walking every PDF under
   `raw-files/`, is the slow part of `process`, so it has its own button and Process
   files leaves it out. Scan after dropping new PDFs in; process after confirming rows. A
   panel shows what it's doing now ("Uploading 3 of 8: nikon-f4-parts.pdf — compressing")
   above the full log; while a file uploads and the next one compresses in the background,
   it says so ("… — uploading · compressing next: nikon-f4-repair.pdf"). It has a **Stop**
   button (like Ctrl+C: it finishes nothing half-way, and everything done so far is saved). The run belongs to the server, so you can close
   the panel or the tab and come back; that run's button then reads **Show progress** and
   the other is disabled. When it ends, the table reloads with the new States. One run at
   a time, of either kind; Process files needs `repo_path` in `config.json`.

The app saves straight to `library.json` and is safe to leave running while `/identify`,
`scan` or `process` write to it too.

## Tests

```sh
uv run pytest                 # everything, including the browser tests
uv run pytest -m "not e2e"    # skip the browser tests for a quick loop
```

The browser tests need Chromium once: `uv run playwright install chromium`. Every test runs
against a temporary library; the suite fails if the real `library.json` changes.

## Adding a dependency

```sh
uv add <package>
```

This updates `pyproject.toml` and `uv.lock` and installs into `.venv/`. Commit both files.
