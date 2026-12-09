#!/usr/bin/env python3
"""
archive_queue.py — where are our uploads in IA's processing queue?

An upload lands immediately, but IA then queues a derive task per item (that's
what produces the full-text search, the jp2 zip, and the __ia_thumb.jpg that
`process` needs to link it on the site). Until the task runs, an item exists but has none of that.

This reads https://archive.org/catalog.php?whereami=1 — the global list of
outstanding tasks, in queue order — and reports where ours sit in it. Ours are
the rows whose identifier starts with `repaircameras-` (IA_ID_PREFIX).

Needs the login cookies that `ia configure` writes to ~/.config/internetarchive/
ia.ini; the S3 keys alone won't authenticate this page. The page is ~8MB of HTML
and is fetched whole, so this takes a few seconds.

Usage:
    uv run python archive_queue.py [--prefix repaircameras-] [--show 10]
"""

import argparse
from collections import Counter
import re
import sys
import time

CATALOG_URL = "https://archive.org/catalog.php"
# A task "running" for longer than this is stuck, not progress — there's one in
# there that has been running over four years. Left in, it wrecks the average.
STUCK_HOURS = 24 * 30


def hours_waiting(row, now):
    return (now - row["submitted"]) / 3600

# One outstanding task per <tr>: identifier, submit time, submitter, priority,
# status. Written as one regex over the row because the columns are positional —
# there are no classes or ids to anchor to.
ROW_RE = re.compile(
    r'<tr><td><a href="/details/([^"]+)">[^<]*</a></td>'
    r'<td data-sort="(\d+)"><nobr>\(([^)]*)\)</nobr></td>'
    r"<td>(?:<span[^>]*>)?([^<]*?)(?:</span>)?</td>"
    r"<td>(-?\d+)</td>"
    r'<td data-sort="\d+">([^<]*)</td>',
    re.S,
)


def fetch_rows(session):
    resp = session.get(CATALOG_URL, params={"whereami": 1}, timeout=120)
    resp.raise_for_status()
    rows = []
    for pos, m in enumerate(ROW_RE.finditer(resp.text), start=1):
        identifier, submitted, age, submitter, priority, status = m.groups()
        rows.append({
            "position": pos,          # order on the page == order in the queue
            "identifier": identifier,
            "submitted": int(submitted),
            "age": age.strip(),
            "submitter": submitter.strip(),
            "priority": int(priority),
            "status": status.strip().lower(),
        })
    return rows, len(resp.content)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefix", default="repaircameras-",
                    help="identifier prefix that marks our items")
    ap.add_argument("--show", type=int, default=10,
                    help="how many of our queued items to list, oldest first")
    args = ap.parse_args()

    try:
        from internetarchive import get_session
    except ImportError:
        print("the `internetarchive` package isn't installed — run `uv sync`")
        return 1

    session = get_session()
    print(f"fetching {CATALOG_URL}?whereami=1 …")
    rows, nbytes = fetch_rows(session)
    if not rows:
        print("no task rows parsed. Either the queue is empty, the page layout has "
              "changed, or the login cookies in ia.ini have expired "
              "(`ia configure` refreshes them).")
        return 1

    ours = [r for r in rows if r["identifier"].startswith(args.prefix)]
    print(f"parsed {len(rows)} outstanding task(s) from {nbytes / 1e6:.1f}MB of HTML\n")

    if not ours:
        print(f"none of them are ours ({args.prefix}*) — nothing of ours is queued, "
              "so IA has worked through everything.")
        return 0

    positions = [r["position"] for r in ours]
    statuses = {}
    for r in ours:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    # Sorted by submission time, oldest first — NOT by queue position. The two
    # diverge once some uploads carry interactive priority: a newer item can sit
    # thousands of places earlier. The oldest is what tells you when the batch
    # starts clearing.
    oldest_first = sorted(ours, key=lambda r: r["submitted"])

    print(f"ours in the queue : {len(ours)} of {len(rows)} "
          f"({100 * len(ours) / len(rows):.1f}% of everything outstanding)")
    print(f"  by status       : " + ", ".join(f"{v} {k}" for k, v in sorted(statuses.items())))
    print(f"  by priority     : " + ", ".join(
        f"{v} at {k}" for k, v in sorted(Counter(r['priority'] for r in ours).items())))
    print(f"  queue positions : {min(positions)} – {max(positions)}")

    # --- how far has IA got, per priority? -------------------------------- #
    # Reported per priority rather than for one hardcoded level, because our
    # uploads no longer all land on the same queue: the interactive-priority
    # header puts newer ones somewhere else entirely, and comparing across
    # levels would be comparing against a queue our files aren't in.
    #
    # The age of what's currently RUNNING is the usable signal. Queue *position*
    # is not: IA doesn't run strictly in order, so the last-positioned running
    # task is usually one that jumped straight in having waited seconds.
    now = time.time()
    for prio in sorted({r["priority"] for r in ours}):
        mine = [r for r in ours if r["priority"] == prio]
        # Only WAITING tasks — a task IA has already started isn't waiting on
        # anything, so including it understates how far back our queue reaches
        # and makes the estimate below answer the wrong question.
        waiting = [r for r in mine if r["status"] == "waiting"]
        if not waiting:
            print(f"\npriority {prio} — {len(mine)} of ours, all already running")
            continue
        oldest = min(waiting, key=lambda r: r["submitted"])
        my_wait = hours_waiting(oldest, now)
        # Tasks at this priority sitting ahead of our oldest, split by status.
        # The split is the point: a task already running isn't work standing
        # between us and our turn, so a raw total overstates the wait. Other
        # priorities are excluded — they aren't queued against us at all.
        ahead = [r for r in rows
                 if r["position"] < oldest["position"]
                 and r["priority"] == prio]
        ahead_status = Counter(r["status"] for r in ahead)
        running = [r for r in rows
                   if r["priority"] == prio and r["status"] == "running"]
        live = [r for r in running if hours_waiting(r, now) < STUCK_HOURS]

        print(f"\npriority {prio} — {len(mine)} of ours"
              + (f" ({len(waiting)} waiting)" if len(waiting) != len(mine) else ""))
        print(f"  oldest still waiting: {oldest['age']} (#{oldest['position']})")
        print(f"  tasks ahead of it   : {len(ahead)} ("
              + ", ".join(f"{v} {k}" for k, v in sorted(ahead_status.items()))
              + ")")
        if not live:
            print(f"  nothing is running at {prio}, so there's no way to estimate.")
            continue
        waits = sorted(hours_waiting(r, now) for r in live)
        median = waits[len(waits) // 2]
        stuck = len(running) - len(live)
        print(f"  of {len(live)} live tasks at {prio}"
              + (f" (excluding {stuck} stuck >{STUCK_HOURS // 24}d)" if stuck else "")
              + ":")
        print(f"    waits: p25 {waits[len(waits) // 4]:.1f}h  median {median:.1f}h  "
              f"p75 {waits[3 * len(waits) // 4]:.1f}h")
        gap = median - my_wait
        if gap > 0:
            print(f"    IA is working through tasks submitted ~{median:.1f}h ago; "
                  f"ours is {my_wait:.1f}h old,")
            print(f"    so it is roughly {gap:.1f}h from being processed.")
        else:
            print(f"    ours ({my_wait:.1f}h) is already older than the median "
                  f"running task ({median:.1f}h) — it should start shortly.")

    if args.show:
        print(f"\noldest {min(args.show, len(ours))} of ours:")
        for r in oldest_first[:args.show]:
            print(f"  #{r['position']:<7} {r['status']:<9} {r['age']:<14} {r['identifier']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
