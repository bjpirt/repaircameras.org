"""
pipeline — what `process` does: move every row as far along as it can go, in one
pass, so there's one command (and one button in the app) instead of a run per step.

    ready ──upload──▶ uploaded ──link site──▶ processed

Stages, in the order run.py runs them:

  scan       new files in, missing files out, derived columns refreshed
  reconcile  staged files follow any OutputPath change
  adopt      (--adopt) a ready row whose upload reached IA but was never recorded
  correct    a `corrected` row (edited in the app since upload): its changed metadata
             goes to IA (the site reads the row itself), then it
             returns to the state its dates say it had reached
  upload     ready rows: compress if needed, tag, upload          → uploaded
  link       uploaded rows: Products checked against data/products/  → processed
  check      published rows whose file IA hadn't listed yet: stamps those it now
             does, reports the rest (holds nothing back)
  rederive   (--rederive --only S) re-submits IA's derive for items with no thumbnail
  covers     published rows with no cover: a picture of the first page, for the site
  consistency  every processed row: PDF named after its item, staged copy,
             cover and product records agree (reports only; pipeline/consistency.py)

Each stage is its own module; run.py holds the order and the shared Context.
"""

from .run import run  # noqa: F401
