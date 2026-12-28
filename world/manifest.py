#!/usr/bin/env python3
"""Write world.json, the list the app reads to find which piece holds a position.

  world/manifest.py <plan.json> <release tag> <out world.json>

Uses the real asset sizes from the release and fails if a planned piece is missing.
Lookup in the app: for each piece zoom z (few distinct values), compute the tile
x = floor((lon + 180) / 360 * 2^z), y from lat (Web Mercator), and check "z/x/y" in pieces.
"""
import json
import os
import subprocess
import sys


def main():
    plan_path, tag, out = sys.argv[1:4]
    plan = json.load(open(plan_path))
    repo = os.environ["GITHUB_REPOSITORY"]
    r = subprocess.run(["gh", "release", "view", tag, "-R", repo, "--json", "assets",
                        "-q", ".assets[] | [.name, .size] | @tsv"],
                       capture_output=True, text=True, check=True)
    sizes = {n: int(s) for n, s in (line.split("\t") for line in r.stdout.splitlines())}
    missing = [p["file"] for p in plan["pieces"] if p["file"] not in sizes]
    if missing:
        sys.exit(f"{len(missing)} pieces missing from {tag}: {missing[:10]}")
    world = {
        "version": 1,
        "schema": "protomaps-v4",
        "maxzoom": 15,
        "source": plan["source"],
        "baseUrl": f"https://github.com/{repo}/releases/download/{tag}/",
        "attribution": "© OpenStreetMap contributors (ODbL), Protomaps",
        "pieces": [{"z": p["z"], "x": p["x"], "y": p["y"], "file": p["file"], "bytes": sizes[p["file"]]}
                   for p in plan["pieces"]],
    }
    json.dump(world, open(out, "w"), separators=(",", ":"))
    print(f"{len(world['pieces'])} pieces, {sum(sizes[p['file']] for p in plan['pieces']) / 1e9:.1f} GB")


if __name__ == "__main__":
    main()
