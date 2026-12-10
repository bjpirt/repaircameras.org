"""Dump every library.json row's derived values, IA metadata, required fields and
values identified from filenames as JSON, for a before/after diff of a change that must not alter them.

    uv run python tools/derive_snapshot.py OUT.json [LIBRARY.json]

LIBRARY.json defaults to the importer's library.json. Snapshot a saved copy before
and after, so rows the pipeline changed in between don't show up in the diff.
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import process_library as pl  # noqa: E402


def snapshot(rows):
    out = {}
    for raw in rows:
        r = copy.deepcopy(raw)
        pl.normalise_legacy_values(r)
        d = {c: fn(r) for c, fn in pl.DERIVERS}
        d["auto_filename"] = pl.auto_filename(r)
        d["ia"] = pl.build_ia_metadata(r)
        d["required"] = pl.required_for_process(r)
        g = {c: "" for c in pl.COLUMNS}
        g.update(FileID="x", RawPath=r["RawPath"], State="new")
        name = r["RawPath"].split("/")[-1]
        pl.apply_identification(g, name, r["RawPath"], True)
        d["identified"] = {k: g[k] for k in pl.IDENTIFIED_KEY_COLUMNS}
        out[r["FileID"]] = d
    return out


if __name__ == "__main__":
    library = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "library.json")
    rows = json.load(open(library, encoding="utf-8"))
    out = snapshot(rows)
    json.dump(out, open(sys.argv[1], "w"), indent=0, sort_keys=True, default=str)
    print(len(out))
