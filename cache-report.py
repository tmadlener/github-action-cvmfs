#!/usr/bin/env python3
"""Print a report of the contents of a CernVM-FS cache from (a copy of) its
quota database (cachedb).

Usage: cache-report.py <cachedb> [<target size in MB>]

The report contains the total size, the largest directories and which
directories would be kept if the cache is trimmed to the target size. Trimming
(cvmfs_talk cleanup) evicts the least recently used entries first, i.e. it
keeps the most recently used ones (and pinned ones).
"""

import sqlite3
import sys
from collections import defaultdict

FILE_CATALOG = 1
TOP_N = 25


def mb(size):
    """Format a size in bytes as MB"""
    return f"{size / 1024**2:9.1f} MB"


def prefix(path, depth):
    """Get the first depth components of a path as grouping key"""
    if not path or not path.startswith("/"):
        return path or "<no path>"
    return "/".join(path.split("/")[: depth + 1])


def print_top(title, entries, depth, total):
    """Print the largest directories (at the given depth) of the entries"""
    sizes = defaultdict(int)
    counts = defaultdict(int)
    for path, size in entries:
        key = prefix(path, depth)
        sizes[key] += size
        counts[key] += 1
    print(f"--- {title} (directories at depth {depth}, top {TOP_N}) ---")
    for key, size in sorted(sizes.items(), key=lambda kv: kv[1], reverse=True)[:TOP_N]:
        print(f"{mb(size)} {100 * size / max(total, 1):5.1f}% {counts[key]:7d} files  {key}")


def main():
    """Main"""
    cachedb = sys.argv[1]
    target_mb = int(sys.argv[2]) if len(sys.argv) > 2 else 0

    with sqlite3.connect(f"file:{cachedb}?mode=ro", uri=True) as conn:
        rows = conn.execute(
            "SELECT path, size, acseq, type, pinned FROM cache_catalog ORDER BY acseq DESC"
        ).fetchall()

    regular = [(path, size) for path, size, _, ftype, _ in rows if ftype != FILE_CATALOG]
    catalogs = [(path, size) for path, size, _, ftype, _ in rows if ftype == FILE_CATALOG]
    pinned = [(path, size) for path, size, _, _, pin in rows if pin]
    total = sum(size for _, size, *_ in rows)

    print("=== CernVM-FS cache contents ===")
    print(f"total:    {mb(total)} in {len(rows)} entries")
    print(f"regular:  {mb(sum(s for _, s in regular))} in {len(regular)} entries")
    print(f"catalogs: {mb(sum(s for _, s in catalogs))} in {len(catalogs)} entries")
    print(f"pinned:   {mb(sum(s for _, s in pinned))} in {len(pinned)} entries")

    for depth in (3, 5):
        print_top("largest directories", regular, depth, total)

    print("--- largest catalogs ---")
    for path, size in sorted(catalogs, key=lambda e: e[1], reverse=True)[:10]:
        print(f"{mb(size)}  {path}")

    if target_mb > 0:
        # Mimic the LRU cleanup: pinned entries stay, the rest is kept from the
        # most recently used one until the target size is reached
        budget = target_mb * 1024**2 - sum(s for _, s in pinned)
        kept = []
        for path, size, _, _, pin in rows:
            if pin:
                continue
            if size > budget:
                break
            budget -= size
            kept.append((path, size))
        kept_total = sum(s for _, s in kept)
        print(f"=== Most recently used entries kept when trimming to {target_mb} MB ===")
        print(f"kept (unpinned): {mb(kept_total)} in {len(kept)} entries")
        print_top("kept directories", kept, 5, kept_total)


if __name__ == "__main__":
    main()
