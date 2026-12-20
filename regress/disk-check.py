#!/usr/bin/env python3
"""Check a results DB's per-test server_disk / db_disks against the audited manifest.

The 2026-12-20 disk audit was computed on the analysis DB and exported to
regress/disk-expected/<server>.csv (set, test, server_disk, db_disks). After a
farm node runs its backfill steps (see pg-release-runs "Disk history
correction"), this confirms the node landed on the same answer before upload.

Tests newer than the manifest are counted but not checked (benchwarmer
stamped those). Exit status 1 on any mismatch or manifest test missing.

Uses $RESULTPSQL when set, else 'psql -d results'. From the checkout root:

  python3 regress/disk-check.py --server siren
  python3 regress/disk-check.py --server siren --write   # analysis DB only: refresh manifest
"""
import csv
import os
import shlex
import subprocess
import sys
from collections import defaultdict

MANIFEST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "disk-expected")
FIELDS = ["set", "test", "server_disk", "db_disks"]


def db_rows(server):
    psql = shlex.split(os.environ.get("RESULTPSQL", "psql -d results"))
    out = subprocess.run(
        psql + ["-AtF", "\t", "-c",
                "SELECT set, test, coalesce(server_disk,''), coalesce(db_disks,'') "
                f"FROM tests WHERE server='{server}' ORDER BY test"],
        check=True, capture_output=True, text=True).stdout
    rows = {}
    for line in out.splitlines():
        if line:
            s, t, disk, dev = line.split("\t")
            rows[int(t)] = {"set": int(s), "test": int(t), "server_disk": disk, "db_disks": dev}
    return rows


def write(server):
    os.makedirs(MANIFEST_DIR, exist_ok=True)
    path = os.path.join(MANIFEST_DIR, f"{server}.csv")
    rows = db_rows(server)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        for t in sorted(rows):
            w.writerow(rows[t])
    print(f"{server}: wrote {len(rows)} tests to {path}")


def check(server):
    path = os.path.join(MANIFEST_DIR, f"{server}.csv")
    with open(path, newline="") as f:
        expected = {int(r["test"]): r for r in csv.DictReader(f)}
    actual = db_rows(server)
    last = max(expected) if expected else 0

    bad = defaultdict(list)
    missing = []
    for t, e in sorted(expected.items()):
        a = actual.get(t)
        if a is None:
            missing.append(t)
            continue
        if a["server_disk"] != e["server_disk"]:
            bad[(int(e["set"]), "server_disk", e["server_disk"], a["server_disk"])].append(t)
        if sorted(a["db_disks"].split()) != sorted(e["db_disks"].split()):
            bad[(int(e["set"]), "db_disks", e["db_disks"], a["db_disks"])].append(t)
    newer = sum(1 for t in actual if t > last)

    print(f"{server}: {len(expected) - len(missing)} manifest tests checked, "
          f"{sum(len(v) for v in bad.values())} mismatches, {len(missing)} missing, "
          f"{newer} newer than manifest (unchecked)")
    for (s, col, want, got), tests in sorted(bad.items()):
        span = f"{tests[0]}" if len(tests) == 1 else f"{tests[0]}..{tests[-1]} ({len(tests)})"
        print(f"  set {s} {col}: expected '{want}' got '{got}'  tests {span}")
    if missing:
        print(f"  missing tests: {missing[:20]}{' ...' if len(missing) > 20 else ''}")
    return not bad and not missing


def main():
    args = sys.argv[1:]
    if "--server" not in args:
        sys.exit(__doc__)
    server = args[args.index("--server") + 1]
    if "--write" in args:
        write(server)
    else:
        sys.exit(0 if check(server) else 1)


if __name__ == "__main__":
    main()
