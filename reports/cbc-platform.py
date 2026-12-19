#!/usr/bin/env python3
"""CBC durable platform comparison — best GB/s on four useful stages.

One row per reference CPU. Bar length is % of the lead system on that
stage; labels are absolute GB/s. Stages: selectr, CLUSTER, VACUUM, CTAS
(write% ladder used on the iso faces / host chart).

  MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-platform.py
  psql -d results -f reports/cbc-platform.sql   # table only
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
from matplotlib.ticker import AutoMinorLocator, ScalarFormatter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pg18_style import (
    BAR_LABEL_FONTSIZE,
    LEADERBOARD_LEGEND_FONTSIZE,
    LEADERBOARD_Y_LABEL_FONTSIZE,
    use_pg18_style,
)

REPO = Path(__file__).resolve().parents[1]
SQL_PATH = REPO / "reports" / "cbc-platform.sql"
OUT = REPO / "docs" / "images" / "cbc-platform-compare.png"
CBC_PAGE = REPO / "docs" / "workloads" / "cbc.md"
COMPARE_BEGIN = "<!-- cbc-platform-compare:begin -->"
COMPARE_END = "<!-- cbc-platform-compare:end -->"
DEFAULT_CONN = os.environ.get("RESULTS_CONN", "dbname=results")

# Stage colors: read → write% (warm up the write side).
SELECTR_COLOR = "#4c78a8"
CLUSTER_COLOR = "#f4a261"
VACUUM_COLOR = "#e4572e"
CTAS_COLOR = "#2a9d8f"
BAR_LABEL_INSIDE_COLOR = "#ffffff"
BAR_LABEL_OUTSIDE_COLOR = "#333333"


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
    for col in ("selectr", "cluster", "vacuum", "ctas"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def plain_axis(ax) -> None:
    formatter = ScalarFormatter(useOffset=False)
    formatter.set_scientific(False)
    ax.xaxis.set_major_formatter(formatter)


def _contrast_text_color(hex_color: str) -> str:
    color = hex_color.lstrip("#")
    if len(color) != 6:
        return BAR_LABEL_INSIDE_COLOR
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return BAR_LABEL_INSIDE_COLOR if luminance < 0.55 else BAR_LABEL_OUTSIDE_COLOR


def _text_width_data(ax, text: str, fontsize: float, renderer) -> float:
    probe = ax.text(0, 0, text, fontsize=fontsize, alpha=0.0)
    ax.figure.canvas.draw()
    bbox = probe.get_window_extent(renderer)
    probe.remove()
    x0, _ = ax.transData.inverted().transform((bbox.x0, bbox.y0))
    x1, _ = ax.transData.inverted().transform((bbox.x1, bbox.y1))
    return abs(x1 - x0)


def _label_barh_values(ax, items: list[tuple], fontsize: float = BAR_LABEL_FONTSIZE) -> None:
    xmax = max(item[1] for item in items)
    pad = max(xmax * 0.02, 2)
    inner_pad = max(xmax * 0.015, 1.5)
    ax.set_xlim(0, xmax + pad)
    ax.figure.canvas.draw()
    renderer = ax.figure.canvas.get_renderer()
    for yi, width, color, label in items:
        text_width = _text_width_data(ax, label, fontsize, renderer)
        fits_inside = text_width + inner_pad * 2 <= width
        fits_outside = width + pad + text_width <= xmax + pad
        if fits_inside or not fits_outside:
            ax.text(
                max(width - inner_pad, inner_pad),
                yi,
                label,
                va="center",
                ha="right",
                fontsize=fontsize,
                color=_contrast_text_color(color),
                clip_on=True,
            )
        else:
            ax.text(
                width + pad,
                yi,
                label,
                va="center",
                ha="left",
                fontsize=fontsize,
                color=BAR_LABEL_OUTSIDE_COLOR,
                clip_on=True,
            )


def _pct_of_leader(series: pd.Series, leader_value: float) -> pd.Series:
    if leader_value is None or leader_value <= 0:
        return series * 0
    return series / leader_value * 100.0


def plot_platform_compare(df: pd.DataFrame, output: Path) -> None:
    plot_df = df.dropna(subset=["selectr", "cluster", "vacuum", "ctas"]).copy()
    plot_df = plot_df.sort_values("selectr", ascending=True).reset_index(drop=True)
    if plot_df.empty:
        raise SystemExit("No platform rows for the CBC comparison chart")

    selectr_pct = _pct_of_leader(plot_df["selectr"], float(plot_df["selectr"].max()))
    cluster_pct = _pct_of_leader(plot_df["cluster"], float(plot_df["cluster"].max()))
    vacuum_pct = _pct_of_leader(plot_df["vacuum"], float(plot_df["vacuum"].max()))
    ctas_pct = _pct_of_leader(plot_df["ctas"], float(plot_df["ctas"].max()))

    n = len(plot_df)
    y = list(range(n))
    bar_h = 0.18
    series = (
        (selectr_pct, [i + 1.5 * bar_h for i in y], SELECTR_COLOR, "selectr", plot_df["selectr"]),
        (cluster_pct, [i + 0.5 * bar_h for i in y], CLUSTER_COLOR, "CLUSTER", plot_df["cluster"]),
        (vacuum_pct, [i - 0.5 * bar_h for i in y], VACUUM_COLOR, "VACUUM", plot_df["vacuum"]),
        (ctas_pct, [i - 1.5 * bar_h for i in y], CTAS_COLOR, "CTAS", plot_df["ctas"]),
    )

    use_pg18_style()
    fig, ax = plt.subplots(figsize=(11, max(5.5, 1.55 * n + 1.8)))
    items: list[tuple[float, float, str, str]] = []
    for widths, ys, color, label, raw in series:
        ax.barh(ys, widths, height=bar_h, color=color, label=label)
        for yi, width, value in zip(ys, widths, raw):
            items.append((yi, float(width), color, f"{float(value):.1f}"))

    ax.set_yticks(y)
    ax.set_yticklabels(plot_df["cpu"], fontsize=LEADERBOARD_Y_LABEL_FONTSIZE)
    ax.set_xlabel("% Relative to the lead system, on that stage")
    ax.set_title("CBC durable — platform best GB/s")
    ax.xaxis.set_minor_locator(AutoMinorLocator(2))
    ax.grid(True, axis="x", which="major", linestyle="--", alpha=0.4)
    ax.grid(True, axis="x", which="minor", linestyle=":", alpha=0.25)
    plain_axis(ax)
    _label_barh_values(ax, items)
    # Bottom-right of the axes: Apple's bars are short, so the empty
    # right side of that row fits the legend without covering a value.
    ax.legend(
        loc="lower right",
        ncol=1,
        fontsize=LEADERBOARD_LEGEND_FONTSIZE,
        framealpha=0.92,
    )
    fig.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160, bbox_inches="tight")
    print(f"Wrote {output} ({n} systems)")
    plt.close(fig)


def markdown_table(df: pd.DataFrame) -> str:
    show = df[["cpu", "selectr", "cluster", "vacuum", "ctas"]].copy()
    for col in ("selectr", "cluster", "vacuum", "ctas"):
        show[col] = show[col].map(lambda v: f"{float(v):.1f}")
    cols = [str(c) for c in show.columns]
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for _, row in show.iterrows():
        lines.append("| " + " | ".join(str(row[c]) for c in cols) + " |")
    return "\n".join(lines)


def update_cbc_page(df: pd.DataFrame, page: Path) -> None:
    if not page.exists():
        return
    text = page.read_text(encoding="utf-8")
    if COMPARE_BEGIN not in text or COMPARE_END not in text:
        print(f"Skip page update — missing markers in {page}")
        return
    body = (
        "\n\n"
        "Best durable (`replica` / `fsync=on`) peak GB/s on the four stages that "
        "have proven useful for platform comparison — **selectr** (cold seq read), "
        "**CLUSTER**, **VACUUM (FREEZE)**, and **CTAS**. Bar length is relative to "
        "the lead system on that stage (**100%** = that system's value); labels are "
        "absolute GB/s. Scale **400** full CBC; each cell is the best durable score "
        "that platform has posted for that stage (not necessarily the same Ver/W/G "
        "batch). Abbey uses Darwin combined `disk0_MB/s`.\n\n"
        "![CBC durable — platform best GB/s]({{ '/images/cbc-platform-compare.png' | relative_url }})\n\n"
        f"{markdown_table(df.sort_values('selectr', ascending=False))}\n\n"
    )
    import re

    updated = re.sub(
        re.escape(COMPARE_BEGIN) + r".*?" + re.escape(COMPARE_END),
        COMPARE_BEGIN + body + COMPARE_END,
        text,
        count=1,
        flags=re.S,
    )
    page.write_text(updated, encoding="utf-8")
    print(f"Updated {page}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sql", type=Path, default=SQL_PATH)
    parser.add_argument("--conn", default=DEFAULT_CONN)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--page", type=Path, default=CBC_PAGE)
    parser.add_argument(
        "--table-only",
        action="store_true",
        help="print the table and skip the graph / page update",
    )
    args = parser.parse_args()

    df = fetch_wide(args.sql, args.conn)
    print(df.to_string(index=False))
    if args.table_only:
        return 0
    plot_platform_compare(df, args.out)
    update_cbc_page(df, args.page)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
