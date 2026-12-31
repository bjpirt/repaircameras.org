---
name: identify-products
description: Find products in data/products/ missing a style, film, lens mount, focal length or aperture, look each one up (what's known of it, its documents, the web) and fill it in, noting why whatever stays blank is blank. Usage — /identify-products [N=60] [agents=4] [type=lenses] [only=nikon/] [unsure]
---

# /identify-products — fill in products' missing details

Works on product records, not library rows (that's `/identify`). Everything goes through
`process_library.py identify --products`, which keeps the rules in code: it never
overwrites a detail a product has, refuses one its type can't have, notes why a detail
stays blank, and writes only `data/products/`.

## Arguments

- `N` — how many products (default 60). `agents` — how many in parallel (default 4, max 4).
- `type=lenses` — only products of this type: pass `--product-type`.
- `only=S` — only products whose id contains `S` (`only=nikon/`, `only=isolette`): pass `--only`.
- `unsure` — those looked up before and left unsure, instead of those nobody has looked
  up: pass `--unsure`. One that stays unsure is listed again, so take the **whole** list once
  (`--list 100000`) and work through its first `N`; don't list again for the next batch.

Either way, a product comes with every detail of it still unsettled, so one with a new blank
has its unsure ones looked at again too.

## 1. Get the work and the brief

Run from `importer/` (`cd importer` from the repo root), writing into this session's
scratchpad (not the repo). First, `git status --short ../data/products`: if records already have
uncommitted changes, tell the user, since they'll be mixed with this run's.

```sh
uv run python process_library.py identify --products --list N > <scratchpad>/products.json
uv run python process_library.py identify --products --brief > <scratchpad>/products-brief.md
```

`[]` means nothing is left to look up: say so, mention `unsure`, and stop.

## 2. Fan out

Split the list into slice files (`products-slice-1.json` …) of about 15, in order so that a
make stays together. Up to 10 products: do them yourself, following the brief. More:
spawn the agents **in a single message**, `general-purpose` type, with this prompt:

> You are filling in missing details of cameras and lenses for a repair-manual site. Read the
> brief at `<scratchpad>/products-brief.md` first and follow it exactly. Work from the
> `importer/` folder. Your products are in `<scratchpad>/products-slice-K.json`. Write your
> answers files as `<scratchpad>/products-answers-K-<n>.json` and page images into
> `<scratchpad>/products-img/`. Apply each file before starting the next products, so
> your progress is saved. Never edit a file in the repository directly.

## 3. Report

- `git diff --stat ../data/products`, and list again with the same options (not with
  `unsure`) to name any product of the batch still without an answer.
- How many details were filled in, how many are noted `none`, and how many `unsure`.
- Each `unsure` with its reason, as the user may know the answer: it can be set with Edit
  beside the product in the library app, or in the admin.
- Mounts the agents found missing from `taxonomy/mounts.json`, for the user to decide on.
  Once one is added, `/identify-products unsure` picks up the products waiting for it.
- Products whose type or description looks wrong. Don't change these without being asked.
  Once a type is changed (which drops the product's notes), the next run picks it up.
- The changes are uncommitted: leave them for the user to look over.
