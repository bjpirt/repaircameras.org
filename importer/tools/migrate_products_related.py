"""One-off: move library.json from CamerasCovered to Products + RelatedProducts.

    uv run python tools/migrate_products_related.py --report OUT.md [--apply]
                                                    [--library PATH] [--repo PATH]

Writes a report of what the migration would do; with --apply it then does it: backs
the library up, writes the new product records and aliases into the checkout, sets
every row's Products and RelatedProducts (saved through LibraryStore, so stop the
library app first) and rederives the rows process owns. Decisions from reviewing
the report go in migrate_products_related.overrides.json, keyed by the id the
migration would give a new product:
  {"aliasOf": "canon/eos-500"}   another name for an existing product: the row lists
                                 that product, and the name becomes one of its aliases
  {"type": "film-cameras"}       the right type
  {"model": "GA645Wi", "id": "fuji/ga645wi"}   the model as it should be written, or another id
  {"skip": true}                 not a product: drop the name
See ~/.claude/plans/products-covered-related.md. Delete this script once it has run.

What it works out, per row:
  * Products holds what the document covers, headline first; RelatedProducts what
    it's only useful for. When the headline isn't a camera (an accessory, flash,
    meter, lens…), the camera bodies it lists move to RelatedProducts.
  * A covered name with no record: on a published row a new record (reported for
    review); on any other row a proposal `(Make, Model, product-type)`, created when
    the row is made ready.
  * The row's ProductType becomes its headline record's: published rows where that
    changes are reported.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import process_library as pl  # noqa: E402
from library_store import LibraryStore  # noqa: E402
from pipeline import site_records as sr  # noqa: E402

CAMERA_TYPES = {"film-cameras", "digital-cameras", "cine-cameras"}
PUBLISHED = {"processed", "corrected", "withdrawn"}
SKIPPED = {"duplicate", "out-of-scope"}


def proposal_type(make: str, model: str, fallback: str):
    """(type, where from): what the filename rules make of a new product's name,
    unless they only reach their fallback, when the row's own type is the better bet."""
    found = pl.identify_product_type(f"{make} {model}")
    if found == pl.PRODUCT_TYPE_FALLBACK and fallback:
        return fallback, "row"
    return found, "name"


def cameras_covered(value: str) -> list:
    """'(Nikon, F2), (Canon, AE-1)' -> [('Nikon', 'F2'), ('Canon', 'AE-1')]: the
    retired column, as process_library parsed it."""
    pairs = []
    for m in re.findall(r"\(([^)]*)\)", value or ""):
        bits = [b.strip() for b in m.split(",")]
        make, model = (bits + ["", ""])[:2]
        if make or model:
            pairs.append((make, model))
    return pairs


def odd_model(model: str) -> bool:
    """A model worth a second look: stray symbols, or several models in one."""
    return bool(re.search(r"[^\w\s.\-/()']|\s/\s|\bVarious\b|^\W|\W$", model))


class Migration:
    def __init__(self, reg: sr.Registry, overrides: dict = None):
        self.reg = reg
        self.overrides = overrides or {}
        self.aliases = {}           # existing id -> names to add as aliases
        self.used = set()           # overrides that matched something
        self.new_products = {}      # id -> {make, make_name, model, type, rows}
        self._new_by_name = {}      # (make, name_key) -> id, so two spellings make one

    def type_of(self, pid: str) -> str:
        if pid in self.reg.products:
            return self.reg.products[pid].get("productType", "")
        return self.new_products.get(pid, {}).get("type", "")

    def covered(self, row: dict, published: bool):
        """(entries, unresolved names): each covered name as an id or, unresolved,
        as a new id (published) or a proposal tuple."""
        entries, made = [], []
        fallback = sr.product_type(row)
        for make, model in cameras_covered(row.get("CamerasCovered", "")):
            if sr.name_key(model) in ("", "various"):
                continue
            found = self.reg.resolve(make, model)
            if found:
                entries.append(found)
                continue
            make_id = self.reg.make_id(make) or sr.slugify(make)
            make_name = self.reg.makes.get(make_id, {}).get("name") or make
            ptype, source = proposal_type(make_name, model, fallback)
            proposed = f"{make_id}/{sr.slugify(model)}"
            override = self.overrides.get(proposed, {})
            if override:
                self.used.add(proposed)
            if override.get("skip"):
                continue
            if override.get("aliasOf"):
                self.aliases.setdefault(override["aliasOf"], set()).add(model)
                entries.append(override["aliasOf"])
                continue
            if override.get("type"):
                ptype, source = override["type"], "review"
            model = override.get("model", model)
            if published:
                key = (make_id, sr.name_key(model))
                pid = self._new_by_name.setdefault(key, override.get("id", proposed))
                entry = self.new_products.setdefault(pid, {
                    "make": make_id, "make_name": make_name, "model": model, "type": ptype,
                    "source": source, "new_make": make_id not in self.reg.makes,
                    "spellings": set(), "rows": []})
                entry["spellings"].add(model)
                if row["Title"] not in entry["rows"]:
                    entry["rows"].append(row["Title"])
                entries.append(pid)
            else:
                entries.append((make_name, model, ptype))
            made.append(f"{make_name} {model}")
        return entries, made

    def split(self, head_type: str, entries: list):
        """(covered, related): a non-camera headline's camera bodies are related."""
        if not head_type or head_type in CAMERA_TYPES:
            return entries, []
        covered, related = [], []
        for e in entries:
            t = e[2] if isinstance(e, tuple) else self.type_of(e)
            (related if t in CAMERA_TYPES else covered).append(e)
        return covered, related


def dedupe(entries) -> list:
    """Entries once each, a proposal matching another by folded name dropped."""
    seen, out = set(), []
    for e in entries:
        key = (sr.slugify(e[0]), sr.name_key(e[1])) if isinstance(e, tuple) else e
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


def fmt(entries) -> str:
    return ", ".join(f"({e[0]}, {e[1]}, {e[2]})" if isinstance(e, tuple) else e for e in entries)


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser()
    ap.add_argument("--library", default=os.path.join(here, "library.json"))
    ap.add_argument("--repo", default=os.path.dirname(here))
    ap.add_argument("--report", required=True)
    ap.add_argument("--apply", action="store_true",
                    help="make the records and change the library (stop the app first)")
    args = ap.parse_args()

    data = json.load(open(args.library, encoding="utf-8"))
    rows = data["rows"] if isinstance(data, dict) else data
    reg = sr.Registry(args.repo)
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "migrate_products_related.overrides.json")
    overrides = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    overrides = {k: v for k, v in overrides.items() if not k.startswith("_")}
    m = Migration(reg, overrides)

    values = {}                 # FileID -> (Products entries, RelatedProducts entries)
    moved, type_changes, name_changes = [], [], []
    various = []                # published rows listing products under no headline
    unpublished = Counter()
    proposals = Counter()
    examples = []
    for row in rows:
        state = row.get("State")
        if state in SKIPPED:
            continue
        published = state in PUBLISHED
        ids = sr.product_ids(row)
        head = reg.typed_headline(row)
        if published:
            has_head = bool(head and ids and ids[0] == head)
            head_ids = ids[:1] if has_head else []
            rest = [i for i in ids[len(head_ids):]]
            covered_names, _ = m.covered(row, True)
            entries = list(dict.fromkeys(rest + covered_names))
            head_type = m.type_of(head_ids[0]) if head_ids else ""
            covered, related = m.split(head_type, entries)
            values[row["FileID"]] = (head_ids + covered, related)
            if not head_ids and covered and sr.has_headline(row):
                various.append((row["FileID"], row["Title"], row.get("Model") or ""))
            if related:
                moved.append((row["FileID"], row["Title"], head_ids[0], related))
            if head_ids:
                rec = reg.products.get(head_ids[0], {})
                make_name = reg.makes.get(head_ids[0].split("/")[0], {}).get("name")
                if rec and rec.get("productType") != sr.product_type(row):
                    type_changes.append((row["FileID"], row["Title"], sr.product_type(row),
                                         head_ids[0], rec.get("productType")))
                if rec and (make_name != row.get("Manufacturer") or str(rec.get("model")) != row.get("Model")):
                    name_changes.append((row["FileID"], row["Title"],
                                         f"{row.get('Manufacturer')} {row.get('Model')}",
                                         f"{make_name} {rec.get('model')}"))
        else:
            if not (head or row.get("CamerasCovered") or ids):
                continue
            # The typed Manufacturer + Model are the headline (what's reviewed);
            # Products filled by the product migration doesn't always lead with it.
            if head:
                head_entry, others = [head], [i for i in ids if i != head]
            elif ids and sr.has_headline(row) and (row.get("Model") or "").strip():
                head_entry, others = ids[:1], ids[1:]
            else:
                head_entry, others = [], ids
            covered_names, _ = m.covered(row, False)
            entries = dedupe(head_entry + others + covered_names)[len(head_entry):]
            h = head_entry[0] if head_entry else None
            head_type = (h[2] if isinstance(h, tuple) else m.type_of(h)) if h else ""
            covered, related = m.split(head_type, entries)
            values[row["FileID"]] = (head_entry + covered, related)
            for e in head_entry + covered + related:
                if isinstance(e, tuple):
                    proposals[e] += 1
            unpublished["rows"] += 1
            unpublished["with related"] += bool(related)
            unpublished["with proposals"] += any(isinstance(e, tuple) for e in head_entry + covered + related)
            if (related or covered) and len(examples) < 15:
                examples.append((row["FileID"], state, row.get("Title") or row.get("RawPath"),
                                 fmt(head_entry + covered), fmt(related)))

    out = ["# CamerasCovered → Products + RelatedProducts: dry run", ""]
    out += [f"Library: `{args.library}`, records: `{args.repo}`.", ""]

    def flags(p):
        f = []
        if len(p["spellings"]) > 1:
            f.append("spelt " + " / ".join(sorted(p["spellings"])))
        if p["source"] == "name" and not re.search(r"\d+mm", p["model"]):
            f.append(f"type from the name's rules")
        if odd_model(p["model"]):
            f.append("odd model name")
        if p["new_make"]:
            f.append("new make")
        return f

    flagged = {pid: flags(p) for pid, p in m.new_products.items()}
    issue_only = {pid for pid, p in m.new_products.items()
                  if all(t.startswith("SPT ") and "," in t or t.startswith("SPT Service Notes 19")
                         or t.startswith("SPT Journal 19") for t in p["rows"])}

    def table(pids):
        rows = ["| id | model | type | check | rows |", "|---|---|---|---|---|"]
        for pid in sorted(pids):
            p = m.new_products[pid]
            rows.append(f"| `{pid}` | {p['model']} | {p['type']} | {'; '.join(flagged[pid])} | "
                        f"{'; '.join(p['rows'])} |")
        return rows

    checks = [pid for pid in m.new_products if flagged[pid] and flagged[pid] != ["new make"]]
    out += ["## 1. New records for published rows", "",
            f"{len(m.new_products)} covered names on published rows have no record; each "
            "becomes one, and its id goes in the row's Products.", "",
            f"### 1a. Worth checking ({len(checks)})", "",
            "Two spellings, a type taken from the name's rules rather than the row, or an "
            "odd model name.", ""] + table(checks) + [""]
    rest = [pid for pid in m.new_products if pid not in checks]
    out += [f"### 1b. From manuals ({len([p for p in rest if p not in issue_only])})", ""] + \
        table([p for p in rest if p not in issue_only]) + [""]
    out += [f"### 1c. Only from SPT issues ({len([p for p in rest if p in issue_only])})", ""] + \
        table([p for p in rest if p in issue_only]) + [""]
    new_makes = sorted({p["make_name"] for p in m.new_products.values() if p["new_make"]})
    out += [f"New makes ({len(new_makes)}): {', '.join(new_makes)}", ""]
    out += ["### 1d. Names that become aliases of existing products", "",
            "| product | aliases added |", "|---|---|"]
    for pid, names in sorted(m.aliases.items()):
        missing = "" if pid in reg.products else " **(no such product)**"
        out.append(f"| `{pid}`{missing} | {', '.join(sorted(names))} |")
    unused = sorted(set(overrides) - m.used)
    if unused:
        out += ["", f"Overrides that matched nothing: {', '.join(unused)}"]
    out += [""]

    out += ["## 2. Published rows whose ids move to RelatedProducts", "",
            "The headline isn't a camera, so the camera bodies it lists become related.", "",
            "| row | title | headline | → RelatedProducts |", "|---|---|---|---|"]
    for fid, title, head_id, related in moved:
        out.append(f"| `{fid}` | {title} | `{head_id}` | {', '.join(related)} |")
    out += ["", f"{len(moved)} rows.", ""]

    out += ["## 3. Published rows whose ProductType changes", "",
            "ProductType comes from the headline record from now on.", "",
            "| row | title | ProductType now | headline | its type |", "|---|---|---|---|---|"]
    for fid, title, now, head_id, t in type_changes:
        out.append(f"| `{fid}` | {title} | {now} | `{head_id}` | {t} |")
    out += ["", f"{len(type_changes)} rows.", ""]

    out += ["## 4. Published rows whose Manufacturer/Model differ from the headline record", "",
            "Derived from the record from now on. Stored titles are kept, but a later "
            "correction would rederive them.", "",
            "| row | title | now | record says |", "|---|---|---|---|"]
    for fid, title, now, rec in name_changes:
        out.append(f"| `{fid}` | {title} | {now} | {rec} |")
    out += ["", f"{len(name_changes)} rows.", ""]

    out += ["## 4b. Published rows with no headline: Model becomes Various", "",
            "They list products but their Manufacturer + Model name none of them, so the "
            "first would become the headline.", "",
            "| row | title | Model now |", "|---|---|---|"]
    for fid, title, model in various:
        out.append(f"| `{fid}` | {title} | {model or '(blank)'} |")
    out += ["", f"{len(various)} rows.", ""]

    out += ["## 5. Unpublished rows (for information)", "",
            f"{unpublished['rows']} rows get Products (and RelatedProducts) from their "
            f"headline and CamerasCovered; {unpublished['with related']} of them have "
            f"related products, and {unpublished['with proposals']} carry proposals, "
            "created when the row is made ready.", "",
            f"{len(proposals)} distinct proposals, the most common:", ""]
    for (mk, md, t), n in proposals.most_common(25):
        out.append(f"- ({mk}, {md}, {t}) ×{n}")
    out += ["", "Examples:", "", "| row | state | title | Products | RelatedProducts |",
            "|---|---|---|---|---|"]
    for fid, state, title, p, r in examples:
        out.append(f"| `{fid}` | {state} | {title} | {p} | {r} |")

    with open(args.report, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print(f"{len(m.new_products)} new records, {len(moved)} rows with related, "
          f"{len(type_changes)} type changes, {len(name_changes)} name changes; "
          f"{unpublished['rows']} unpublished rows, {len(proposals)} proposals -> {args.report}")
    if args.apply:
        apply(args.library, args.repo, m, values, {fid for fid, *_ in various})


def apply(library: str, repo: str, m: Migration, values: dict, various: set):
    """Write the new records and aliases, then every row's two lists."""
    for pid, p in sorted(m.new_products.items()):
        made, paths = sr.create_product(repo, p["make_name"], p["model"], p["type"])
        if made != pid:
            raise SystemExit(f"{p['make_name']} {p['model']} was made {made}, not {pid}")
        print("  wrote " + ", ".join(paths) if paths else f"  {pid} already exists")
    for pid, names in sorted(m.aliases.items()):
        added = sr.add_aliases(repo, pid, sorted(names))
        if added:
            print(f"  {pid}: aliases {', '.join(added)}")

    reg = sr.Registry(repo)
    sr.forget_registry()
    sr._REGISTRY["default"] = reg           # derivation reads these records' names
    store = LibraryStore(library, pl.COLUMNS)
    print(f"  backed up to {store.backup(pl.BACKUP_DIR, 'products-related')}")
    rows = store.load()
    derived = 0
    for row in rows:
        if row["FileID"] not in values:     # duplicates, out of scope, nothing listed
            continue
        products, related = values[row["FileID"]]
        row["Products"] = sr.join_entries(products)
        row["RelatedProducts"] = sr.join_entries(related)
        if row["FileID"] in various:
            row["Model"] = "Various"
        if row.get("State") in PUBLISHED:
            left = sr.proposals(row) + sr.missing_products(repo, row)
            if left:
                raise SystemExit(f"{row['FileID']} would list {left}: nothing saved")
            sr.apply_headline(row, reg)
        elif row.get("State") in pl.DERIVED_STATES:
            derived += bool(pl.derive_row(row, registry=reg))
    store.save(rows)
    print(f"  saved {library}: {len(values)} rows list products, {derived} rederived")


if __name__ == "__main__":
    main()
