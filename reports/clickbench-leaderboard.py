#!/usr/bin/env python3
"""
ClickBench leaderboard: Performance vs. Power.

Writes the farm face hot table into
docs/leaderboards/clickbench-performance-power.md, plus:
  - suite average / peak package watts across the 43 faces
  - score vs average-watts scatter (prefer avg W over package energy)
  - cb-h8 per-query platform scatters: hot seconds vs average watts
    (one chart per hard query; no single-host traces)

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
POWER_PAGE = REPO_ROOT / "docs" / "leaderboards" / "clickbench-performance-power.md"
WATTS_IMAGE = REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-watts.png"
# Legacy artifacts removed on regen once platform face charts landed.
LEGACY_JOULES_IMAGE = (
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-joules.png"
)
LEGACY_TRACE_IMAGES = (
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-load-disk.png",
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-query-power.png",
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-query-runnable.png",
    # Retired single-host cb-h8 package-power time series.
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
# Older marker names — rewritten to WATTS_* on regen.
JOULES_BEGIN = "<!-- clickbench-leaderboard-joules:begin -->"
JOULES_END = "<!-- clickbench-leaderboard-joules:end -->"
H8_BEGIN = "<!-- clickbench-leaderboard-h8-power:begin -->"
H8_END = "<!-- clickbench-leaderboard-h8-power:end -->"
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
H4 = (19, 33, 34, 35)
H8_ONLY = (6, 13, 14, 15)  # Mac-cliff adds on top of H4
H8 = H8_ONLY + H4
# Page / chart order: shared hard set first, then H8 additions.
H8_DISPLAY = H4 + H8_ONLY
SCATTER_MARKER_SIZE = 90

WATTS_LABEL_OVERRIDES = {
    # Same short labels as the suite table / H8 scatters.
    "M4 Max": LabelOffset(0, 16, ha="center", va="bottom"),
    "NVIDIA P4242": LabelOffset(0, -16, ha="center", va="top"),
    "i5-13600K": LabelOffset(-16, 0, ha="right", va="center"),
    "R5 9600X": LabelOffset(16, 0, ha="left", va="center"),
}

# Short labels on the crowded Apple-cliff queries.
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
    parser.add_argument("--page", type=Path, default=POWER_PAGE)
    parser.add_argument("--watts-image", type=Path, default=WATTS_IMAGE)
    parser.add_argument(
        "--h8-image-dir",
        type=Path,
        default=REPO_ROOT / "docs" / "images",
        help="Directory for clickbench-leaderboard-qN-scatter.png",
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

        def hard_sum(qs: tuple[int, ...]) -> float | None:
            vals = [by_q[q] for q in qs if q in by_q]
            if len(vals) != len(qs):
                return None
            return sum(vals)

        stats[server] = {
            "n": float(len(by_q)),
            "hot_geomean": gm,
            "cb_h4": hard_sum(H4),
            "cb_h8": hard_sum(H8),
            "score": round(1000.0 / gm) if gm else None,
        }
    return stats


def power_by_server(power_df: pd.DataFrame) -> dict[str, dict[str, float | None]]:
    out: dict[str, dict[str, float | None]] = {}
    for _, row in power_df.iterrows():
        server = str(row["server"])
        out[server] = {
            "suite_kj": float(row["suite_kj"]) if not pd.isna(row["suite_kj"]) else None,
            "h4_kj": float(row["h4_kj"]) if not pd.isna(row["h4_kj"]) else None,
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
    """One platform scatter per cb-h8 query: hot seconds vs average watts."""
    if h8_df.empty:
        print("No cb-h8 face rows — skipping hard-query scatters")
        return []

    missing_q = [q for q in H8 if h8_df[h8_df["q"] == q].empty]
    if missing_q:
        raise SystemExit(f"Missing cb-h8 queries in face power data: {missing_q}")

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


def h8_scatter_markdown(queries: list[int]) -> str:
    if not queries:
        return (
            f"{H8_BEGIN}\n\n"
            "_No cb-h8 platform scatters yet._\n\n"
            f"{H8_END}"
        )
    h4 = [q for q in queries if q in H4]
    h8_only = [q for q in queries if q in H8_ONLY]
    parts = [
        f"{H8_BEGIN}\n",
        "---\n",
        "## Hard-query platform scatters\n",
        "Hot time vs average package watts on twilight / siren / court / abbey. "
        "Y is inverted so **faster is up**; left is cooler. **cb-h4** is "
        "Q19/33/34/35; **cb-h8** adds Q6/13/14/15 (parallel/`work_mem` CPU mark; "
        "Abbey here is the builtin `C.UTF-8` pin).\n",
        "On the queries that take a while on every system (Q19/Q33/Q34/Q35), "
        "the M4 Max often leads at much lower package power.\n",
    ]
    for q in h4:
        parts.append(
            f"![ClickBench Q{q} hot time vs average package power]"
            f"({{{{ '/images/{H8_SCATTER_IMAGE_TMPL.format(q=q)}' | relative_url }}}})\n"
        )
    parts.append(
        "With locale pinned, Q6/Q13/Q14/Q15 no longer show Darwin sort cliffs — "
        "architecture splits (Mac vs AMD vs Intel) show through at similar "
        "hot times and very different watts. Stock `en_US.UTF-8` Mac cliffs "
        "remain in the results DB tagged `(stock Darwin)` for platform "
        "validation ([collation]({{ '/platform/collation/' | relative_url }})).\n"
    )
    for q in h8_only:
        parts.append(
            f"![ClickBench Q{q} hot time vs average package power]"
            f"({{{{ '/images/{H8_SCATTER_IMAGE_TMPL.format(q=q)}' | relative_url }}}})\n"
        )
    parts.append(f"\n{H8_END}")
    return "\n".join(parts)


def detail_markdown(df: pd.DataFrame) -> str:
    """Full per-query hot table — appendix after the hard-query story."""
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
        "hot_geomean",
        "cb_h4",
        "cb_h8",
        "score",
        "avg_pkg",
        "max_pkg",
    ]
    summary_rows = [
        {
            "server": server,
            "cpu": SHORT_CPU[server],
            "set": sets.get(server, ""),
            "hot_geomean": fmt_hot(stats[server]["hot_geomean"]),
            "cb_h4": fmt_sum(stats[server]["cb_h4"]),
            "cb_h8": fmt_sum(stats[server]["cb_h8"]),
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

    # Suite → score-vs-watts (per-query table is DETAIL after hard scatters).
    return (
        f"{BLOCK_BEGIN}\n\n"
        f"Face hot times on **twilight** / **siren** / **court** / **abbey** "
        f"({set_note}). "
        f"**Hot** is `min(try2, try3)` seconds (lower better). "
        f"**score** is `round(1000 / geomean(hot))` over all 43; "
        f"**cb-h4** / **cb-h8** sum hard-part hot seconds "
        f"(Q19/33/34/35; plus Q6/13/14/15 — parallel/`work_mem` CPU mark; "
        f"stock Darwin cliffs stay in set tagged `(stock Darwin)`, not this board). "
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
    """Drop retired standalone sections once watts lives inside the main block."""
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

    regen = (
        "Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR=\"$PWD/.matplotlib-cache\" "
        ".venv-graph/bin/python reports/clickbench-leaderboard.py --from-db` "
        "(faces hot + avg watts; cb-h8 platform scatters)."
    )
    text = re.sub(r"Regenerate:.*", regen, text, count=1)

    args.page.write_text(text, encoding="utf-8")
    print(f"Updated {args.page}")


if __name__ == "__main__":
    main()
