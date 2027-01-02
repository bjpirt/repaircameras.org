# CLAUDE.md — camera-manual import pipeline

Ingests raw camera-repair PDFs from `raw-files/`, tracks them in `library.json`, and
compresses, tags, uploads them to the Internet Archive (IA) and links them from the
repaircameras.org site. `process` (or the app's Process files button, which leaves
the scan to its own Scan for new files button) does everything
after review in one idempotent pass. `README.md` has every command and flag; this file is the rules
and the decisions behind them.

Setup: `uv sync`, then prefix everything with `uv run`. Tests: `uv run pytest`
(`-m "not e2e"` skips the Playwright ones). This is `importer/` in the
repaircameras.org repo: code, `library.json` and caches live here (`MANUALS_ROOT`),
the PDFs at the repo root — `raw-files/` (`INCOMING`) and `processed-files/`
(`PROCESSED`), both gitignored, 60+ GB, never committed. `INCOMING`, `PROCESSED`,
`LIBRARY_PATH`, `BACKUP_DIR` are separate constants so tests can redirect each.

## library.json is the source of truth

- Rows are keyed by `FileID` (short SHA-256 of the raw bytes), so they survive
  renames and byte-identical duplicates collapse to one row.
- Format (`library_store.py`): JSON array sorted by FileID, every `COLUMNS` key in
  order, every value a string, `indent=1` — so a diff is one line per changed field.
- **Merge-on-save**: `save()` takes a `flock`, re-reads the file and applies only
  this process's changes since its `load()`, then renames a temp file into place.
  That's what lets scan/process, parallel agents and the app write at once. Never
  write the file any other way. (It replaced `library.xlsx` for exactly this, plus
  readable diffs.)
- Reads are cached in the process by the file's inode, size and times, so the app's
  requests don't each parse it; any write (every save replaces the file) or hand edit
  is read again. The app's records come from `site_records.current_registry`, read again
  when any make or product record file changes.
- `tests/conftest.py` fails the session if the real `library.json` changes.

**ALWAYS back up before anything that rewrites it** (`scan`, a one-off):

```sh
cp library.json "library-backups/$(date +%Y-%m-%d-%H%M%S)-<what-comes-next>.json"
```

Name it for the change *about* to happen. `identify --list`, `recompute`, `process`, `scan --backup`
and the app back up for themselves (`backup_library()`). Backups are gitignored.

## Files

- `process_library.py` — the pipeline CLI. Already too long: put new logic in its own
  module (as below), and prefer a flag on an existing command to a new subcommand.
- `pipeline/` — the `process` command, a module per stage: `run.py` (order, `Context`,
  reconcile), `upload.py`, `archive.py` (adopt/correct/check/rederive), `repo.py`
  (linking the site), `covers.py` (first-page pictures), `site_records.py` (reading and writing the repo's `data/` records),
  `product_specs.py` (what styles, film, mounts, focal length and aperture a product can have),
  `consistency.py` (the last stage), `quality.py` (how sharp a PDF's scans are) and
  `replace.py` (`--replace-poor`), `pdf_repair.py`
  (cleans a PDF before compressing/tagging), `config.py` (`config.json`: `repo_path`),
  `progress.py` (`@@status` lines). It imports `process_library`; the reverse only
  lazily, inside functions (`cmd_process`, compression and tagging use `pdf_repair`).
- `library_store.py` — format and merge-on-save. `identify.py` — the `identify`
  command (the repo-root `.claude/skills/identify/` drives it). `product_details.py` — `identify
  --products` (`/identify-products`), on product records rather than rows. `duplicates.py` — `DuplicateOf`.
  `clashes.py` — two rows
  sharing an OutputPath or IA identifier (see process). `course_lessons.py` — the
  National Camera repair course's identifying and naming. `find_duplicates.py` —
  standalone page-level duplicate finder. `archive_queue.py` — where our items sit in
  IA's derive queue (scrapes a page with login cookies; layout changes break it).
- `library_app/` — stdlib-only browser app (`uv run python -m library_app`):
  `records.py` editing rules, `compare.py` duplicate decisions, `jobs.py` the Scan and
  Process files runs (a `scan --backup --status-lines` or `process --no-scan --status-lines`
  subprocess, one at a time), `server.py` routes only, `static/`
  pages.
- `vocabularies.py` — loads the repo's shared `taxonomy/*.json` (see below).
- fingerprint caches, `page-duplicates.json` (gitignored; absolute paths).
- `tools/derive_snapshot.py OUT.json [LIBRARY.json]` dumps every row's derived columns,
  IA metadata and values identified from filenames. Snapshot a saved copy of library.json before and
  after a change that mustn't alter them, and diff the two.
- `tools/set_products.py DOCUMENT-PRODUCTS.json` fills the `Products` column (product
  ids, headline first, `", "`-separated; records in the repo's `data/products/`) from
  the product migration. The app fills it for new rows (below).
- One-off scripts (the xlsx→JSON migration, backfills, the pipeline-state migration)
  were deleted once run; they're in git history. Delete new one-offs once they've done
  their job too.

## The shared vocabularies (`taxonomy/`, `data/makes/`, `data/series/`)

Product types, doc types, topics, and the rules for identifying
a product type and a doc type from a filename live in `taxonomy/*.json` at the repo
root, shared with the site. The makes with their aliases and the series are records,
`data/makes/<make>.md` and `data/series/<slug>.md` (a series' body and `cover` are its
publication page's). **To add or change one, edit the JSON or the record** — the
brief, the app, identifying and derivation follow.
`process_library.py` builds its tables (`PRODUCT_TYPES`, `DOC_TYPES`, `SERIES_DOCS`,
`CATEGORY_MAP`, `PUBLICATION_*`, `DOCTYPE_AUTHORS`, `PRODUCT_TYPE_HINTS`…) from them.

- The format is the Zod schemas in `lib/schemas/taxonomy.ts`. After changing one, run
  `npx tsx bin/export-taxonomy-schemas.ts`: `vocabularies.py` validates each file
  against the exported `taxonomy/schemas/*.schema.json` (a make or series record's
  frontmatter against `make.schema.json` or `series.schema.json`, read with PyYAML), and fails on a bad edit.
  Checks between files (a rule naming an unknown doc type) run in the site's tests and
  build. The JSON Schema step only bridges the languages until the importer is ported.
- A series is a `periodical` (its documents are publications, filed by journal) or a
  `course`, and lists the doc types it has. Its `importer` block holds the wording and
  folder only the importer uses, kept to match what's already published.
- **Never rename a series or doc type slug**: they're stored in library.json, and a
  National Camera guide's or article's key (`national-camera-guide`) is in its
  filename and IA identifier.
- The rules carry a `note` saying why they're in their order; keep it when moving one.
- Identifying a make and model from a filename reads the records directly: makes from the
  make records (every make the site has, cameras and lenses) and models from the
  product records (`site_records.make_model_pairs`, lenses left out), once per run.

## States and derivation

`new → guessed → ready → uploaded → processed`. `scan` adds rows (`new`),
`/identify` fills them (`guessed`), you confirm in the app (`ready`), then `process` moves
each row as far as it can: uploads (`uploaded`) and, in the same run, links the site
(`processed`); a row edited since is `corrected` until `process` sends it.
State says where a row is; the date columns (`ArchiveUploaded`, `ArchiveVerified`,
`RepoUpdated`) record when. `ArchiveThumbnail` is history: nothing sets it now.

| State | What scan does |
| --- | --- |
| `new` | fills **blank** key columns by identifying, recomputes derived columns |
| `guessed`, `later` | recomputes derived columns, **never guesses** — Claude's/your values stand. `later` = parked by you; `identify` skips it unless `--state later` (it then becomes `guessed`) |
| `ready` | nothing — every column frozen, derived ones included |
| `uploaded`, `processed` | nothing — set only by `process`; read-only in the app |
| `corrected` | nothing — on IA, edited in the app since; `process` sends it. With the two above, `ON_ARCHIVE_STATES` |
| `withdrawn` | nothing — on IA but kept off the site: a processed row replaced by a better copy. Never pruned, keeps its IA identifier |
| `error` / `out-of-scope` / `duplicate` / `multifile` | nothing — sidings set by hand. `out-of-scope` = a fine file that isn't a repair document (owner's manual, brochure); `error` = something wrong with the file |

- Key columns (`IDENTIFIED_KEY_COLUMNS`): DocType, Series, Source, IssueDate, the lesson
  columns, Products, RelatedProducts. There are no make, model or product-type columns:
  a row's are its first product's (`site_records.product_of`), never stored. Derived (`DERIVERS`): Category, Title, Author,
  Description, Keywords, OutputPath, IssueMonth, IssueLabel — pure functions of the keys, in
  `DERIVED_STATES`. Don't hand-edit a derived column; fix the key it comes from.
  `NewFilename` overrides the filename; `TitleOverride`, `AuthorOverride` and
  `DescriptionOverride` (`OVERRIDES`) override their column outright — the builder
  returns them, and the app copies them into a frozen row.
- **The filename is the title** (`auto_filename`): "Nikon F3 Manual (Russian)" ->
  `nikon-f3-manual-russian.pdf`, so a TitleOverride renames the file too. A frozen row
  uses its stored Title. Journal issues and course lessons keep names built to sort
  (date first; zero-padded lesson number). `NewFilename` overrides it; the app's Filename
  field shows the current name and saves an override only when edited to something else.
- Freezing at `ready` is deliberate: most published rows carry hand-written
  Titles/Descriptions that regeneration would lose ("(Russian)", "updates to…").
  Never re-derive frozen rows wholesale.
- **`Recompute`** (`yes`) + `recompute` re-derives one frozen row, any state but
  `processed`, and re-identifies blank keys. The tick is consumed by the run.
  `--force-refresh` also overwrites non-blank keys with values identified from the filename — use with
  `--only` and `--dry-run`. Neither touches IA; a correction via `process` does.
- **`ON_ARCHIVE_STATES` are never re-derived, by any flag.** Their metadata is on IA
  (and the site). To change one: **Reopen** in the app (unlocks the form only — nothing
  saved, Cancel undoes it), edit, Save → the edits + State `corrected` in one request
  (the `correct` action). `corrected` is editable; the app's `READ_ONLY_STATES` are the
  other two. `process` sends only the changed fields (the site reads the row itself)
  and returns it to `settled_state()` (from the dates). Until then the app keeps
  it `corrected` — setting it aside would strand an IA item. The State dropdown never
  offers `ON_ARCHIVE_STATES`; the server refuses them by hand.
- **`withdrawn`** (`HAS_ARCHIVE_ITEM_STATES` = `ON_ARCHIVE_STATES` + it): a `processed`
  row whose IA item stays but which the site no longer shows, because a better copy
  replaced it (the Kodak Retina IIIs parts list `-2`). Only the app's **Withdraw**
  (processed rows only; the reason, naming the replacement, goes in Notes) and
  **Restore** (back to `settled_state()`) move a row in or out; it's read-only
  between. `process` never selects it, `clashes.py` still counts its identifier as
  taken, and the product migration skips it. The site shows only `processed` and
  `corrected` rows, so its next build drops a withdrawn one.
- Prune: a row whose file left `raw-files/` is dropped, except `HAS_ARCHIVE_ITEM_STATES` (flagged).
- `scan` walks every PDF under `raw-files/` — there's no allow-list, so don't leave
  anything there you don't want a row for.

## Claude identifies, you review

- `identify --list N [--only S] [--product-type T]` (next `new` rows as JSON; one
  backup), `--brief` (agent instructions **generated from the vocabularies** —
  the taxonomy files' doc types, series and product types with their `hint`s, and
  `SOURCES`; change them, the brief follows), `<FileID> --set Col=Val … [--note TEXT]`.
- `--set` writes key columns and the three overrides only, on `new`/`guessed` rows
  only; a non-blank value overwrites (agreed — old values identified from filenames are often wrong), a blank
  never clears. Sets `guessed`, re-derives, refreshes `DuplicateOf`. Unknown
  vocabulary is written with a warning (a new make is legitimate).
- `--answers FILE --text [--dry-run]` rewrites titles and descriptions (TitleOverride,
  DescriptionOverride only) on a row in any state but set aside or withdrawn, through
  `records.apply_edit`: a row on IA becomes `corrected`; an unpublished row's filename is
  pinned in NewFilename (**agreed: a rewrite never changes a filename**). `--dry-run`
  prints the old and new text as Markdown for review.
- Claude's note is one `claude: …` segment of Notes, replaced on re-identify; other
  segments are kept. Non-repair documents get `claude: suggests out-of-scope: …`,
  unreadable files `claude: suggests error: …`; both still go to `guessed`, and the app
  offers **Mark out of scope** / **Mark error** to match.
- Identifying a row means finding its product: Products gets ids from `data/products/`,
  or proposals. A lens is its own product (type `lenses`, model = the lens designation);
  so is anything else that isn't a body (motor drive, flash, shutter…), with the bodies
  it fits in RelatedProducts. A row whose make is known but not its product stays
  unidentified, the make in Claude's note (`make: Contax`).
- The app re-derives on save only for `DERIVED_STATES` rows; `ON_ARCHIVE_STATES` are
  read-only (409) apart from the `correct` action. Confirm/Later/Error/etc. save and open the next record still in the
  filtered list. That list is the table's FileIDs, kept in `sessionStorage` per filter, so
  the edit page never fetches every record (it does only when opened without the table).
  A saved record leaves it once its `table_row` stops matching the filter; other records
  are re-checked when the table next loads.

## Conventions that are settled (don't re-litigate)

- **IssueDate** is numeric so it sorts: `1975-0910` = Sept–Oct 1975. Every separator
  was tried and rejected (ISO misreading, `/` and `|` illegal, `_` collapsed to `-`).
  `load_library()` normalises older forms.
- **DocType says what a document is; Series whose it is.** DocType is the kind
  (`service-manual`, `article`, `issue`, `lesson`…); Series is blank or the
  publication/course (`spt-journal`, `spt-service-notes`, `camera-craftsman`,
  `national-camera`). The derivation tables are keyed by a document key
  (`doc_key()`): the DocType, or `<series>-<doctype>` when the series lists that
  DocType (`spt-journal-article`); a pair it doesn't list counts as no series. Keywords
  carry DocType and Series as separate words, and IA's `documenttype` is the plain
  DocType ("Article"), since `series` is its own field. Identification goes through
  `DOC_IDENTIFY_TABLE` (priority-ordered, built from `taxonomy/doc-type-identification.json`).
- **Article vs issue is decided by DocType** (`issue`, i.e. `PUBLICATION_ISSUE_TYPES`
  by key), never by whether IssueDate is set. Issue: title/filename lead with the date
  (`1976-05-spt-journal-may-june-1976.pdf` — sorts *and* reads). Article:
  `nikon-fg-spt-journal.pdf`, title `Nikon FG SPT Article` (short suffixes on purpose
  — they match the published titles). SPT Journal and Service Notes share one folder
  but are separate series (`PUBLICATION_SERIES`, keyed by document key).
- **The first product names the document.** No `Various`: a document covering several
  products equally lists the most representative first, or gets a TitleOverride. Issues
  and lessons have no headline; their titles come from the series, issue or lesson.
- **A Library document is about no product** (`site_records.is_library`: could have a
  headline, lists none). No column marks it: confirming a row with empty Products says
  so; before that it may just be unidentified. It needs TitleOverride and
  DescriptionOverride (`REQUIRED_FOR_LIBRARY`; the app refuses Confirm without them), is
  filed under `library/`, and the site lists it on `/library/`. DocType stays the kind
  (`book`, `reference`, `report` were added for these, but any applies).
- **OutputPath** is relative to `processed-files/`:
  `<producttype>/<manufacturer>/<file>`, `publications/<publication>/<file>`,
  `courses/national-camera/<file>` for the repair course, or `library/<file>` for a
  Library document.
  Category is deliberately not a path level. The product type (`PRODUCT_TYPES`, from the
  first product's record or proposal) is the kind
  of equipment — film/digital/cine cameras, lenses, shutters, flashes, meters,
  camera-accessories, projectors, darkroom, scanners-printers, tools — and the top
  path level; `digital-cameras` is only ever hand-set. `cameras` is mapped to
  `film-cameras` in frozen OutputPaths (they keep `cameras/`).
- **A published PDF is named after its item**: `<identifier without repaircameras->.pdf`
  (`rename.wanted_file`), and the row's OutputPath names it (one PDF per item).
  The check reports a row where item and row disagree (`misnamed`). Correcting
  the row puts a mismatch right: the correct stage moves the file inside the item
  (`pipeline/rename.py`: IA's copy, then delete with its derived files, as `ia move`
  does), gives OutputPath that name (its folder stays), moves the staged copy (found
  by size, since stale OutputPaths can be shared). Checked
  against `clashes.py` first. Both requests time out (`rename.TIMEOUT`); a move cut
  short after the copy (the same file under both names) is finished by the next run,
  which only deletes the old name. The name can't be chosen: the Filename on a published
  row must be the identifier's (the app and the correct stage refuse any other), and
  archive.org can't rename an item, so another name needs a new item. Links straight
  to the old PDF name break; the site's follow.
- **The staged copy of a published row is the uploaded file**, byte for byte (upload
  sends the staged file itself), so its size is `ArchiveSize`. `process` ends with
  `pipeline/consistency.py`, which reports any processed row whose PDF isn't named
  after its item, whose staged copy is missing or another size, whose OutputPath
  another published row shares, whose cover is missing, whose Products name a
  product with no record, or still hold a proposal. It only reports.
- **`ArchiveSize`** (bytes of that PDF, as IA lists it) is set when a row is uploaded or
  renamed (when linked, for an adopted one). **`IssueMonth`/`IssueLabel`** (`1972-05`, `May-June`) are derived from
  IssueDate for journal issues (`publication_fields`). The site reads these as stored.
- **Author**: AuthorOverride, else `National Camera` for its documents
  (`DOCTYPE_AUTHORS`, by key), else the first product's make for manuals, the series for publications,
  blank for articles/guides.
- **The National Camera repair course** (`course_lessons.py`) is DocType `lesson`,
  Series `national-camera`. Its rule sits above `service-manual`/`repair-manual` in
  `doc-type-identification.json` because the list is
  priority-ordered and those filenames start `repair-course`. A lesson is about a
  lesson, not a camera, so three key columns of its own say which one: `Lesson`
  (`13`, `16-17`), `LessonPart` (`Study Procedures`, `Text`, …, both identified from the
  filename) and `LessonTitle` (the printed subject, which only `identify` or you can
  fill). Title `National Camera Lesson 13: 35mm Disassembly Technique (Study
  Procedures)`; filename `national-camera-lesson-13-study-procedures.pdf`, the number
  zero-padded so it sorts. The course is named in the stem because the stem is also
  the IA identifier. No product is needed (`REQUIRED_FOR_COURSE_LESSON`); Products
  lists cameras only when the part is about particular ones. Unnumbered course booklets use the same DocType with
  `Lesson` blank and are told apart by `LessonTitle`.

## process

- One pass, stages in order (`pipeline/run.py`): backup, scan (`--no-scan`), reconcile,
  [adopt], correct, upload, link, check, [rederive], covers, consistency. Each stage selects its own rows by State +
  `--only`, and saves per row, so a Stop or crash loses at most the row in hand.
  `--limit` counts uploads only (`--limit 0` is no limit); `--no-upload` skips the upload
  stage alone, `--skip-upload` everything after copy+tag. `--dry-run` doesn't scan and writes nothing.
- The repo comes from `--repo`, else `repo_path` in gitignored `config.json` (relative to
  this folder; `..`, the repo this lives in). Tests redirect `config.CONFIG_PATH`.
- `--status-lines` (on `scan` too) prints `@@status {json}` lines (`progress.py`) between the report
  lines; `library_app/jobs.py` splits them from the log. Keep the report itself readable
  — the app shows it verbatim.
- Sources in order: the staged file at `OutputPath`, else the raw scan,
  **compressed on the way through** — and `compress_to` stages the
  compressed copy **only if it's under 80% of the cleaned source's size**
  (`COMPRESS_WORTHWHILE_PERCENT`), else that source (agreed: a small saving isn't worth
  the lost detail, and pdfCompress can even grow a compact Distiller PDF). Never the raw file itself: it may still be encrypted.
- **No two rows share a staged file or IA item** (`clashes.py`): a row whose OutputPath
  or identifier another `ready`/on-IA row has is held back by upload and never adopted,
  and the app refuses to make it `ready` (409, "give it a different Filename"). Both come from the
  filename, i.e. the title, so they collide easily (two manuals for one product, or a
  new article on a camera with a published one). Without it, upload reuses the other row's
  staged PDF and replaces a published item's file.
- **`--replace-poor`** (`pipeline/replace.py`) is a mode of its own, like `--covers`: it swaps
  published PDFs at 130 dpi or less (`POOR_DPI`; `--below-dpi`) for a fresh compression of a raw
  file with at least 1.25x the pixels. About 70 went up that way, ~100 dpi copies made
  before the importer. The new copy is made in `replaced-files/new/` and only replaces the
  staged one after IA accepts it; the old PDF stays in `replaced-files/` (gitignored). A raw
  file that isn't the published scan (`quality.difference`: page count, three pages compared)
  is listed, never replaced without `--different-scan --only`, as it may be another edition. Resolution counts only images covering half a page, so a small picture in a page of
  real text isn't a poor scan. **`--originals`** makes it look for copies at least
  `COMPRESS_WORTHWHILE_PERCENT` of their raw file's size that are coarser (1.05x) or damaged
  (`quality.damage`: text, page shapes or page order lost, as pdfCompress did until January
  2027), and upload the raw file through `prepare_for_compression` and `tag_pdf`.
- `REQUIRED_FOR_PROCESS` holds back incomplete rows (an issue needs only Title and
  Description; a Library document its two overrides instead of Products). Held-back and already-uploaded rows are excluded **before** `--limit`.
- `reconcile_output_paths()` runs first over every frozen row **without an ArchiveId**,
  moving staged files whose OutputPath changed (found by basename). Rows on IA are
  skipped: their OutputPath is the uploaded name. `_prune_empty_dirs` walks
  `topdown=False` and **must not be wrapped in `sorted()`**, or nothing is pruned.
- **Compression** shells out to the separate `pdfCompress` project
  (`find_pdfcompress()`; never imported). Output goes via a temp dir — it drops a
  `_work/` dir beside its output, and a crash mustn't leave a truncated PDF at
  OutputPath. The source is copied in as `source.pdf` because pdfcompress globs its
  input (`[6i]` breaks it). A staged file is reused, never recompressed — that's
  what makes runs resumable. Defaults 300 dpi mono / 200 dpi colour (measured);
  **never grayscale by default** (colour plates matter); don't use
  `--verify-compression` on bilevel work (its SSIM fails legible line art).
- **Compressing overlaps uploading** (`pipeline/upload.py`, `_Preparer`): one worker thread
  compresses and tags the next file while the main thread uploads this one, at most one
  ahead and only within `--limit`. Only the main thread touches the library and IA; the
  worker only reads its row. Its printing goes through `_ThreadOutput`, a per-thread
  sys.stdout stand-in (redirect_stdout is global and would swallow the main report), and is
  printed in order when its file comes up. A stop keeps the file prepared ahead; an
  exception abandons it (compress_to's temp dir leaves nothing). `--verbose` and dry runs
  prepare in turn, on the main thread.
- **pdfCompress's split/join (pdfseparate → pdfunite) breaks on two things in the
  scans**, so `pipeline/pdf_repair.py` strips them from the copy it's given: encryption (owner
  password with an empty user password — opens without a prompt, but pdfunite refuses
  to merge it) and an `/AcroForm` without real fields (pdfunite copies a form from any
  input but the first with stale references; IA then rejects the upload as "Syntax
  error detected in pdf data" — poppler's `Can't get Fields array` — though qpdf calls
  it fine). A third gets through the join but not IA's check: layers (`/OCProperties`)
  without the default configuration `/D` the standard requires (Word's Acrobat PDFMaker
  writes a header/footer layer and no `/D`; poppler: `Expected the default config`).
  `repair_layers` adds a `/D` turning every layer on, or drops `/OCProperties` if it lists
  none. Links to pages that aren't in the file make poppler warn too; `drop_broken_links`. So do
  corrupted ICC colour profiles; `drop_broken_profiles` names the plain colours viewers
  use in their place. `tag_pdf` runs these repairs too, so already-staged files heal on re-run.
  To check a file the way IA does: `pdftotext f.pdf /dev/null` must print nothing.
- PDF metadata (`PDF_METADATA`) via pikepdf XMP with `set_pikepdf_as_editor=False`,
  saved linearized.

## Internet Archive

- Credentials only via `ia configure`, checked before any row is touched.
- One item per PDF, identifier `repaircameras-<stem>` (the prefix avoids collisions
  across all of archive.org), collection `opensource`. Custom lowercase fields
  `manufacturer, model, producttype, documenttype, series, author`; blanks dropped.
- **No link back to repaircameras.org** — the site links to IA, not the reverse.
- `ArchiveId` (+ `ArchiveUploaded`, `ArchiveSize`) is saved immediately after each upload, so a crash
  never re-uploads.
- **Upload acceptance ≠ indexing.** `verify=True` (Content-MD5) proves IA got the
  bytes; that's what records `ArchiveId` and sets `uploaded`. Never check the file
  listing at upload time — indexing takes an hour+. **Publishing doesn't wait for it**
  (agreed: the site has its own covers, and a download link that's dead for a few hours is
  accepted). The check stage runs after link on on-IA rows with no `ArchiveVerified`, stamps
  those IA lists and only reports the rest; one that didn't stick goes up again with
  `--force-upload --only`. `--adopt` (runs before upload) recovers uploads missing from the library.
- Uploads send `x-archive-interactive-priority: 1` (otherwise the derive queues for
  days). **Uploads only** — IA warns against mixing it across transactions, so
  corrections and rederives don't.
- IA never says how long to wait. 503 SlowDown is retried; an **"appears to be spam"**
  rejection is not retryable, so `process` stops the batch — use smaller `--limit`.
- An item with no thumbnail is one whose derive (the online reader) didn't finish;
  `--rederive --only S` re-submits it (agreed: never automatic). A completed-without-thumbnail derive needs
  `remove_derived`; items with a task queued/running are skipped. A correction sends only
  changed fields and clears `IA_RETIRED_FIELDS`, but **never `collection`/`mediatype`**
  (`UPLOAD_ONLY_FIELDS`): IA's curators move items (e.g. into `manuals`) and a patch that
  would take one out of a collection is refused ("Not authorized to remove collection(s)").

## Linking the site (`pipeline/repo.py`)

- The site builds its pages from library.json's published rows (`processed`,
  `corrected`) and the records in the repo's `data/` (`lib/catalog.ts`): it reads every
  value as stored, and works nothing out. So linking writes no page or descriptor (the
  `site/_data/ia/*.json` descriptors and the camera/lens pages are gone).
- Runs on `uploaded` rows, straight after their upload, asking IA nothing unless
  `ArchiveSize` is blank (an adopted row: `remote_pdf`). It makes any proposal left on the row a record, checks every id in
  `Products` and `RelatedProducts` has a record in `data/products/` (`site_records.py`), then
  sets `RepoUpdated` and `State = processed`. The site's pictures are the covers, never
  IA's thumbnail.
- **Covers** (`pipeline/covers.py`, the stage after link): page 1 of each published row's
  staged copy as `site/_data/covers/<stem>.jpg` (the stem is `document_id`, the identifier
  without its prefix, so a rename never moves it), 600px wide at JPEG quality 65 (agreed: about
  33 KB each, and they stay in git's history for good). Only missing ones are made, so it
  catches up by itself; delete one to remake it. `process --covers [--pdfs DIR]` runs it alone
  and never writes library.json; `--pdfs` reads another checkout's `processed-files/`.
- **`Products` and `RelatedProducts`** (`", "`-separated) decide which product pages
  list a document: Products what it covers, headline first; RelatedProducts what it's
  useful for without documenting (a motor drive's bodies), shown under "Related
  documents". `CamerasCovered` is retired: names come from the records. **A listed id
  with no record fails the site's build**, so link leaves such a row `uploaded`, the
  correct stage leaves it `corrected`, and the consistency check reports it. An empty
  Products links but is reported: only the document's own `/files/` page shows it.
- **Entries are ids or proposals**: `(Make, Model, product-type)` where a product has no
  record yet (`site_records.parse_entries`). Confirm/correct in the app makes each into a
  record (`realise_proposals`, which resolves by name and alias first) and swaps in its
  id; link and correct do the same for one left over. Published rows hold ids only.
- **A row's make, model and type are its headline's**, worked out when needed and never
  stored (`site_records.product_of`; `process_library.row_product`): the record's for an
  id, the proposal's own, or blank for an issue, a lesson, no products or an id with no
  record. `derive_row(row, registry=…)` reads them from other records (`site_records.using`).
  Reclassifying a product means changing its record's `productType` (the app's type menu,
  `set_product_type`); unpublished rows follow when next derived, published ones keep their
  stored outputs until corrected. The app's table and preview show the computed values.
- **New products**: an id is `<make>/<slugify(Model)>` (`slugify` ports `lib/slug.ts`).
  `create_product` resolves first, then writes the record (and a new make's). The app's
  "Add a product" panel calls it straight away (`POST /api/products`).
- **Specs** (a record's `styles`, `film`, `mounts`, `focalLength`, `maxAperture`):
  `pipeline/product_specs.py` ports the rules of `lib/productSpecs.ts`, which fails the site's
  build on a spec its type can't have, so change both together. `set_product_type` therefore takes those off.
  The app edits them with `POST /api/product-specs` (`static/specs.js` draws the fields);
  `write_specs` rewrites just those lines. A proposal carries none (agreed: `/identify`
  doesn't propose them); `/identify-products` finds products missing one and fills it in,
  never overwriting.
- **`specsChecked`** in a record says why a spec that was looked up is still blank: `none: …`
  or `unsure: …`, by field, or for a camera's mounts just `fixed` or `board` (agreed). `/identify-products` passes over a blank with a note (`--unsure`
  goes back to the unsure ones). Filling the field drops its note and reclassifying the product
  drops them all, here and in the admin alike; the site's build fails on one for a filled field.
- Journal issues reach the site through their series: `data/series/<Series>.md` must
  exist and `IssueMonth` be set, or it appears nowhere; both are reported.
- The importer reads records' frontmatter without a YAML dependency
  (`site_records.frontmatter`: flat scalars, string lists and maps of scalars), writes new ones whole
  (`write_record`) and changes one line of an existing one (`set_field`), so hand-written
  bodies are never re-dumped. `yaml_scalar` quotes what YAML would otherwise read as a
  number, boolean or syntax (`model: "139"`).

## Duplicates

- `DuplicateOf` (`duplicates.refresh`, run by scan, identify and every app save):
  recomputed for `new`/`guessed`/`later` rows, cleared on set-aside rows, frozen on
  `ready`/`processed`. Sources: `page-duplicates.json` from `find_duplicates.py`
  (listed first — proof of the same scan; overlaps count only if ≥ half the smaller
  file), then make + model + page count within 10% (min 2 pages).
  The results are read once per change of the file (cached in the process, each
  folder resolved once), since the app asks on every request.
- Settled on the compare page: keep one (the other → `duplicate`) or "not
  duplicates" (a `not-dup:` Notes segment). A row on IA (incl. `corrected`) is never set aside.
- **Levels** (`duplicates.confidence`, computed on read, never stored): `certain` = page
  check `identical`, equal pages, ≥95% matched; `probable` = ≥90% of the smaller file;
  `possible` = anything less, incl. metadata only. **Only `certain` is ever settled
  automatically** (`scan --settle-duplicates [--prefer FOLDER]`; preview with `--dry-run`), and only
  `new`/`guessed` rows are set aside. **Rotated pages are deliberately not matched**
  (agreed) — a rotated fold-out lowers the share, so the pair asks.
- **Pixels can't match two different scans of one manual** — not dHash, NCC, higher
  DPI, nor OCR (all measured). Only metadata bridges them. Don't add another image
  fingerprint or OCR expecting otherwise.
- `scan`'s fingerprint hashes the **middle** page (covers share templates), gated on
  page count; bump `FP_VERSION` when the hash changes, and never compare v1 with v2.
- `find_duplicates.py` hashes every page at a fixed 30 DPI and assembles runs. What's
  load-bearing: excluding pages whose hash appears in many documents (blanks and
  templates cause nearly all false hits), and runs bridging `MAX_GAP` pages.

## Gotchas

- **`scan --force-refresh` clobbers hand/backfilled key columns** on every `new` row.
  Prefer `Recompute` ticks + `recompute --force-refresh --only … --dry-run`.
- Fingerprinting 1000+ files is slow but cached and resumable.
- Adding a DocType reclassifies nothing by itself — identifying fills blanks only.

## What's left

1. `verify-repo`, to catch link-stage changes to the site that were reverted.
2. Duplicates by quality (`--replace-poor` only uses a row's own raw file): "same scan" copies can differ in resolution (a settled
   `duplicate` was 400 dpi vs the kept 96 dpi), but `_keep_rank` picks by state. Wanted:
   compare image resolution, keep or swap in the better copy — for a row on IA that
   means uploading another row's file over it, which `process` can't do yet. Settled duplicates'
   raw files are kept on disk until then (no `.duplicate` stubs).
3. Optional: recognise accessory tokens (`DP-3`, finder) and multiple models per file.
