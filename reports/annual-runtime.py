#!/usr/bin/env python3
"""
Recorded test runtime per year, stacked by the processor that ran each test.

Reads tests.server_cpu and end_time - start_time from the results database
with psql. decade (the local dev box) and friday (the M4 Max laptop) are included, super is not;
tests without a CPU stamp or with a missing/negative duration are skipped, so
re-apply regress/*-backfill.sql after any archive re-import first.
Milestone bubbles are hand-written below.

Usage:
  python3 reports/annual-runtime.py [output.png]     (default: annual-runtime.png)
  RESULTDB=results PSQL=psql python3 reports/annual-runtime.py
"""

import io
import os
import re
import subprocess
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

SQL = """
COPY (
  SELECT extract(year FROM start_time)::int AS year,
         CASE WHEN server_cpu = 'R9 7700X' THEN 'R7 7700X'
              WHEN server = 'friday' THEN 'Apple M4 Max Laptop'
              ELSE server_cpu END AS cpu,
         count(*) AS tests,
         round(sum(extract(epoch FROM end_time - start_time)) / 86400, 2) AS days
  FROM tests
  WHERE end_time > start_time
    AND server <> 'super'
    AND coalesce(server_cpu, '') <> ''
    AND server_cpu <> 'R7 7800X3D'
  GROUP BY 1, 2 ORDER BY 1, 2
) TO STDOUT WITH CSV
"""

out = sys.argv[1] if len(sys.argv) > 1 else "annual-runtime.png"
csv = subprocess.run(
    [os.environ.get("PSQL", "psql"), "-X", "-d", os.environ.get("RESULTDB", "results"), "-c", SQL],
    check=True, capture_output=True, text=True).stdout
df = pd.read_csv(io.StringIO(csv), names=["year", "cpu", "tests", "days"])

pv = df.pivot_table(index="year", columns="cpu", values="days", aggfunc="sum").fillna(0)
pv = pv[pv.sum().sort_values(ascending=False).index]
# Each processor keeps the tab20 color it gets by total runtime, then stack and
# legend are re-sorted like reports/annual-runtime-inline.py: AMD, Intel, Apple,
# NVIDIA, then by model number.
palette = plt.get_cmap("tab20").colors
colors = {cpu: palette[i % len(palette)] for i, cpu in enumerate(pv.columns)}
BRAND_ORDER = {"AMD": 0, "Intel": 1, "Apple": 2, "NVIDIA": 3}


def brand(cpu):
    if cpu.startswith("NVIDIA"):
        return "NVIDIA"
    if cpu.startswith("Apple"):
        return "Apple"
    return "Intel" if cpu.startswith("i") else "AMD"


def stack_key(cpu):
    nums = re.findall(r"\d+", cpu)
    return (BRAND_ORDER[brand(cpu)], int(nums[-1]) if nums else 0, cpu)


pv = pv[sorted(pv.columns, key=stack_key)]
tests = df.groupby("year")["tests"].sum()
total = pv.sum(axis=1)

fig, ax = plt.subplots(figsize=(12.5, 5.8))
pv.plot(kind="bar", stacked=True, ax=ax, width=0.7, color=[colors[c] for c in pv.columns])
for i, y in enumerate(pv.index):
    ax.text(i, total[y] + 0.6, f"{total[y]:.0f} days\n{tests[y]:,} tests",
            ha="center", va="bottom", fontsize=9)
ax.set_ylim(0, total.max() * 1.18)
ax.set_xlabel("")
ax.set_ylabel("Recorded test runtime (days)")
ax.set_xticklabels([str(y) for y in pv.index], rotation=0)
ax.set_title(f"pgbent Lab Runtime {pv.index.min()}-{pv.index.max()}: {total.sum():.0f} days total")
ax.legend(title="processor", frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=9)
ax.spines[["top", "right"]].set_visible(False)


def mark(x, ytext, ytip, text, ha, dx=0):
    ax.annotate(text, xy=(x, ytip), xytext=(x + (-0.42 if ha == "left" else dx), ytext),
                ha=ha, va="bottom", fontsize=8.5, color="#333333", family="monospace",
                multialignment="left",
                arrowprops=dict(arrowstyle="->", color="#333333"),
                bbox=dict(boxstyle="round,pad=0.3", fc="#fffbe6", ec="#999999"))


# x is the bar index (2020 = 0); positions were tuned by eye for 2020-2026.
mark(0, 14, 6.2, "M1 Release Week\n(Nov 2020)", "left")
mark(4, 41, 35, "June: 14900K bug confirmed\nJuly: PostGIS package bug\nAug:  BIOS fix fails, CPU dies\nOct:  OSM load under 4 hours", "center", dx=0.25)
mark(5, 28, 25.5, "Oct:  PG18 GIN crash\nNov:  Fix verified", "center")
mark(6, 43, 40, "Nov:  Platform guides\nDec:  I/O Accounting", "center", dx=-0.15)

fig.tight_layout()
fig.savefig(out, dpi=150)
print(total.round(1).to_string())
