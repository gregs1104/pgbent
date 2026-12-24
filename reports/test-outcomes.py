#!/usr/bin/env python3
"""
Farm benchmark tests per year: good versus failed.

A test is "good" when its row was recorded. It is "failed" when its per-server
test number was used but no row exists (a gap in the numbering). Tests recorded
without per-second metrics count as good: those runs worked, and their metrics
did not survive import into the current schema (older archives, compatibility
breaks).

decade (the local dev box), friday and super are left out: their test numbers
are mostly "does this run now?" tests, not farm runs.

pony's jump from test 2099 (May 2023) to 2502 (July 2024) has no set in between.
That is unimported history, not failures, so it is not counted.

Re-apply regress/*-backfill.sql after any archive re-import first.
Milestone bubbles are hand-written below.

Usage:
  python3 reports/test-outcomes.py [output.png]     (default: test-outcomes.png)
  RESULTDB=results PSQL=psql python3 reports/test-outcomes.py
"""

import io
import os
import subprocess
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

SQL = """
COPY (
  WITH t AS (
    SELECT server, test, extract(year FROM start_time)::int AS year,
           EXISTS (SELECT 1 FROM test_metrics_data m
                   WHERE m.server = t.server AND m.test = t.test) AS has_metrics,
           EXISTS (SELECT 1 FROM timing x
                   WHERE x.server = t.server AND x.test = t.test) AS has_timing,
           CASE WHEN server = 'pony' AND test = 2502 THEN 0
                ELSE test - coalesce(lag(test) OVER (PARTITION BY server ORDER BY test), test - 1) - 1
           END AS gap_before
    FROM tests t
  )
  SELECT year, server,
         count(*) FILTER (WHERE has_metrics) AS with_metrics,
         count(*) FILTER (WHERE NOT has_metrics) AS no_metrics,
         count(*) FILTER (WHERE has_timing) AS with_timing,
         sum(gap_before) AS missing
  FROM t GROUP BY 1, 2 ORDER BY 1, 2
) TO STDOUT WITH CSV
"""

out = sys.argv[1] if len(sys.argv) > 1 else "test-outcomes.png"
csv = subprocess.run(
    [os.environ.get("PSQL", "psql"), "-X", "-d", os.environ.get("RESULTDB", "results"), "-c", SQL],
    check=True, capture_output=True, text=True).stdout
df = pd.read_csv(io.StringIO(csv),
                 names=["year", "server", "ok", "nometrics", "timing", "missing"])
df = df[~df.server.isin(["decade", "friday", "super"])]
df["failed"] = df["missing"]
df["ok"] += df["nometrics"]

y = df.groupby("year")[["ok", "failed"]].sum()

fig, ax = plt.subplots(figsize=(10, 5.5))
x = range(len(y))
ax.bar(x, y.ok, 0.7, color="#2ca02c", label="recorded good")
ax.bar(x, y.failed, 0.7, bottom=y.ok, color="#d62728", label="failed")
for i, yr in enumerate(y.index):
    attempted = y.ok[yr] + y.failed[yr]
    pct = 100 * y.ok[yr] / attempted
    ax.text(i, attempted + 60, f"{pct:.0f}% good\n{int(y.failed[yr])} failed",
            ha="center", va="bottom", fontsize=9)
ax.set_xticks(list(x), [str(v) for v in y.index])
ax.set_ylim(0, (y.ok + y.failed).max() * 1.15)
ax.set_ylabel("Tests")
ok, att = y.ok.sum(), (y.ok + y.failed).sum()
ax.set_title(f"Farm benchmark tests per year: {ok:,} good of {att:,} attempted ({100*ok/att:.0f}%)")
ax.legend(frameon=False, loc="upper right", fontsize=9)
ax.spines[["top", "right"]].set_visible(False)


def mark(x, ytext, ytip, text, ha, dx=0):
    ax.annotate(text, xy=(x, ytip), xytext=(x + (-0.42 if ha == "left" else dx), ytext),
                ha=ha, va="bottom", fontsize=8.5, color="#333333", family="monospace",
                multialignment="left",
                arrowprops=dict(arrowstyle="->", color="#333333"),
                bbox=dict(boxstyle="round,pad=0.3", fc="#fffbe6", ec="#999999"))


# x is the bar index (2020 = 0); positions were tuned by eye for 2020-2026.
mark(0, 2900, 2400, "M1 Release Week\n(Nov 2020)", "left")
mark(4, 4500, 4050, "June: 14900K bug confirmed\nJuly: PostGIS package bug\nAug:  BIOS fix fails, CPU dies\nOct:  OSM load under 4 hours", "center", dx=-0.25)
mark(5, 1500, 1000, "Oct:  PG18 GIN crash\nNov:  Fix verified", "center")
mark(6, 3700, 3250, "Nov:  Platform guides\nDec:  I/O Accounting", "center")
fig.tight_layout()
fig.savefig(out, dpi=150)
print(y.assign(attempted=y.ok + y.failed).to_string())
