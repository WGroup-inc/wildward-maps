#!/usr/bin/env python3
"""Split the Protomaps world build into pieces small enough for GitHub Releases.

Walks a tile quadtree from a z4 grid: a tile whose extract would be larger than --max-mb is
replaced by its four children. Sizes come from `pmtiles extract --dry-run`, which reads
only the archive directories, so planning downloads a few hundred MB at most.

  world/plan.py <source url> <pmtiles binary> <out plan.json> [--max-mb 1800]

plan.json: {"source": url, "pieces": [{"z","x","y","bbox","file","mb"}...]}
A piece covers exactly its tile; the app finds the piece for a position by walking
the same quadtree (see world.json written by manifest.py).
"""
import argparse
import json
import math
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

EPS = 1e-6  # keep a bbox just inside its tile so neighbours' edge tiles are not pulled in
MAX_LAT = 85.0511


def tile_bbox(z, x, y):
    n = 2 ** z
    def lat(t):
        return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * t / n))))
    west, east = x / n * 360 - 180, (x + 1) / n * 360 - 180
    north, south = lat(y), lat(y + 1)
    return [round(west + EPS, 7), round(max(south, -MAX_LAT) + EPS, 7),
            round(east - EPS, 7), round(min(north, MAX_LAT) - EPS, 7)]


SIZE_RE = re.compile(r"archive size of ([\d.]+) (B|kB|KB|MB|GB|TB)")
UNIT = {"B": 1e-6, "kB": 1e-3, "KB": 1e-3, "MB": 1, "GB": 1e3, "TB": 1e6}


def dry_run_mb(binary, source, bbox):
    out = subprocess.run(
        [binary, "extract", source, "/dev/null", "--dry-run",
         "--bbox=" + ",".join(str(v) for v in bbox)],
        capture_output=True, text=True, timeout=900)
    text = out.stdout + out.stderr
    m = SIZE_RE.search(text)
    if not m:
        if "no tiles" in text.lower() or "0 tiles" in text:
            return 0.0
        raise RuntimeError(f"dry run failed for {bbox}: {text[-500:]}")
    return float(m.group(1)) * UNIT[m.group(2)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("binary")
    ap.add_argument("out")
    ap.add_argument("--max-mb", type=float, default=1800)
    ap.add_argument("--base-zoom", type=int, default=4)
    ap.add_argument("--threads", type=int, default=12)
    a = ap.parse_args()

    # Dry runs over huge areas (z0-z3) are very slow, so start from the z<base> grid,
    # split tiles that are too big, then merge groups of four small siblings back upward.
    bz = a.base_zoom
    frontier = [(bz, x, y) for x in range(2 ** bz) for y in range(2 ** bz)]
    leaves = {}
    with ThreadPoolExecutor(a.threads) as pool:
        while frontier:
            sizes = list(pool.map(lambda t: dry_run_mb(a.binary, a.source, tile_bbox(*t)), frontier))
            nxt = []
            for t, mb in zip(frontier, sizes):
                if mb > a.max_mb and t[0] < 12:
                    z, x, y = t
                    nxt += [(z + 1, 2 * x + dx, 2 * y + dy) for dy in (0, 1) for dx in (0, 1)]
                else:
                    leaves[t] = mb
            print(f"level done: {len(leaves)} leaves, {len(nxt)} to split", file=sys.stderr, flush=True)
            frontier = nxt

    # Merge upward: four sibling leaves whose sizes add up under the limit become their parent.
    # The sum slightly overestimates the parent (low zooms are shared), which is safe.
    # Stop at z3: extracts over bigger tiles are very slow.
    for z in range(max(t[0] for t in leaves), 3, -1):
        parents = {(z - 1, x // 2, y // 2) for (lz, x, y) in leaves if lz == z}
        for (pz, px, py) in parents:
            kids = [(z, 2 * px + dx, 2 * py + dy) for dy in (0, 1) for dx in (0, 1)]
            if all(k in leaves for k in kids) and sum(leaves[k] for k in kids) <= a.max_mb:
                leaves[(pz, px, py)] = sum(leaves.pop(k) for k in kids)

    pieces = [{"z": z, "x": x, "y": y, "bbox": tile_bbox(z, x, y),
               "file": f"w-{z}-{x}-{y}.pmtiles", "mb": round(mb, 1)}
              for (z, x, y), mb in leaves.items() if mb > 0]
    pieces.sort(key=lambda p: (p["z"], p["x"], p["y"]))
    json.dump({"source": a.source, "max_mb": a.max_mb, "pieces": pieces},
              open(a.out, "w"), indent=1)
    total = sum(p["mb"] for p in pieces)
    print(f"{len(pieces)} pieces, {total / 1000:.1f} GB, largest {max(p['mb'] for p in pieces):.0f} MB",
          file=sys.stderr)


if __name__ == "__main__":
    main()
