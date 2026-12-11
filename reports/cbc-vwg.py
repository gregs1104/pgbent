#!/usr/bin/env python3
"""CBC Ver/W/G score charts from submission (via reports/cbc-vwg.sql).

X axis: Ver/W/G labels sorted by version, workers, gather — one combined
batch/atomicity-size face (not three independent axes). Series: servers.
Writes a 3-panel summary plus one focused chart per read/write stage
(selectr / CLUSTER / VACUUM) so each step gets the full plot height.

  MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-vwg.py
  psql -d results -f reports/cbc-vwg.sql   # table only
"""

from __future__ import annotations

import argparse
import io
import os
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.ticker import MultipleLocator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pg18_style import LEADERBOARD_LEGEND_FONTSIZE, use_pg18_style

REPO = Path(__file__).resolve().parents[1]
SQL_PATH = REPO / "reports" / "cbc-vwg.sql"
OUT_DIR = REPO / "docs" / "images"
OUT_SUMMARY = OUT_DIR / "cbc-vwg.png"
STAGE_OUT = {
    "r": OUT_DIR / "cbc-vwg-selectr.png",
    "c": OUT_DIR / "cbc-vwg-cluster.png",
    "v": OUT_DIR / "cbc-vwg-vacuum.png",
}
DEFAULT_CONN = os.environ.get("RESULTS_CONN", "dbname=results")

# Legend order for this board: NVIDIA → Intel → AMD → Mac.
SERVERS = ("court", "twilight", "siren", "mac")
# Same CPU labels and manufacturer colors as the leaderboard / history charts.
CPU_LABEL = {
    "twilight": "i5-13600K",
    "siren": "R5 9600X",
    "court": "NVIDIA P4242",
    "mac": "Apple M4 Max",
}
SERVER_COLORS = {
    "twilight": "#0071C5",  # Intel
    "siren": "#FF7F50",  # AMD R5 9600X coral
    "court": "#76B900",  # NVIDIA
    "mac": "#000000",  # Apple
}
SERVER_MARKERS = {
    "twilight": "D",
    "siren": "s",
    "court": "o",
    "mac": "^",
}
STAGE_COLS = (
    ("r", "selectr (read)"),
    ("c", "CLUSTER"),
    ("v", "VACUUM"),
)


def sql_body(path: Path) -> str:
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.lstrip()
        if stripped.startswith("--") or stripped.startswith("\\"):
            continue
        lines.append(line)
    return "\n".join(lines).strip().rstrip(";")


def fetch_wide(sql_path: Path, conn: str) -> pd.DataFrame:
    query = sql_body(sql_path)
    proc = subprocess.run(
        [
            "psql",
            conn,
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            f"COPY ({query}) TO STDOUT WITH CSV HEADER",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(proc.stderr.strip() or f"psql failed ({proc.returncode})")
    df = pd.read_csv(io.StringIO(proc.stdout))
    if df.empty:
        raise SystemExit(f"No rows from {sql_path}")
    return df


def print_wide(df: pd.DataFrame) -> None:
    show = df.drop(columns=["ver", "w", "g"], errors="ignore")
    print(show.to_string(index=False, na_rep=""))


def _prepare(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str], list[int]]:
    work = df.sort_values(by=["ver", "w", "g"], ascending=True, na_position="first")
    labels = work["vwg"].tolist()
    x = list(range(len(labels)))
    return work, labels, x


def _draw_stage(
    ax: Axes,
    work: pd.DataFrame,
    x: list[int],
    suffix: str,
    *,
    with_labels: bool,
) -> None:
    for server in SERVERS:
        col = f"{server}_{suffix}"
        if col not in work.columns:
            continue
        ys = pd.to_numeric(work[col], errors="coerce")
        mask = ys.notna()
        if not mask.any():
            continue
        # Connect across unmapped Ver/W/G slots — those gaps were skipped
        # because they were expected to line up with the neighbors.
        ax.plot(
            [xi for xi, ok in zip(x, mask) if ok],
            ys[mask].tolist(),
            marker=SERVER_MARKERS[server],
            linewidth=2.0,
            markersize=9,
            color=SERVER_COLORS[server],
            label=CPU_LABEL[server] if with_labels else None,
        )
    ax.set_ylabel("GB/s")
    ax.yaxis.set_major_locator(MultipleLocator(1))
    ax.grid(True, which="major", linestyle="--", alpha=0.35)


def _apply_ylim(ax: Axes, work: pd.DataFrame, suffix: str) -> None:
    """selectr / CLUSTER crop the empty 0–5 GB/s band; VACUUM keeps 0."""
    if suffix in ("r", "c"):
        vals = []
        for server in SERVERS:
            col = f"{server}_{suffix}"
            if col in work.columns:
                vals.extend(
                    pd.to_numeric(work[col], errors="coerce").dropna().tolist()
                )
        top = max(vals) * 1.05 if vals else 15
        ax.set_ylim(5, top)
    else:
        ax.set_ylim(bottom=0)
    # Re-assert 1 GB/s ticks after ylim changes (AutoLocator would reopen ~2 GB gaps).
    ax.yaxis.set_major_locator(MultipleLocator(1))


def _legend_lower_left(ax: Axes, *, fontsize: float = LEADERBOARD_LEGEND_FONTSIZE) -> None:
    handles, leg_labels = ax.get_legend_handles_labels()
    ax.legend(
        handles,
        leg_labels,
        loc="lower left",
        ncol=3,
        frameon=False,
        fontsize=fontsize,
    )


def plot_summary(df: pd.DataFrame, out: Path) -> None:
    use_pg18_style()
    work, labels, x = _prepare(df)

    fig, axes = plt.subplots(3, 1, figsize=(12.5, 11.0), sharex=True)
    for ax_i, (ax, (suffix, title)) in enumerate(zip(axes, STAGE_COLS)):
        _draw_stage(ax, work, x, suffix, with_labels=(ax_i == 0))
        ax.set_title(title, loc="left", pad=8)
        _apply_ylim(ax, work, suffix)

    axes[-1].set_xticks(x)
    axes[-1].set_xticklabels(labels, rotation=40, ha="right")
    axes[-1].set_xlabel("Ver / workers / gather")
    _legend_lower_left(axes[0])
    fig.suptitle("CBC durable full pipeline — Ver/W/G by server", y=0.995)
    fig.tight_layout()
    # Re-assert after layout so the 5 GB/s floor sticks on every panel.
    for ax, (suffix, _) in zip(axes, STAGE_COLS):
        _apply_ylim(ax, work, suffix)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=160)
    plt.close(fig)
    print(f"Wrote {out}")


def plot_stage(df: pd.DataFrame, suffix: str, title: str, out: Path) -> None:
    """One stage per figure so the step gets the full plot height."""
    use_pg18_style()
    work, labels, x = _prepare(df)

    fig, ax = plt.subplots(figsize=(12.5, 6.2))
    _draw_stage(ax, work, x, suffix, with_labels=True)
    ax.set_title(f"CBC durable — {title}", loc="left", pad=8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=40, ha="right")
    ax.set_xlabel("Ver / workers / gather")
    # Full-height stage charts: larger legend than the 3-panel summary.
    _legend_lower_left(ax, fontsize=20)
    _apply_ylim(ax, work, suffix)
    fig.tight_layout()
    _apply_ylim(ax, work, suffix)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=160)
    plt.close(fig)
    print(f"Wrote {out}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql", type=Path, default=SQL_PATH)
    parser.add_argument("--conn", default=DEFAULT_CONN)
    parser.add_argument("--out", type=Path, default=OUT_SUMMARY)
    parser.add_argument(
        "--table-only",
        action="store_true",
        help="print the wide table and skip the graphs",
    )
    args = parser.parse_args()

    df = fetch_wide(args.sql, args.conn)
    print_wide(df)
    if not args.table_only:
        plot_summary(df, args.out)
        for suffix, title in STAGE_COLS:
            plot_stage(df, suffix, title, STAGE_OUT[suffix])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
