#!/usr/bin/env python3
"""
Recorded test runtime per year, stacked by the processor that ran each test.
Inline-label variant: no legend, brand-colored (AMD red, Intel blue, Apple black,
NVIDIA green), segments grouped by brand, names written in the bars when they fit.
The legend/multicolor version is reports/annual-runtime.py.

Reads tests.server_cpu and end_time - start_time from the results database
with psql. decade (the local dev box) and friday (the M4 Max laptop) are included, super is not;
tests without a CPU stamp or with a missing/negative duration are skipped, so
re-apply regress/*-backfill.sql after any archive re-import first.
Milestone bubbles are hand-written below.

Usage:
  python3 reports/annual-runtime-inline.py [output.png]     (default: annual-runtime-inline.png)
  RESULTDB=results PSQL=psql python3 reports/annual-runtime-inline.py
"""

import io
import re
import os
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

out = sys.argv[1] if len(sys.argv) > 1 else "annual-runtime-inline.png"
csv = subprocess.run(
    [os.environ.get("PSQL", "psql"), "-X", "-d", os.environ.get("RESULTDB", "results"), "-c", SQL],
    check=True, capture_output=True, text=True).stdout
df = pd.read_csv(io.StringIO(csv), names=["year", "cpu", "tests", "days"])

SHORT = {"Apple M4 Max Studio": "M4 Max", "Apple M4 Max Laptop": "M4 Max laptop", "Apple M1 Pro": "M1 Pro", "Apple M1": "M1"}
df["cpu"] = df["cpu"].replace(SHORT)
pv = df.pivot_table(index="year", columns="cpu", values="days", aggfunc="sum").fillna(0)
pv = pv[pv.sum().sort_values(ascending=False).index]
tests = df.groupby("year")["tests"].sum()
total = pv.sum(axis=1)

# Brand colors from the "OSM Score vs Total Power Use" chart (reports/osm-leaderboard.py
# cpu_color), except every Ryzen gets AMD red: the point here is the family mix.
def brand_color(cpu):
    if cpu.startswith("NVIDIA"):
        return "#76B900"
    if cpu.startswith(("Apple", "M1", "M4")):
        return "#000000"
    if cpu.startswith("i"):
        return "#0071C5"
    if cpu.startswith("R"):
        return "#ED1C24"
    return "#333333"


colors = {cpu: brand_color(cpu) for cpu in pv.columns}

fig, ax = plt.subplots(figsize=(11, 6))
width = 0.8
BRAND_ORDER = {"#ED1C24": 0, "#0071C5": 1, "#000000": 2, "#76B900": 3}


def stack_key(cpu):
    nums = re.findall(r"\d+", cpu)
    return (BRAND_ORDER.get(colors[cpu], 9), int(nums[-1]) if nums else 0, cpu)


segments = []
for i, y in enumerate(pv.index):
    bottom = 0.0
    for cpu in sorted((c for c in pv.columns if pv.at[y, c] > 0), key=stack_key):
        v = pv.at[y, cpu]
        bar = ax.bar(i, v, width, bottom=bottom, color=colors[cpu],
                     edgecolor="white", linewidth=1.2)[0]
        segments.append((bar, cpu))
        bottom += v
for i, y in enumerate(pv.index):
    ax.text(i, total[y] + 0.6, f"{total[y]:.0f} days\n{tests[y]:,} tests",
            ha="center", va="bottom", fontsize=9)
ax.set_ylim(0, total.max() * 1.18)
ax.set_xlim(-0.6, len(pv.index) - 0.4)
ax.set_ylabel("Recorded test runtime (days)")
ax.set_xticks(range(len(pv.index)), [str(y) for y in pv.index])
ax.set_title(f"pgbent Lab Runtime {pv.index.min()}-{pv.index.max()}: {total.sum():.0f} days total")
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()

# Name each segment inside its bar when the text fits; small slices go unlabeled.
renderer = fig.canvas.get_renderer()
for bar, cpu in segments:
    box = bar.get_window_extent(renderer)
    cx, cy = bar.get_x() + bar.get_width() / 2, bar.get_y() + bar.get_height() / 2
    for size in (8.5, 7):
        t = ax.text(cx, cy, cpu, ha="center", va="center", fontsize=size, color="white",
                    fontweight="bold", alpha=0.0)
        tb = t.get_window_extent(renderer)
        if tb.width * 1.1 + 6 <= box.width and tb.height + 2 <= box.height:
            t.set_alpha(1.0)
            break
        t.remove()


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

fig.savefig(out, dpi=150)
print(total.round(1).to_string())
