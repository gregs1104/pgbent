#!/usr/bin/env python3
"""Sub-second read/write MB/s for named BSD disks via IOKit (Darwin).

Use when iostat's 1s window misses short Blackmagic-style bursts.

  python3 util/darwin-disk-burst.py disk5 disk7
  python3 util/darwin-disk-burst.py -i 0.05 disk5 disk7
"""

from __future__ import annotations

import argparse
import re
import subprocess
import time


def snap(disks: set[str]) -> dict[str, tuple[int, int]]:
    """Map whole-disk BSD name -> (bytes_read, bytes_write) from IOKit."""
    out = subprocess.check_output(
        ["ioreg", "-c", "IOBlockStorageDriver", "-r", "-l"],
        text=True,
        errors="replace",
    )
    rows: dict[str, tuple[int, int]] = {}
    # Each IOBlockStorageDriver subtree: Statistics on the driver, BSD Name on child Media.
    for ch in re.split(r"\+-o IOBlockStorageDriver\b", out):
        mstat = re.search(r'"Statistics"\s*=\s*\{([^}]+)\}', ch)
        if not mstat:
            continue

        def num(key: str) -> int:
            m = re.search(rf'"{re.escape(key)}"=(\d+)', mstat.group(1))
            return int(m.group(1)) if m else 0

        r = num("Bytes (Read)")
        w = num("Bytes (Write)")
        # Prefer whole-disk names (disk5) over slices (disk5s2).
        names = re.findall(r'"BSD Name"\s*=\s*"(disk\d+)"', ch)
        for bsd in names:
            if bsd in disks:
                rows[bsd] = (r, w)
                break
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "-i",
        "--interval",
        type=float,
        default=0.1,
        help="sample interval seconds (default 0.1)",
    )
    ap.add_argument(
        "-n",
        "--count",
        type=int,
        default=0,
        help="samples to print (0 = until Ctrl-C)",
    )
    ap.add_argument("disks", nargs="+", help="BSD names, e.g. disk5 disk7")
    args = ap.parse_args()
    disks = set(args.disks)
    prev = snap(disks)
    missing = disks - set(prev)
    if missing:
        print(f"warning: no IOKit stats yet for: {' '.join(sorted(missing))}", flush=True)
    elif not prev:
        print("warning: no matching IOKit drivers", flush=True)

    hdr = ["t_ms"]
    for d in args.disks:
        hdr += [f"{d}_r_MBs", f"{d}_w_MBs"]
    hdr += ["sum_r_MBs", "sum_w_MBs"]
    print("\t".join(hdr), flush=True)

    t0 = time.time()
    n = 0
    try:
        while args.count == 0 or n < args.count:
            time.sleep(args.interval)
            cur = snap(disks)
            dt = args.interval
            cols = [str(int((time.time() - t0) * 1000))]
            sum_r = sum_w = 0.0
            for d in args.disks:
                if d in cur and d in prev:
                    r = (cur[d][0] - prev[d][0]) / dt / 1e6
                    w = (cur[d][1] - prev[d][1]) / dt / 1e6
                else:
                    r = w = 0.0
                sum_r += r
                sum_w += w
                cols += [f"{r:.1f}", f"{w:.1f}"]
            cols += [f"{sum_r:.1f}", f"{sum_w:.1f}"]
            print("\t".join(cols), flush=True)
            prev = cur
            n += 1
    except KeyboardInterrupt:
        print(file=__import__("sys").stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
