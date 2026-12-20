#!/usr/bin/env python3
"""Emit SQL that sets tests.db_disks from each test's pg_settings.txt mounts.

The busiest-device guess in regress/db-disks-backfill.sql is wrong for runs
that barely touch disk (in-RAM SELECT / hot ClickBench sets land on the root
log disk) and breaks whenever Linux renumbers nvme devices mid-set across a
reboot. results/<server>/<test>/pg_settings.txt records the mount table on
every test, so drives can be followed per test by mount name:

  1. Remote-server (client-only) tests: header line 'Server S, client C' has
     S != C -> db_disks = 'none', so write_internals leaves disk MB/s NULL
     instead of reporting the client machine's root disk.
  2. Newer runs with pgbent_tune info: 'Data directory filesystem:' names the
     exact backing /dev/nvmeXnYpZ directly (covers twilight sets 165+ across
     /fury0 vs /fury1 without hardcoding set numbers).
  3. Historical sets: TIMELINES maps (first_set, last_set) -> mount list.

Run from the checkout root (reads results/<server>/<test>/). Queries the
results DB with $RESULTPSQL when set, else 'psql -d results'. On a farm node:

  source ./config
  export RESULTPSQL="psql -h $RESULTHOST -U $RESULTUSER -p $RESULTPORT -d $RESULTDB"
  python3 regress/db-disks-from-mounts.py --server siren --check
  python3 regress/db-disks-from-mounts.py --server siren | $RESULTPSQL

  python3 regress/db-disks-from-mounts.py | psql -d results
  python3 regress/db-disks-from-mounts.py --check
  python3 regress/db-disks-from-mounts.py --server twilight --check
"""
import os
import re
import shlex
import subprocess
import sys

TIMELINES = {
    "rising": [
        # Sets 3-61 predate pg_settings.txt (no mount table); they keep the
        # busiest-device guess from regress/db-disks-backfill.sql.
        (62, 67, ["/rocket"]),            # Sabrent Rocket 4 Plus 2TB (nvme2n1)
        (68, 10**6, ["/inland"]),         # Inland Performance 2TB; /rocket gone from set 68 on.
                                          # Includes sets 75-78 (named Rocket, but /inland
                                          # nvme0n1 at Inland-class 4.0-4.4 GB/s) and the
                                          # CRL sets 96-98 (CPU studies; / vs /inland traffic
                                          # there is incidental).
    ],
    "siren": [
        (1, 3, ["/sk41"]),
        (4, 7, ["/fire4tb"]),             # FireCuda 530; OSM nodes on /sk41 from set 5
        (8, 33, ["/sk41"]),
        (34, 34, ["/crucial"]),           # Crucial T705 2TB
        (35, 48, ["/sk41"]),
        (49, 49, ["/sk41", "/fire4tb"]),  # one-off: pg_wal on the FireCuda
        (50, 54, ["/sk41"]),
        (55, 57, ["/fire4tb"]),
        (58, 10**6, ["/sk51"]),
    ],
    "twilight": [
        (1, 50, ["/fire4tb"]),            # FireCuda 530; OSM nodes on /rocket from set 5
        (51, 52, ["/rocket"]),            # Sabrent Rocket 4 Plus 2TB (DB + nodes)
        (53, 75, ["/"]),                  # scale-100 SELECT; PGDATA on / (/sk41 had 0 I/O)
        (76, 98, ["/crucial"]),           # Crucial T705 2TB
        (100, 102, ["/sk41"]),
        (104, 104, ["/sk41"]),
        (105, 105, ["/fire"]),            # Crucial T705 swapped into /fire mountpoint
        (106, 106, ["/sk41"]),
        (107, 111, ["/fire"]),            # Crucial T705 on /fire (/sk41 removed)
        (113, 113, ["/fury0"]),
        (116, 166, ["/fury1"]),
        (167, 10**6, ["/fury0"]),         # fallback if Data directory filesystem absent
    ],
}


def mounts_for(server, set_no):
    for lo, hi, m in TIMELINES.get(server, []):
        if lo <= set_no <= hi:
            return m
    return None


def device_of(source):
    m = re.match(r"/dev/(nvme\d+n\d+)(?:p\d+)?$", source)
    if m:
        return m.group(1)
    m = re.match(r"/dev/(sd[a-z]+)\d*$", source)
    return m.group(1) if m else None


def parse_pg_settings(path):
    """Return (is_client_only, direct_dev_or_None, mount_to_dev)."""
    client_only = False
    direct_dev = None
    table = {}
    lines = open(path, errors="replace").read().splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        m = re.match(r"^Server (\S+), client (\S+)$", s)
        if m:
            sh, ch = m.group(1), m.group(2)
            if sh != ch and sh not in ("localhost", "127.0.0.1", "::1"):
                client_only = True
            continue
        if s == "Data directory filesystem:" and i + 2 < len(lines):
            # Next line is 'TARGET SOURCE FSTYPE OPTIONS', then '/fury0 /dev/nvme1n1p1 ...'
            parts = lines[i + 2].split()
            if len(parts) >= 2:
                direct_dev = device_of(parts[1])
            continue
        m = re.match(r"(/dev/\S+) on (/\S*) type (?:ext4|xfs|btrfs|f2fs)\b", s)
        if m and "snap" not in m.group(2) and not m.group(2).startswith("/boot"):
            dev = device_of(m.group(1))
            if dev and m.group(2) not in table:
                table[m.group(2)] = dev
    return client_only, direct_dev, table


def tests(server):
    out = subprocess.run(
        shlex.split(os.environ.get("RESULTPSQL", "psql -d results")) + ["-Atc",
         "SELECT set, test, coalesce(db_disks,'') FROM tests "
         f"WHERE server='{server}' ORDER BY test"],
        check=True, capture_output=True, text=True).stdout
    for line in out.splitlines():
        if not line:
            continue
        s, t, db = line.split("|")
        yield int(s), int(t), db


def resolve_server(server):
    updates, same, skipped = [], 0, 0
    for set_no, test, current in tests(server):
        path = f"results/{server}/{test}/pg_settings.txt"
        if not os.path.exists(path):
            skipped += 1
            continue
        client_only, direct_dev, table = parse_pg_settings(path)
        if client_only:
            new = "none"
        elif direct_dev:
            new = direct_dev
        else:
            want_mounts = mounts_for(server, set_no)
            if want_mounts is None:
                skipped += 1
                continue
            devs = [table.get(x) for x in want_mounts]
            if None in devs:
                skipped += 1
                continue
            new = " ".join(sorted(set(devs)))
        if sorted(current.split()) == sorted(new.split()):
            same += 1
        else:
            updates.append((server, test, new))
    sys.stderr.write(
        f"{server}: {same} already right, {len(updates)} to change, "
        f"{skipped} skipped (missing pg_settings.txt or mount)\n"
    )
    return updates


def main():
    args = sys.argv[1:]
    check = "--check" in args
    servers = list(TIMELINES)
    if "--server" in args:
        idx = args.index("--server")
        servers = [args[idx + 1]]
    all_updates = []
    for srv in servers:
        all_updates.extend(resolve_server(srv))
    if check or not all_updates:
        return
    print("BEGIN;")
    for srv, test, new in all_updates:
        print(f"UPDATE tests SET db_disks='{new}' WHERE server='{srv}' AND test={test};")
    print("COMMIT;")


if __name__ == "__main__":
    main()
