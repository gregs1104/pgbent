#!/usr/bin/env python3
"""
ClickBench leaderboard: Performance vs. Power.

Writes the farm face hot table into
docs/leaderboards/clickbench-performance-power.md, plus:
  - suite average / peak package watts across the 43 faces
  - score vs average-watts scatter (prefer avg W over package energy)
  - Hot 8 (cb-h8) per-query platform scatters: hot seconds vs avg watts
  - Abbey Hot 8 collation before/after (stock Darwin vs builtin pin)
  - suite columns for CPU 8 / Hot 4 / Hot 8 / CB16

Subsets:
  Hot 4 (H4)  Q19/33/34/35     warm Memory mark (parallel / large work_mem)
  Hot 8 (H8)  + Q6/13/14/15
  CPU 8 (C8)  Q1/2/3/4/7/8/20/25  warm fast-band latency
  Cold 6 (C6) Q1/2/3/4/7/8         drop-cache NVMe sequential-read study
  CB16        C8 ∪ H8              geo-score over those 16

Usage:
    MPLBACKEND=Agg python3 reports/clickbench-leaderboard.py --from-db
"""

from __future__ import annotations

import argparse
import io
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import AutoMinorLocator, ScalarFormatter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from label_layout import LabelOffset, place_point_labels
from pg18_style import use_pg18_style
from release_paths import REPO_ROOT


def plain_axis(ax, y: bool = False, x: bool = True) -> None:
    formatter = ScalarFormatter(useOffset=False)
    formatter.set_scientific(False)
    if y:
        ax.yaxis.set_major_formatter(formatter)
    if x:
        ax.xaxis.set_major_formatter(formatter)

DEFAULT_CONN = "host=localhost dbname=results user=gsmith password=secret"
HOT_SQL = REPO_ROOT / "reports" / "clickbench-faces-hot.sql"
POWER_SQL = REPO_ROOT / "reports" / "clickbench-faces-power.sql"
H8_SQL = REPO_ROOT / "reports" / "clickbench-h8-faces.sql"
COLLATION_H8_SQL = REPO_ROOT / "reports" / "clickbench-collation-h8-abbey.sql"
POWER_PAGE = REPO_ROOT / "docs" / "leaderboards" / "clickbench-performance-power.md"
COLLATION_PAGE = REPO_ROOT / "docs" / "platform" / "collation.md"
WATTS_IMAGE = REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-watts.png"
COLLATION_H8_IMAGE = (
    REPO_ROOT / "docs" / "images" / "clickbench-collation-h8-abbey.png"
)
# Legacy artifacts removed on regen once platform face charts landed.
LEGACY_JOULES_IMAGE = (
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-joules.png"
)
LEGACY_TRACE_IMAGES = (
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-load-disk.png",
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-query-power.png",
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-query-runnable.png",
    # Retired single-host Hot-8 package-power time series.
    *(
        REPO_ROOT / "docs" / "images" / f"clickbench-leaderboard-q{q}-power.png"
        for q in (6, 13, 14, 15, 19, 33, 34, 35)
    ),
)
H8_SCATTER_IMAGE_TMPL = "clickbench-leaderboard-q{q}-scatter.png"
BLOCK_BEGIN = "<!-- clickbench-leaderboard:begin -->"
BLOCK_END = "<!-- clickbench-leaderboard:end -->"
WATTS_BEGIN = "<!-- clickbench-leaderboard-watts:begin -->"
WATTS_END = "<!-- clickbench-leaderboard-watts:end -->"
# Older marker names — rewritten / dropped on regen.
JOULES_BEGIN = "<!-- clickbench-leaderboard-joules:begin -->"
JOULES_END = "<!-- clickbench-leaderboard-joules:end -->"
H8_BEGIN = "<!-- clickbench-leaderboard-h8-power:begin -->"
H8_END = "<!-- clickbench-leaderboard-h8-power:end -->"
COLLATION_H8_BEGIN = "<!-- clickbench-collation-h8-abbey:begin -->"
COLLATION_H8_END = "<!-- clickbench-collation-h8-abbey:end -->"
# Stock Darwin (cliff) vs builtin pin — distinct from Mac black on platform scatters.
COLLATION_STOCK_COLOR = "#C44E52"
COLLATION_PIN_COLOR = "#4C72B0"
# Transient Memory-8 markers from the brief m8 rename.
LEGACY_M8_BEGIN = "<!-- clickbench-leaderboard-m8-power:begin -->"
LEGACY_M8_END = "<!-- clickbench-leaderboard-m8-power:end -->"
DETAIL_BEGIN = "<!-- clickbench-leaderboard-detail:begin -->"
DETAIL_END = "<!-- clickbench-leaderboard-detail:end -->"
TRACES_BEGIN = "<!-- clickbench-leaderboard-traces:begin -->"
TRACES_END = "<!-- clickbench-leaderboard-traces:end -->"

# Display order: Intel → AMD → Spark → Mac (hot table + Suite).
SERVERS = ("twilight", "siren", "court", "abbey")
SHORT_CPU = {
    "twilight": "i5-13600K",
    "siren": "R5 9600X",
    "court": "NVIDIA P4242",
    "abbey": "M4 Max",
}
FULL_CPU = {
    "twilight": "i5-13600K",
    "siren": "R5 9600X",
    "court": "NVIDIA P4242",
    "abbey": "Apple M4 Max Studio",
}
# Hot 4 / Hot 8 (H4/H8) — warm-cache Memory mark (parallel / large work_mem).
# Same query IDs the farm already labels cb_h4 / cb_h8 (not "Hard" anymore).
H4 = (19, 33, 34, 35)
H8_ONLY = (6, 13, 14, 15)  # adds on top of H4
H8 = H8_ONLY + H4
# Page / chart order: long Hot-4 phases first, then H8 additions.
H8_DISPLAY = H4 + H8_ONLY
# CPU 8 — warm fast-band latency / executor sharpness (no overlap with H8).
C8 = (1, 2, 3, 4, 7, 8, 20, 25)
# Cold 6 — scan faces for drop-cache NVMe sequential-read study (subset of C8).
C6 = (1, 2, 3, 4, 7, 8)
# CB16 = C8 ∪ H8 (16 of 43 faces).
CB16 = tuple(sorted(set(C8) | set(H8)))
SCATTER_MARKER_SIZE = 90

WATTS_LABEL_OVERRIDES = {
    # Same short labels as the suite table / Hot-8 scatters.
    "M4 Max": LabelOffset(0, 16, ha="center", va="bottom"),
    "NVIDIA P4242": LabelOffset(0, -16, ha="center", va="top"),
    "i5-13600K": LabelOffset(-16, 0, ha="right", va="center"),
    "R5 9600X": LabelOffset(16, 0, ha="left", va="center"),
}

# Short labels on the crowded Hot-8 queries.
H8_SCATTER_LABEL_OVERRIDES = {
    "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
    "NVIDIA P4242": LabelOffset(0, -14, ha="center", va="top"),
    "i5-13600K": LabelOffset(-12, 0, ha="right", va="center"),
    "R5 9600X": LabelOffset(12, 0, ha="left", va="center"),
}

# Per-query overrides when Linux faces sit too close for the defaults.
H8_SCATTER_LABEL_OVERRIDES_BY_Q: dict[int, dict[str, LabelOffset]] = {
    # Q19: same hot band near the bottom spine — no room below; NVIDIA left
    # (wide gap toward M4), Intel above.
    19: {
        "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
        "NVIDIA P4242": LabelOffset(-28, 0, ha="right", va="center"),
        "i5-13600K": LabelOffset(0, 24, ha="center", va="bottom"),
        "R5 9600X": LabelOffset(14, 0, ha="left", va="center"),
    },
    # Q34/Q35: Mac alone upper-left; Intel/AMD stacked on the right — keep
    # Intel above its dot and AMD right so the two x86 labels do not collide.
    34: {
        "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
        "NVIDIA P4242": LabelOffset(-18, 0, ha="right", va="center"),
        "i5-13600K": LabelOffset(0, 22, ha="center", va="bottom"),
        "R5 9600X": LabelOffset(16, -10, ha="left", va="top"),
    },
    35: {
        "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
        "NVIDIA P4242": LabelOffset(-18, 0, ha="right", va="center"),
        "i5-13600K": LabelOffset(0, 22, ha="center", va="bottom"),
        "R5 9600X": LabelOffset(16, -10, ha="left", va="top"),
    },
    # Q6/13/14/15: Mac upper-left winner; Linux cluster lower-right.
    6: {
        "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
        "NVIDIA P4242": LabelOffset(-16, 0, ha="right", va="center"),
        "i5-13600K": LabelOffset(0, 18, ha="center", va="bottom"),
        "R5 9600X": LabelOffset(14, 0, ha="left", va="center"),
    },
    13: {
        "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
        "NVIDIA P4242": LabelOffset(-16, 0, ha="right", va="center"),
        "i5-13600K": LabelOffset(0, 18, ha="center", va="bottom"),
        "R5 9600X": LabelOffset(14, 0, ha="left", va="center"),
    },
    14: {
        "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
        "NVIDIA P4242": LabelOffset(-16, 0, ha="right", va="center"),
        "i5-13600K": LabelOffset(0, 18, ha="center", va="bottom"),
        "R5 9600X": LabelOffset(14, 0, ha="left", va="center"),
    },
    15: {
        "M4 Max": LabelOffset(0, 14, ha="center", va="bottom"),
        "NVIDIA P4242": LabelOffset(-16, 0, ha="right", va="center"),
        "i5-13600K": LabelOffset(0, 18, ha="center", va="bottom"),
        "R5 9600X": LabelOffset(14, 0, ha="left", va="center"),
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Write ClickBench Performance vs. Power page + charts"
    )
    parser.add_argument(
        "--from-db",
        action="store_true",
        help="Query the results DB and update docs/leaderboards/clickbench-performance-power.md",
    )
    parser.add_argument("--hot-sql", type=Path, default=HOT_SQL)
    parser.add_argument("--power-sql", type=Path, default=POWER_SQL)
    parser.add_argument("--h8-sql", type=Path, default=H8_SQL)
    parser.add_argument("--collation-h8-sql", type=Path, default=COLLATION_H8_SQL)
    parser.add_argument("--page", type=Path, default=POWER_PAGE)
    parser.add_argument("--collation-page", type=Path, default=COLLATION_PAGE)
    parser.add_argument("--watts-image", type=Path, default=WATTS_IMAGE)
    parser.add_argument(
        "--collation-h8-image", type=Path, default=COLLATION_H8_IMAGE
    )
    parser.add_argument(
        "--h8-image-dir",
        type=Path,
        default=REPO_ROOT / "docs" / "images",
        help="Directory for clickbench-leaderboard-qN-scatter.png (Hot 8)",
    )
    parser.add_argument("--conn", default=os.environ.get("RESULTS_CONN", DEFAULT_CONN))
    parser.add_argument("--show", action="store_true")
    return parser.parse_args()


def sql_body(path: Path) -> str:
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("--")
    ]
    return "\n".join(lines).strip().rstrip(";")


def fetch_sql_table(sql_path: Path, conn: str) -> pd.DataFrame:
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


def geomean(values: list[float]) -> float | None:
    vals = [v for v in values if v and v > 0]
    if not vals:
        return None
    return math.exp(sum(math.log(v) for v in vals) / len(vals))


def markdown_table(rows: list[dict[str, object]], cols: list[str]) -> str:
    lines = [
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(c, "")) for c in cols) + " |")
    return "\n".join(lines)


def fmt_hot(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return f"{float(v):.1f}"


def fmt_sum(v: float | None) -> str:
    if v is None:
        return ""
    return f"{v:.1f}"


def fmt_num(v, digits: int = 1) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return f"{float(v):.{digits}f}".rstrip("0").rstrip(".")


def server_sets(df: pd.DataFrame) -> dict[str, int]:
    out: dict[str, int] = {}
    for server in SERVERS:
        col = f"{server}_set"
        if col not in df.columns:
            continue
        vals = [int(v) for v in df[col].dropna().unique()]
        if vals:
            out[server] = vals[0]
    return out


def suite_stats(df: pd.DataFrame) -> dict[str, dict[str, float | None]]:
    stats: dict[str, dict[str, float | None]] = {}
    for server in SERVERS:
        by_q = {
            int(r["q"]): float(r[server])
            for _, r in df.iterrows()
            if not pd.isna(r.get(server))
        }
        hots = list(by_q.values())
        gm = geomean(hots)

        def subset_sum(qs: tuple[int, ...]) -> float | None:
            vals = [by_q[q] for q in qs if q in by_q]
            if len(vals) != len(qs):
                return None
            return sum(vals)

        def subset_geomean(qs: tuple[int, ...]) -> float | None:
            vals = [by_q[q] for q in qs if q in by_q]
            if len(vals) != len(qs):
                return None
            return geomean(vals)

        c8_sum = subset_sum(C8)
        h4_sum = subset_sum(H4)
        h8_sum = subset_sum(H8)
        cb16_gm = subset_geomean(CB16)
        stats[server] = {
            "n": float(len(by_q)),
            "hot_geomean": gm,
            "c8": c8_sum,
            "h4": h4_sum,
            "h8": h8_sum,
            "cb16": (c8_sum + h8_sum) if c8_sum is not None and h8_sum is not None else None,
            "cb16_score": round(1000.0 / cb16_gm) if cb16_gm else None,
            "score": round(1000.0 / gm) if gm else None,
        }
    return stats


def power_by_server(power_df: pd.DataFrame) -> dict[str, dict[str, float | None]]:
    out: dict[str, dict[str, float | None]] = {}
    for _, row in power_df.iterrows():
        server = str(row["server"])
        h4_key = "h4_kj" if "h4_kj" in power_df.columns else "m4_kj"
        out[server] = {
            "suite_kj": float(row["suite_kj"]) if not pd.isna(row["suite_kj"]) else None,
            "h4_kj": float(row[h4_key]) if not pd.isna(row[h4_key]) else None,
            "avg_pkg": float(row["avg_pkg"]) if not pd.isna(row["avg_pkg"]) else None,
            "max_pkg": float(row["max_pkg"]) if not pd.isna(row["max_pkg"]) else None,
            "n_power": float(row["n_power"]) if not pd.isna(row["n_power"]) else 0.0,
        }
    return out


def cpu_color(cpu: str) -> str:
    name = str(cpu)
    if name.startswith("NVIDIA"):
        return "#76B900"
    if "Apple" in name or name.startswith("M4") or name[:1] == "A":
        return "#000000"
    if name[:1] == "i":
        return "#0071C5"
    if name[:1] == "R":
        return "#ED1C24"
    return "#333333"


def plot_score_vs_avg_watts(
    stats: dict[str, dict[str, float | None]],
    power: dict[str, dict[str, float | None]],
    output: Path,
    show: bool = False,
) -> pd.DataFrame:
    rows = []
    for server in SERVERS:
        score = stats.get(server, {}).get("score")
        avg_w = power.get(server, {}).get("avg_pkg")
        if score is None or avg_w is None:
            continue
        rows.append(
            {
                "server": server,
                "cpu": SHORT_CPU[server],
                "score": float(score),
                "avg_w": float(avg_w),
            }
        )
    pts = pd.DataFrame(rows)
    if pts.empty:
        raise SystemExit("No face suite avg_pkg for score-vs-watts chart")

    use_pg18_style()
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    colors = [cpu_color(FULL_CPU[s]) for s in pts["server"]]
    ax.scatter(pts["avg_w"], pts["score"], s=SCATTER_MARKER_SIZE, c=colors, zorder=3)
    xmax = float(pts["avg_w"].max())
    ymax = float(pts["score"].max())
    ax.set_xlim(-xmax * 0.04, xmax * 1.14)
    ax.set_ylim(0, ymax * 1.22)
    ax.set_xlabel("Average package power (W)")
    ax.set_ylabel("ClickBench score")
    ax.set_title("ClickBench Score vs Average Package Power")
    ax.xaxis.set_minor_locator(AutoMinorLocator())
    ax.yaxis.set_minor_locator(AutoMinorLocator())
    ax.tick_params(which="major", length=6)
    ax.tick_params(which="minor", length=3)
    ax.grid(True, which="major", linestyle="--", alpha=0.4)
    ax.grid(True, which="minor", linestyle=":", alpha=0.25)
    plain_axis(ax, y=True)
    fig.tight_layout()
    place_point_labels(
        ax,
        pts["cpu"].astype(str),
        pts["avg_w"],
        pts["score"],
        colors,
        16,
        overrides=WATTS_LABEL_OVERRIDES,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160, bbox_inches="tight")
    print(f"Wrote {output} ({len(pts)} systems)")
    if show:
        plt.show()
    plt.close(fig)
    return pts


def watts_takeaway(pts: pd.DataFrame) -> str:
    if pts.empty or len(pts) < 2:
        return ""
    cpu = pts["cpu"].astype(str)
    apple = pts[cpu.eq("M4 Max") | cpu.str.contains("Apple", case=False, regex=False)]
    others = pts[~pts.index.isin(apple.index)]
    if apple.empty or others.empty:
        return ""
    # Score leader among non-Apple; Apple is the low-watt foil.
    fast = others.sort_values("score", ascending=False).iloc[0]
    arm = apple.sort_values("avg_w", ascending=True).iloc[0]
    score_x = float(fast["score"]) / float(arm["score"])
    watt_x = float(fast["avg_w"]) / float(arm["avg_w"])
    bits = [
        f"**{fast['cpu']}** scores **{int(fast['score'])}** at "
        f"**{fmt_num(fast['avg_w'], 1)} W** avg; **{arm['cpu']}** scores "
        f"**{int(arm['score'])}** at **{fmt_num(arm['avg_w'], 1)} W** "
        f"(**{score_x:.1f}×** score, **{watt_x:.1f}×** average watts)."
    ]
    peers = others[others["cpu"] != fast["cpu"]]
    if not peers.empty:
        peer = peers.sort_values("score", ascending=False).iloc[0]
        peer_x = float(fast["score"]) / float(peer["score"])
        bits.append(
            f"Versus **{peer['cpu']}** the score ratio is **{peer_x:.2f}×** "
            f"({int(fast['score'])} vs {int(peer['score'])}; "
            f"**{fmt_num(peer['avg_w'], 1)} W** avg)."
        )
    bits.append(
        "**Average watts** is the mean of the owned 1-second package collectors "
        "across the 43 hot faces (prefer this over package energy for ranking)."
    )
    return " ".join(bits)


def watts_section_body(pts: pd.DataFrame) -> str:
    """Chart + notes for the suite score-vs-watts scatter (no markers)."""
    takeaway = watts_takeaway(pts)
    body = (
        "Speed vs average package power for the published face pins. "
        "**Score** is `1000 / geomean(hot)` over all 43; "
        "**average watts** is the mean of the owned 1-second package collectors "
        "across those faces (preferred over package energy for this board)."
    )
    if takeaway:
        body = f"{body}\n\n{takeaway}"
    return (
        "![ClickBench score vs average package power]"
        "({{ '/images/clickbench-leaderboard-watts.png' | relative_url }})\n\n"
        f"{body}"
    )


def h8_scatter_image_path(image_dir: Path, q: int) -> Path:
    return image_dir / H8_SCATTER_IMAGE_TMPL.format(q=q)


def plot_h8_platform_scatters(
    h8_df: pd.DataFrame,
    image_dir: Path,
    show: bool = False,
) -> list[int]:
    """One platform scatter per Hot-8 query: hot seconds vs average watts."""
    if h8_df.empty:
        print("No Hot-8 face rows — skipping Hot-8 scatters")
        return []

    missing_q = [q for q in H8 if h8_df[h8_df["q"] == q].empty]
    if missing_q:
        raise SystemExit(f"Missing Hot-8 queries in face power data: {missing_q}")

    image_dir.mkdir(parents=True, exist_ok=True)
    plotted: list[int] = []

    for q in H8_DISPLAY:
        pts = h8_df[h8_df["q"] == q].copy()
        pts = pts.dropna(subset=["hot_s", "avg_w"])
        if pts.empty:
            raise SystemExit(f"Q{q}: no hot_s/avg_w rows for platform scatter")
        for server in SERVERS:
            if pts[pts["server"] == server].empty:
                raise SystemExit(f"Q{q}: missing server {server}")

        pts["label"] = pts["server"].map(SHORT_CPU)
        pts["avg_w"] = pts["avg_w"].astype(float)
        pts["hot_s"] = pts["hot_s"].astype(float)
        # Stable draw order: Intel → Spark → Mac.
        pts["ord"] = pts["server"].map({s: i for i, s in enumerate(SERVERS)})
        pts = pts.sort_values("ord")

        use_pg18_style()
        fig, ax = plt.subplots(figsize=(7.2, 4.6))
        colors = [cpu_color(FULL_CPU[s]) for s in pts["server"]]
        ax.scatter(
            pts["avg_w"], pts["hot_s"], s=SCATTER_MARKER_SIZE, c=colors, zorder=3
        )
        xmax = float(pts["avg_w"].max())
        ymax = float(pts["hot_s"].max())
        ax.set_xlim(-xmax * 0.04, xmax * 1.18)
        # Invert Y: higher on the plot = faster (lower hot time).
        ax.set_ylim(ymax * 1.22, 0)
        ax.set_xlabel("Average package power (W)")
        ax.set_ylabel("Hot time (seconds, faster up)")
        # Extra title pad: inverted-axis "0" sits on the top spine; default
        # pad overlaps at PG18 tick sizes. Keep just enough clearance.
        ax.set_title(f"ClickBench Q{q} · time vs average power", pad=18)
        ax.xaxis.set_minor_locator(AutoMinorLocator())
        ax.yaxis.set_minor_locator(AutoMinorLocator())
        ax.tick_params(which="major", length=6)
        ax.tick_params(which="minor", length=3)
        ax.grid(True, which="major", linestyle="--", alpha=0.4)
        ax.grid(True, which="minor", linestyle=":", alpha=0.25)
        plain_axis(ax, y=True)
        fig.tight_layout()
        place_point_labels(
            ax,
            pts["label"].astype(str),
            pts["avg_w"],
            pts["hot_s"],
            colors,
            16,
            overrides=H8_SCATTER_LABEL_OVERRIDES_BY_Q.get(
                q, H8_SCATTER_LABEL_OVERRIDES
            ),
        )
        out = h8_scatter_image_path(image_dir, q)
        fig.savefig(out, dpi=160, bbox_inches="tight")
        print(f"Wrote {out} ({len(pts)} platforms)")
        if show:
            plt.show()
        plt.close(fig)
        plotted.append(q)

    return plotted


def plot_collation_h8_abbey(
    df: pd.DataFrame,
    output: Path,
    show: bool = False,
) -> pd.DataFrame:
    """Grouped horizontal log-x bars: Abbey stock Darwin vs builtin pin (Hot 8)."""
    need = {"q", "stock_s", "pin_s", "ratio"}
    missing = need - set(df.columns)
    if missing:
        raise SystemExit(f"Collation H8 SQL missing columns: {sorted(missing)}")
    pts = df.copy()
    pts["q"] = pts["q"].astype(int)
    pts["stock_s"] = pts["stock_s"].astype(float)
    pts["pin_s"] = pts["pin_s"].astype(float)
    pts["ratio"] = pts["ratio"].astype(float)
    # Query-number order (Q6…Q35); ascending=False so Q6 is at the top.
    pts = pts.sort_values("q", ascending=False)
    if len(pts) != len(H8) or sorted(pts["q"].tolist()) != sorted(H8):
        raise SystemExit(
            f"Expected Hot-8 queries {sorted(H8)}, got {sorted(pts['q'].tolist())}"
        )

    use_pg18_style()
    fig, ax = plt.subplots(figsize=(8.4, 5.6))
    y = list(range(len(pts)))
    height = 0.36
    stock = pts["stock_s"].tolist()
    pin = pts["pin_s"].tolist()
    labels = [f"Q{q}" for q in pts["q"].tolist()]
    ratios = pts["ratio"].tolist()

    ax.barh(
        [yi + height / 2 for yi in y],
        stock,
        height=height,
        color=COLLATION_STOCK_COLOR,
        label="Stock libc",
        zorder=3,
    )
    ax.barh(
        [yi - height / 2 for yi in y],
        pin,
        height=height,
        color=COLLATION_PIN_COLOR,
        label="PG builtin",
        zorder=3,
    )
    ax.set_xscale("log")
    ax.set_xlabel("Hot time (seconds, log scale)")
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_title("MacOS Hot 8:  Darwin collation vs PG")
    xmax = max(max(stock), max(pin))
    ax.set_xlim(0.5, xmax * 2.2)
    for yi, stock_s, pin_s, ratio in zip(y, stock, pin, ratios):
        tip = max(stock_s, pin_s)
        ax.text(
            tip * 1.08,
            yi,
            f"{ratio:.1f}×",
            va="center",
            ha="left",
            fontsize=14,
            color="#333333",
        )
    ax.grid(True, which="major", axis="x", linestyle="--", alpha=0.4)
    ax.grid(True, which="minor", axis="x", linestyle=":", alpha=0.25)
    # Two-line legend in-grid; vertical tweak via bbox_to_anchor y (axes fraction).
    # 0.18 was a hair into Q19; 0.16 gives a little clearance.
    ax.legend(
        loc="lower left",
        bbox_to_anchor=(0.0, 0.16),
        bbox_transform=ax.transAxes,
        framealpha=0.92,
        borderaxespad=0,
        fontsize=18,
    )
    fig.tight_layout()
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160, bbox_inches="tight")
    print(f"Wrote {output}")
    if show:
        plt.show()
    plt.close(fig)
    return pts


def collation_h8_markdown(df: pd.DataFrame) -> str:
    """Marked block for docs/platform/collation.md before/after section."""
    stock_set = int(df["stock_set"].iloc[0]) if "stock_set" in df.columns else "?"
    pin_set = int(df["pin_set"].iloc[0]) if "pin_set" in df.columns else "?"
    rows = []
    show = df.copy()
    show["q"] = show["q"].astype(int)
    show = show.sort_values("q")
    for _, r in show.iterrows():
        rows.append(
            {
                "q": f"Q{int(r['q'])}",
                "stock": f"{float(r['stock_s']):.1f}",
                "pin": f"{float(r['pin_s']):.1f}",
                "ratio": f"{float(r['ratio']):.1f}×",
            }
        )
    table = markdown_table(rows, ["q", "stock", "pin", "ratio"])
    return (
        f"{COLLATION_H8_BEGIN}\n\n"
        "## How bad was stock Darwin?\n\n"
        "Abbey Hot 8 hot times before/after the database collation pin. "
        f"**Stock** is set **{stock_set}** (`libc/en_US.UTF-8`); **pin** is set "
        f"**{pin_set}** (`builtin/C.UTF-8`). Ratio is stock÷pin (higher = worse "
        "stock cliff). Q6/Q13/Q14/Q15 and Q34/Q35 are the sort cliffs; Q19/Q33 "
        "barely move.\n\n"
        "![Abbey Hot 8 stock Darwin vs builtin collation pin]"
        "({{ '/images/clickbench-collation-h8-abbey.png' | relative_url }})\n\n"
        f"{table}\n\n"
        f"{COLLATION_H8_END}"
    )


def h8_scatter_markdown(queries: list[int]) -> str:
    if not queries:
        return (
            f"{H8_BEGIN}\n\n"
            "_No Hot-8 platform scatters yet._\n\n"
            f"{H8_END}"
        )
    m4 = [q for q in queries if q in H4]
    m8_only = [q for q in queries if q in H8_ONLY]
    parts = [
        f"{H8_BEGIN}\n",
        "---\n",
        "## Hot-query platform scatters\n",
        "Hot time vs average package watts on twilight / siren / court / abbey. "
        "Y is inverted so **faster is up**; left is cooler. **Hot 4** "
        "(cb-h4) is Q19/33/34/35; **Hot 8** (cb-h8) adds Q6/13/14/15 — "
        "Memory mark (parallel / large-`work_mem`); Abbey here is the "
        "builtin `C.UTF-8` pin.\n",
        "On the queries that take a while on every system (Q19/Q33/Q34/Q35), "
        "the M4 Max often leads at much lower package power.\n",
    ]
    for q in m4:
        parts.append(
            f"![ClickBench Q{q} hot time vs average package power]"
            f"({{{{ '/images/{H8_SCATTER_IMAGE_TMPL.format(q=q)}' | relative_url }}}})\n"
        )
    parts.append(
        "With locale pinned, Q6/Q13/Q14/Q15 no longer show Darwin sort cliffs — "
        "architecture splits (Mac vs AMD vs Intel) show through at similar "
        "hot times and very different watts. Stock vs pin before/after on Abbey: "
        "[How bad was stock Darwin?]({{ '/platform/collation/#how-bad-was-stock-darwin' | relative_url }}) "
        "(sets tagged `(stock Darwin)` stay out of this CPU board).\n"
    )
    for q in m8_only:
        parts.append(
            f"![ClickBench Q{q} hot time vs average package power]"
            f"({{{{ '/images/{H8_SCATTER_IMAGE_TMPL.format(q=q)}' | relative_url }}}})\n"
        )
    parts.append(f"\n{H8_END}")
    return "\n".join(parts)


def detail_markdown(df: pd.DataFrame) -> str:
    """Full per-query hot table — appendix after the Hot-8 story."""
    detail_cols = ["q"] + [SHORT_CPU[s] for s in SERVERS]
    detail_rows = [
        {
            "q": int(r["q"]),
            **{SHORT_CPU[s]: fmt_hot(r[s]) for s in SERVERS},
        }
        for _, r in df.iterrows()
    ]
    return (
        f"{DETAIL_BEGIN}\n\n"
        f"## Hot by query\n\n"
        f"Per-query hot times in seconds (`min(try2, try3)`, lower better).\n\n"
        f"{markdown_table(detail_rows, detail_cols)}\n\n"
        f"{DETAIL_END}"
    )


def block_markdown(
    df: pd.DataFrame,
    power: dict[str, dict[str, float | None]],
    watts_pts: pd.DataFrame,
) -> str:
    if len(df) < 43:
        raise SystemExit(f"Expected 43 face rows, got {len(df)}")
    for server in SERVERS:
        missing = df[server].isna().sum()
        if missing:
            raise SystemExit(f"{server}: {missing} queries missing hot times")

    sets = server_sets(df)
    stats = suite_stats(df)
    set_note = " · ".join(
        f"**{s}** set {sets[s]}" for s in SERVERS if s in sets
    )

    summary_cols = [
        "server",
        "cpu",
        "set",
        "c8",
        "h4",
        "h8",
        "cb16",
        "score",
        "avg_pkg",
        "max_pkg",
    ]
    summary_rows = [
        {
            "server": server,
            "cpu": SHORT_CPU[server],
            "set": sets.get(server, ""),
            "c8": fmt_sum(stats[server]["c8"]),
            "h4": fmt_sum(stats[server]["h4"]),
            "h8": fmt_sum(stats[server]["h8"]),
            "cb16": (
                int(stats[server]["cb16_score"])
                if stats[server]["cb16_score"] is not None
                else ""
            ),
            "score": (
                int(stats[server]["score"])
                if stats[server]["score"] is not None
                else ""
            ),
            "avg_pkg": fmt_num(power.get(server, {}).get("avg_pkg"), 1),
            "max_pkg": fmt_num(power.get(server, {}).get("max_pkg"), 1),
        }
        for server in SERVERS
    ]

    # Suite → score-vs-watts (per-query table is DETAIL after Hot-8 scatters).
    return (
        f"{BLOCK_BEGIN}\n\n"
        f"Face hot times on **twilight** / **siren** / **court** / **abbey** "
        f"({set_note}). "
        f"**Hot** is `min(try2, try3)` seconds (lower better). "
        f"**c8** / **h4** / **h8** sum subset hot seconds "
        f"(CPU 8 = Q1/2/3/4/7/8/20/25; Hot 4 = Q19/33/34/35; "
        f"Hot 8 adds Q6/13/14/15 — Memory mark, parallel / large `work_mem`). "
        f"**cb16** is `round(1000 / geomean(hot))` over C8∪H8 (16 of 43); "
        f"**score** is the same over all 43. "
        f"Stock Darwin cliffs stay in sets tagged `(stock Darwin)`, not this board. "
        f"**avg_pkg** / **max_pkg** are package watts from the owned 1-second collectors "
        f"(average preferred over package energy for this board).\n\n"
        f"**Suite**\n\n"
        f"{markdown_table(summary_rows, summary_cols)}\n\n"
        f"{watts_section_body(watts_pts)}\n\n"
        f"{BLOCK_END}"
    )


def replace_marked_block(text: str, begin: str, end: str, inner: str) -> str:
    if begin in text and end in text:
        return re.sub(
            re.escape(begin) + r".*?" + re.escape(end),
            inner,
            text,
            count=1,
            flags=re.S,
        )
    raise SystemExit(f"Missing {begin} / {end} markers in page")


def ensure_marked_section(text: str, begin: str, end: str, after: str) -> str:
    """Insert an empty marked block after `after` if missing."""
    if begin in text and end in text:
        return text
    if after not in text:
        raise SystemExit(f"Cannot place {begin}: missing anchor {after!r}")
    stub = f"\n\n{begin}\n\n{end}\n"
    return text.replace(after, after + stub, 1)


def migrate_legacy_markers(text: str) -> str:
    """Drop retired standalone sections; rename transient m8 → h8 markers."""
    for begin, end in (
        (JOULES_BEGIN, JOULES_END),
        (WATTS_BEGIN, WATTS_END),
        (TRACES_BEGIN, TRACES_END),
    ):
        if begin in text and end in text:
            text = re.sub(
                re.escape(begin) + r".*?" + re.escape(end),
                "",
                text,
                count=1,
                flags=re.S,
            )
    # Transient Memory-8 marker rename → Hot-8 (canonical h8).
    if LEGACY_M8_BEGIN in text and H8_BEGIN not in text:
        text = text.replace(LEGACY_M8_BEGIN, H8_BEGIN).replace(LEGACY_M8_END, H8_END)
    elif LEGACY_M8_BEGIN in text and LEGACY_M8_END in text:
        text = re.sub(
            re.escape(LEGACY_M8_BEGIN) + r".*?" + re.escape(LEGACY_M8_END),
            "",
            text,
            count=1,
            flags=re.S,
        )

    return text


def remove_legacy_images() -> None:
    for path in (LEGACY_JOULES_IMAGE, *LEGACY_TRACE_IMAGES):
        if path.exists():
            path.unlink()
            print(f"Removed legacy {path.name}")


def main() -> None:
    args = parse_args()
    if not args.from_db:
        raise SystemExit("Generate with --from-db")

    hot = fetch_sql_table(args.hot_sql, args.conn)
    power_df = fetch_sql_table(args.power_sql, args.conn)
    power = power_by_server(power_df)
    stats = suite_stats(hot)
    pts = plot_score_vs_avg_watts(stats, power, args.watts_image, show=args.show)

    h8_df = fetch_sql_table(args.h8_sql, args.conn)
    h8_queries = plot_h8_platform_scatters(
        h8_df, args.h8_image_dir, show=args.show
    )
    collation_df = fetch_sql_table(args.collation_h8_sql, args.conn)
    plot_collation_h8_abbey(
        collation_df, args.collation_h8_image, show=args.show
    )
    remove_legacy_images()

    if not args.page.exists():
        raise SystemExit(f"Missing page {args.page}")
    text = args.page.read_text(encoding="utf-8")
    text = migrate_legacy_markers(text)
    text = ensure_marked_section(text, H8_BEGIN, H8_END, BLOCK_END)
    text = ensure_marked_section(text, DETAIL_BEGIN, DETAIL_END, H8_END)

    text = replace_marked_block(
        text, BLOCK_BEGIN, BLOCK_END, block_markdown(hot, power, pts)
    )
    text = replace_marked_block(
        text, H8_BEGIN, H8_END, h8_scatter_markdown(h8_queries)
    )
    text = replace_marked_block(text, DETAIL_BEGIN, DETAIL_END, detail_markdown(hot))

    if not args.collation_page.exists():
        raise SystemExit(f"Missing page {args.collation_page}")
    coll_text = args.collation_page.read_text(encoding="utf-8")
    # Place the before/after block after the opening recipe sentence.
    coll_anchor = (
        "This page is the operator recipe for **faster, UTF-8-capable** "
        "database defaults on PG **17+** (builtin provider). Older majors: "
        "use libc `\"C\"` / `C.UTF-8` or ICU as noted."
    )
    coll_text = ensure_marked_section(
        coll_text, COLLATION_H8_BEGIN, COLLATION_H8_END, coll_anchor
    )
    coll_text = replace_marked_block(
        coll_text,
        COLLATION_H8_BEGIN,
        COLLATION_H8_END,
        collation_h8_markdown(collation_df),
    )
    args.collation_page.write_text(coll_text, encoding="utf-8")
    print(f"Updated {args.collation_page}")

    intro = (
        "Per-query **hot** times (`min(try2, try3)`, seconds) across the farm faces. "
        "Published Intel/Spark/Mac pins use `work_mem=16GB`; siren’s first AMD cell "
        "is `work_mem=1GB` (parallel=8/jit=off). "
        "**CPU 8** (c8: Q1/2/3/4/7/8/20/25) is the warm fast-band latency / executor mark; "
        "**Hot 4** / **Hot 8** (h4: Q19/33/34/35; h8 adds Q6/13/14/15) are the warm "
        "Memory-mark numbers (parallel / large-`work_mem`; same query IDs as farm "
        "`cb_h4`/`cb_h8`; also the out-of-box Mac collation cliffs under stock Darwin — "
        "[collation]({{ '/platform/collation/' | relative_url }})). "
        "**Cold 6** (c6: Q1/2/3/4/7/8) is the drop-cache NVMe sequential-read study set. "
        "**CB16** is `1000 / geomean(hot)` over C8∪H8 (16 of 43); full-suite "
        "**score** uses all 43. Package power uses the same 1-second collectors as "
        "SELECT/OSM (`PkgWatt` / Darwin / Spark); **average watts** is the ranking "
        "power metric. Methodology notes: "
        "[ClickBench README](https://github.com/ClickHouse/ClickBench/blob/main/README.md)."
    )
    text = re.sub(
        r"Per-query \*\*hot\*\* times.*?(?=\n\nRegenerate:)",
        intro,
        text,
        count=1,
        flags=re.S,
    )

    regen = (
        "Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR=\"$PWD/.matplotlib-cache\" "
        ".venv-graph/bin/python reports/clickbench-leaderboard.py --from-db` "
        "(faces hot + avg watts; Hot-8 platform scatters; C8/H8/CB16 suite; "
        "Abbey collation before/after)."
    )
    text = re.sub(r"Regenerate:.*", regen, text, count=1)

    args.page.write_text(text, encoding="utf-8")
    print(f"Updated {args.page}")


if __name__ == "__main__":
    main()
