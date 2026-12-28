#!/usr/bin/env python3
"""Extract one batch of pieces from plan.json and upload each to a GitHub release.

One piece at a time: extract -> upload -> delete, so the disk never holds more than one
piece (< 2 GB). Pieces already in the release are skipped, so a rerun resumes.

  world/cut.py <plan.json> <pmtiles binary> <release tag> <batch index> <batch count>
Needs GH_TOKEN and GITHUB_REPOSITORY (set by GitHub Actions) and the gh CLI.
"""
import json
import os
import subprocess
import sys
import tempfile


def batches(pieces, count):
    """Greedy split by size so every batch moves about the same number of bytes."""
    out = [[] for _ in range(count)]
    load = [0.0] * count
    for p in sorted(pieces, key=lambda p: -p["mb"]):
        i = load.index(min(load))
        out[i].append(p)
        load[i] += p["mb"]
    return out


def existing_assets(repo, tag):
    r = subprocess.run(["gh", "release", "view", tag, "-R", repo, "--json", "assets",
                        "-q", ".assets[].name"], capture_output=True, text=True, check=True)
    return set(r.stdout.split())


def main():
    plan_path, binary, tag, index, count = sys.argv[1:6]
    plan = json.load(open(plan_path))
    repo = os.environ["GITHUB_REPOSITORY"]
    mine = batches(plan["pieces"], int(count))[int(index)]
    done = existing_assets(repo, tag)
    print(f"batch {index}/{count}: {len(mine)} pieces, {sum(p['mb'] for p in mine) / 1000:.1f} GB", flush=True)
    work = tempfile.mkdtemp()
    for p in mine:
        if p["file"] in done:
            print(f"skip {p['file']} (already uploaded)", flush=True)
            continue
        path = os.path.join(work, p["file"])
        bbox = ",".join(str(v) for v in p["bbox"])
        subprocess.run([binary, "extract", plan["source"], path, "--bbox=" + bbox,
                        "--download-threads=8", "--quiet"], check=True)
        size = os.path.getsize(path)
        if size >= 2 * 1024 ** 3:
            sys.exit(f"{p['file']} is {size} bytes, over the 2 GiB release asset limit")
        for attempt in range(3):
            if subprocess.run(["gh", "release", "upload", tag, path, "-R", repo, "--clobber"]).returncode == 0:
                break
        else:
            sys.exit(f"upload failed: {p['file']}")
        os.remove(path)
        print(f"done {p['file']} {size / 1e6:.0f} MB", flush=True)


if __name__ == "__main__":
    main()
