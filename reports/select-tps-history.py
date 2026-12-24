#!/usr/bin/env python3
"""
Best pgbench SELECT TPS at scale 100 per processor over the farm's life.

Follows the 2020 M1 Release Week comparison forward. Older runs predate the
current connection faces (sockets / prepared), so this shows the general trend,
not a matched comparison. Each processor's best run is plotted at the date it ran.
super (EPYC smoke tests) and the R7 7800X3D are left out.

Usage:
  python3 reports/select-tps-history.py [output.png]     (default: select-tps-history.png)
  RESULTDB=results PSQL=psql python3 reports/select-tps-history.py
"""

import io
import os
import re
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_layout import LabelOffset, place_point_labels  # noqa: E402

SQL = r"""
COPY (
  SELECT s.server, s.test, s.script, s.clients, s.scale, s.tps,
         coalesce(s.conn, '') AS conn,
         CASE WHEN coalesce(nullif(s.cpu, ''), srv.server_cpu) = 'R9 7700X' THEN 'R7 7700X'
              ELSE coalesce(nullif(s.cpu, ''), srv.server_cpu) END AS cpu,
         t.start_time::date AS day
  FROM submission s
  JOIN tests t ON t.server = s.server AND t.test = s.test
  LEFT JOIN server srv ON srv.server = s.server
  WHERE s.script = 'select' AND s.scale = 100 AND s.tps > 0
    AND s.server NOT IN ('super')
) TO STDOUT WITH CSV
"""

out = sys.argv[1] if len(sys.argv) > 1 else "select-tps-history.png"
csv = subprocess.run(
    [os.environ.get("PSQL", "psql"), "-X", "-d", os.environ.get("RESULTDB", "results"), "-c", SQL],
    check=True, capture_output=True, text=True).stdout
df = pd.read_csv(io.StringIO(csv),
                 names=["server", "test", "script", "clients", "scale", "tps", "conn", "cpu", "day"],
                 parse_dates=["day"])
df = df[df.cpu.notna() & (df.cpu != "") & (df.cpu != "R7 7800X3D")]
SHORT = {"Apple M4 Max Studio": "M4 Max", "Apple M1 Pro": "M1 Pro", "Apple M1": "M1", "Apple M2": "M2 Air"}
best = df.sort_values("tps", ascending=False).groupby("cpu", as_index=False).first()
# The M2 Air's farm runs (breathe sets 1 and 5) ran cold, then heat-soaked: its best
# instrumented run is 104k TPS. Hand-run pgbench on the warm machine (-S -c 6 -j 1
# -T 30, PG 14.4, Jul 2022, from the M2 Air benchmark notes) sustained 183,453 TPS,
# so that figure replaces the farm best here.
best.loc[best.cpu == "Apple M2", "tps"] = 183453
best["name"] = best.cpu.replace(SHORT)
best["ktps"] = best.tps / 1e6
best = best.sort_values("day").reset_index(drop=True)
print(best[["name", "server", "clients", "conn", "ktps", "day"]].to_string())


def brand_color(cpu):
    if cpu.startswith("NVIDIA"):
        return "#76B900"
    if cpu.startswith("Apple"):
        return "#000000"
    if cpu.startswith("i"):
        return "#0071C5"
    return "#ED1C24"


best["color"] = best.cpu.map(brand_color)

fig, ax = plt.subplots(figsize=(11, 6.5))
# Record line: best TPS any processor had reached by each date.
rec = best.copy()
rec["record"] = rec.ktps.cummax()
ax.step(rec.day, rec.record, where="post", color="#999999", linewidth=1.4, linestyle="--", zorder=1)
ax.scatter(best.day, best.ktps, c=best.color, s=110, edgecolor="white", linewidth=1.2, zorder=3)
ax.set_ylim(0, best.ktps.max() * 1.1)
ax.set_xlim(best.day.min() - pd.Timedelta(days=90), best.day.max() + pd.Timedelta(days=150))
ax.xaxis.set_major_locator(mdates.YearLocator())
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.set_ylabel("Best SELECT transactions per second")
ax.set_yticks([0, 0.5, 1.0, 1.5, 2.0])
ax.set_yticklabels(["0", "500K", "1 million", "1.5 million", "2 million"])
ax.axhline(1.0, color="#bbbbbb", linewidth=1.0, zorder=0)
ax.axhline(2.0, color="#bbbbbb", linewidth=1.0, zorder=0)
ax.set_title("Best single socket pgbench SELECT TPS at scale 100 by processor, 2020-2026")
ax.grid(True, axis="y", linestyle="--", alpha=0.35)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()

xs = mdates.date2num(best.day)
place_point_labels(ax, best.name, xs, best.ktps, best.color, 9.5,
                   overrides={
                       "i5-13600K": LabelOffset(-9, -5, ha="right", va="top"),
                       "i7-4770HQ": LabelOffset(-9, 0, ha="right", va="center"),
                       "i5-10210U": LabelOffset(4, 14, ha="center", va="bottom"),
                       "i9-9980HK": LabelOffset(9, 0, ha="left", va="center"),
                       "M1": LabelOffset(9, -2, ha="left", va="center"),
                       "M1 Pro": LabelOffset(6, 8, ha="left", va="bottom"),
                       "M2 Air": LabelOffset(9, -4, ha="left", va="center"),
                   })
fig.savefig(out, dpi=150)
