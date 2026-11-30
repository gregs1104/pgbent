#!/usr/bin/env python3
"""
ClickBench leaderboard: Performance vs. Power.

Writes the three-server face hot table (work_mem=16GB) into
docs/leaderboards/clickbench-performance-power.md, plus:
  - suite package energy (sum of 1s integrals over the 43 faces)
  - score vs suite-kJ scatter
  - load-disk + query package-power + query runnable traces from the best
    full load/query pair that has power samples (usually court)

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
from metric_series import (
    fetch_disk_avg_max,
    fetch_metric_avg_max,
    fetch_power_avg_max,
    legend_avg_max,
    plot_avg_max,
)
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
PAIR_SQL = REPO_ROOT / "reports" / "clickbench-leaderboard.sql"
POWER_PAGE = REPO_ROOT / "docs" / "leaderboards" / "clickbench-performance-power.md"
JOULES_IMAGE = REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-joules.png"
LOAD_DISK_IMAGE = REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-load-disk.png"
QUERY_POWER_IMAGE = (
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-query-power.png"
)
QUERY_RUNNABLE_IMAGE = (
    REPO_ROOT / "docs" / "images" / "clickbench-leaderboard-query-runnable.png"
)
BLOCK_BEGIN = "<!-- clickbench-leaderboard:begin -->"
BLOCK_END = "<!-- clickbench-leaderboard:end -->"
JOULES_BEGIN = "<!-- clickbench-leaderboard-joules:begin -->"
JOULES_END = "<!-- clickbench-leaderboard-joules:end -->"
TRACES_BEGIN = "<!-- clickbench-leaderboard-traces:begin -->"
TRACES_END = "<!-- clickbench-leaderboard-traces:end -->"

# Display order: Intel → Spark → Mac (hot table + Suite).
SERVERS = ("twilight", "court", "abbey")
SHORT_CPU = {
    "twilight": "i5-13600K",
    "court": "NVIDIA P4242",
    "abbey": "M4 Max",
}
FULL_CPU = {
    "twilight": "i5-13600K",
    "court": "NVIDIA P4242",
    "abbey": "Apple M4 Max Studio",
}
H4 = (19, 33, 34, 35)
H8 = (6, 13, 14, 15, 19, 33, 34, 35)
SCATTER_MARKER_SIZE = 90
QUERY_PARALLEL_METRIC = "r"
# Prefer court for methodology traces (complete power + disk); then twilight.
TRACE_SERVER_PREF = ("court", "twilight", "abbey")

JOULES_LABEL_OVERRIDES = {
    # Apple and NVIDIA sit close in kJ (~91 vs ~97); pull labels apart.
    "Apple M4 Max Studio": LabelOffset(-18, -14, ha="right", va="top"),
    "NVIDIA P4242": LabelOffset(0, 16, ha="center", va="bottom"),
    "i5-13600K": LabelOffset(-16, 0, ha="right", va="center"),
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
    parser.add_argument("--pair-sql", type=Path, default=PAIR_SQL)
    parser.add_argument("--page", type=Path, default=POWER_PAGE)
    parser.add_argument("--joules-image", type=Path, default=JOULES_IMAGE)
    parser.add_argument("--load-disk-image", type=Path, default=LOAD_DISK_IMAGE)
    parser.add_argument("--query-power-image", type=Path, default=QUERY_POWER_IMAGE)
    parser.add_argument(
        "--query-runnable-image", type=Path, default=QUERY_RUNNABLE_IMAGE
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


def plot_score_vs_joules(
    stats: dict[str, dict[str, float | None]],
    power: dict[str, dict[str, float | None]],
    output: Path,
    show: bool = False,
) -> pd.DataFrame:
    rows = []
    for server in SERVERS:
        score = stats.get(server, {}).get("score")
        kj = power.get(server, {}).get("suite_kj")
        if score is None or kj is None:
            continue
        rows.append(
            {
                "server": server,
                "cpu": FULL_CPU[server],
                "score": float(score),
                "kj": float(kj),
            }
        )
    pts = pd.DataFrame(rows)
    if pts.empty:
        raise SystemExit("No face suite package_joules for score-vs-kJ chart")

    use_pg18_style()
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    colors = [cpu_color(c) for c in pts["cpu"]]
    ax.scatter(pts["kj"], pts["score"], s=SCATTER_MARKER_SIZE, c=colors, zorder=3)
    xmax = float(pts["kj"].max())
    ymax = float(pts["score"].max())
    ax.set_xlim(-xmax * 0.04, xmax * 1.14)
    ax.set_ylim(0, ymax * 1.22)
    ax.set_xlabel("Package energy (kJ)")
    ax.set_ylabel("ClickBench score")
    ax.set_title("ClickBench Score vs Total Power Use")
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
        pts["kj"],
        pts["score"],
        colors,
        16,
        overrides=JOULES_LABEL_OVERRIDES,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=160, bbox_inches="tight")
    print(f"Wrote {output} ({len(pts)} systems)")
    if show:
        plt.show()
    plt.close(fig)
    return pts


def joules_takeaway(pts: pd.DataFrame) -> str:
    if pts.empty or len(pts) < 2:
        return ""
    cpu = pts["cpu"].astype(str)
    apple = pts[cpu.str.contains("Apple", case=False, regex=False)]
    others = pts[~cpu.str.contains("Apple", case=False, regex=False)]
    if apple.empty or others.empty:
        return ""
    # Score leader among non-Apple (court or twilight); Apple is the energy foil.
    fast = others.sort_values("score", ascending=False).iloc[0]
    arm = apple.sort_values("kj", ascending=True).iloc[0]
    score_x = float(fast["score"]) / float(arm["score"])
    joule_x = float(fast["kj"]) / float(arm["kj"])
    bits = [
        f"**{fast['cpu']}** scores **{int(fast['score'])}** at "
        f"**{fmt_num(fast['kj'], 1)} kJ**; **{arm['cpu']}** scores "
        f"**{int(arm['score'])}** at **{fmt_num(arm['kj'], 1)} kJ** "
        f"(**{score_x:.1f}×** score, **{joule_x:.1f}×** joules)."
    ]
    peers = others[others["cpu"] != fast["cpu"]]
    if not peers.empty:
        peer = peers.sort_values("score", ascending=False).iloc[0]
        peer_x = float(fast["score"]) / float(peer["score"])
        bits.append(
            f"Versus **{peer['cpu']}** the score ratio is **{peer_x:.2f}×** "
            f"({int(fast['score'])} vs {int(peer['score'])})."
        )
    bits.append(
        "**kJ** is the sum of 1-second package integrals over the 43 hot faces "
        "(same collectors as SELECT/OSM)."
    )
    return " ".join(bits)


def pick_trace_host(pair_df: pd.DataFrame) -> str | None:
    """Host whose query phase has package power samples."""
    if pair_df.empty:
        return None
    query = pair_df[pair_df["phase"] == "query"].copy()
    if query.empty:
        return None
    query["has_pwr"] = query["joules"].notna() & (query["joules"] > 0)
    for server in TRACE_SERVER_PREF:
        hit = query[(query["server"] == server) & query["has_pwr"]]
        if not hit.empty:
            return server
    hit = query[query["has_pwr"]]
    return str(hit.iloc[0]["server"]) if not hit.empty else None


def short_disk(raw) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if text.startswith("Samsung MZAL"):
        return "Samsung MZAL"
    return text


def disk_title(cpu: str, disk: str, mode: str) -> str:
    if not disk:
        return f"{cpu} ClickBench load disk"
    if mode == "combined":
        return f"{cpu} ClickBench load disk · {disk}"
    return f"{cpu} ClickBench load disk · {disk} read+write"


def plot_phase_traces(
    pair_df: pd.DataFrame,
    conn: str,
    load_disk_path: Path,
    query_power_path: Path,
    query_runnable_path: Path,
    show: bool = False,
) -> dict[str, object] | None:
    server = pick_trace_host(pair_df)
    if server is None:
        print("No load/query pair with package power — skipping traces")
        return None

    host = pair_df[pair_df["server"] == server]
    load = host[host["phase"] == "load"]
    query = host[host["phase"] == "query"]
    if query.empty:
        raise SystemExit(f"No query-phase row for {server} traces")

    cpu = str(query.iloc[0]["cpu"]).strip()
    disk_label, disk_mode = "", ""
    query_test = int(query.iloc[0]["test"])

    if not load.empty:
        load_test = int(load.iloc[0]["test"])
        disk_df, disk_label, disk_mode = fetch_disk_avg_max(conn, server, load_test)
        if disk_df.empty:
            print(f"No disk series for {server} load test {load_test} — skip load chart")
        else:
            avg_l, max_l = legend_avg_max(disk_df, "MB/s")
            plot_avg_max(
                disk_df,
                load_disk_path,
                title=disk_title(cpu, disk_label, disk_mode),
                ylabel="MB/s",
                avg_legend=avg_l,
                max_legend=max_l,
                show=show,
            )

    power_df = fetch_power_avg_max(conn, server, query_test)
    if power_df.empty:
        raise SystemExit(f"No package power series for {server} query test {query_test}")
    avg_l, max_l = legend_avg_max(power_df, "W")
    plot_avg_max(
        power_df,
        query_power_path,
        title=f"{cpu} ClickBench query · package power",
        ylabel="Watts",
        avg_legend=avg_l,
        max_legend=max_l,
        show=show,
    )

    run_df = fetch_metric_avg_max(
        conn, server, query_test, QUERY_PARALLEL_METRIC, dbagg="minute"
    )
    if run_df.empty:
        print(
            f"No {QUERY_PARALLEL_METRIC!r} series for {server} query test {query_test} "
            "— skip runnable chart"
        )
        runnable_ok = False
    else:
        avg_l, max_l = legend_avg_max(run_df, "runnable", digits=1)
        plot_avg_max(
            run_df,
            query_runnable_path,
            title=f"{cpu} ClickBench query · vmstat runnable (r)",
            ylabel="Runnable processes",
            avg_legend=avg_l,
            max_legend=max_l,
            show=show,
        )
        runnable_ok = True

    return {
        "server": server,
        "cpu": cpu,
        "set": int(query.iloc[0]["set"]),
        "query_test": query_test,
        "load_test": int(load.iloc[0]["test"]) if not load.empty else None,
        "disk": short_disk(query.iloc[0].get("disk")),
        "disk_label": disk_label,
        "disk_mode": disk_mode,
        "avg_pkg": query.iloc[0].get("avg_pkg"),
        "max_pkg": query.iloc[0].get("max_pkg"),
        "kj": query.iloc[0].get("joules"),
        "score": query.iloc[0].get("tps"),
        "runnable_ok": runnable_ok,
        "load_ok": bool(not load.empty and load_disk_path.exists()),
    }


def traces_markdown(meta: dict[str, object] | None) -> str:
    if meta is None:
        return (
            f"{TRACES_BEGIN}\n\n"
            "_No finished load/query pair with package power samples yet._\n\n"
            f"{TRACES_END}"
        )

    cpu = meta["cpu"]
    server = meta["server"]
    set_id = meta["set"]
    disk = meta.get("disk_label") or meta.get("disk") or ""
    mode = meta.get("disk_mode") or ""
    if mode == "combined":
        disk_note = f" Disk is Darwin combined throughput (`{disk}_MB/s`)." if disk else ""
    else:
        disk_note = (
            f" Disk is combined read+write on data volume `{disk}`." if disk else ""
        )

    parts = [
        f"{TRACES_BEGIN}\n",
        f"Methodology traces from **{server}** ({cpu}), set **{set_id}** — best "
        f"finished full-suite **query** cell"
        + (
            f" (score **{fmt_num(meta.get('score'), 0)}**, "
            f"avg **{fmt_num(meta.get('avg_pkg'), 1)} W** / "
            f"peak **{fmt_num(meta.get('max_pkg'), 1)} W** / "
            f"**{fmt_num(float(meta['kj']) / 1000.0, 1)} kJ**)."
            if meta.get("kj") is not None and not (isinstance(meta["kj"], float) and math.isnan(meta["kj"]))
            else "."
        ),
        " Face **suite_kj** above is the sum over the 43 hot faces; these charts "
        "are the continuous load + 43-query cells that share the same collectors.\n",
    ]

    if meta.get("load_ok"):
        parts.append(
            "**Load disk** — minute buckets of the owned 1-second iostat collectors "
            "on the COPY/`VACUUM` cell. Average is what a minute-grained sample would "
            "report; Maximum is the peak 1-second reading in that minute."
            + disk_note
            + "\n\n"
            "![ClickBench load disk average vs 1-second maximum]"
            "({{ '/images/clickbench-leaderboard-load-disk.png' | relative_url }})\n"
        )

    parts.append(
        "**Query package power** — minute buckets of the owned 1-second package "
        "collectors (`PkgWatt` / Darwin `Combined_Power_mW` / Spark "
        "`soc_pkg_power2_input`) on the 43-query cell.\n\n"
        "![ClickBench query package power average vs 1-second maximum]"
        "({{ '/images/clickbench-leaderboard-query-power.png' | relative_url }})\n"
    )

    if meta.get("runnable_ok"):
        parts.append(
            "**Query parallelism** — minute buckets of vmstat **`r`** (runnable "
            "processes) on the same query cell. Owned second-grain stand-in for "
            "system load average on this farm (we do not yet store "
            "`/proc/loadavg`).\n\n"
            "![ClickBench query runnable average vs 1-second maximum]"
            "({{ '/images/clickbench-leaderboard-query-runnable.png' | relative_url }})\n"
        )

    parts.append(f"\n{TRACES_END}")
    return "\n".join(parts)


def joules_markdown(pts: pd.DataFrame) -> str:
    takeaway = joules_takeaway(pts)
    body = (
        "Speed vs energy for the published face pins (`work_mem=16GB`). **Score** is "
        "`1000 / geomean(hot)` over all 43; **kJ** is total package energy from the "
        "1-second power integral summed across those face tests."
    )
    if takeaway:
        body = f"{body}\n\n{takeaway}"
    return (
        f"{JOULES_BEGIN}\n\n"
        "![ClickBench score vs package energy]"
        "({{ '/images/clickbench-leaderboard-joules.png' | relative_url }})\n\n"
        f"{body}\n\n"
        f"{JOULES_END}"
    )


def block_markdown(
    df: pd.DataFrame,
    power: dict[str, dict[str, float | None]],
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
        "suite_kj",
        "h4_kj",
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
            "suite_kj": fmt_num(power.get(server, {}).get("suite_kj"), 1),
            "h4_kj": fmt_num(power.get(server, {}).get("h4_kj"), 1),
            "avg_pkg": fmt_num(power.get(server, {}).get("avg_pkg"), 1),
            "max_pkg": fmt_num(power.get(server, {}).get("max_pkg"), 1),
        }
        for server in SERVERS
    ]

    detail_cols = ["q"] + [SHORT_CPU[s] for s in SERVERS]
    detail_rows = [
        {
            "q": int(r["q"]),
            **{SHORT_CPU[s]: fmt_hot(r[s]) for s in SERVERS},
        }
        for _, r in df.iterrows()
    ]

    return (
        f"{BLOCK_BEGIN}\n\n"
        f"Face hot times on **twilight** / **court** / **abbey** "
        f"(`work_mem=16GB`, {set_note}). "
        f"**Hot** is `min(try2, try3)` seconds (lower better). "
        f"**score** is `round(1000 / geomean(hot))` over all 43; "
        f"**cb-h4** / **cb-h8** sum hard-part hot seconds "
        f"(Q19/33/34/35 everywhere ≥~40s; plus Q6/13/14/15 for Mac-only 100s+ cliffs). "
        f"**suite_kj** / **h4_kj** are package energy (kilojoules) from the 1-second "
        f"power integral over those faces; **avg_pkg** / **max_pkg** are watts.\n\n"
        f"**Suite**\n\n"
        f"{markdown_table(summary_rows, summary_cols)}\n\n"
        f"**Hot by query** (seconds)\n\n"
        f"{markdown_table(detail_rows, detail_cols)}\n\n"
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


def main() -> None:
    args = parse_args()
    if not args.from_db:
        raise SystemExit("Generate with --from-db")

    hot = fetch_sql_table(args.hot_sql, args.conn)
    power_df = fetch_sql_table(args.power_sql, args.conn)
    power = power_by_server(power_df)
    stats = suite_stats(hot)
    pts = plot_score_vs_joules(stats, power, args.joules_image, show=args.show)

    pair_df = fetch_sql_table(args.pair_sql, args.conn)
    meta = plot_phase_traces(
        pair_df,
        args.conn,
        args.load_disk_image,
        args.query_power_image,
        args.query_runnable_image,
        show=args.show,
    )

    if not args.page.exists():
        raise SystemExit(f"Missing page {args.page}")
    text = args.page.read_text(encoding="utf-8")
    text = ensure_marked_section(text, JOULES_BEGIN, JOULES_END, BLOCK_END)
    text = ensure_marked_section(text, TRACES_BEGIN, TRACES_END, JOULES_END)

    text = replace_marked_block(
        text, BLOCK_BEGIN, BLOCK_END, block_markdown(hot, power)
    )
    text = replace_marked_block(text, JOULES_BEGIN, JOULES_END, joules_markdown(pts))
    text = replace_marked_block(text, TRACES_BEGIN, TRACES_END, traces_markdown(meta))

    # Refresh regenerate hint in the static intro if present.
    text = re.sub(
        r"(Regenerate: `)[^`]+(`)",
        r"\1MPLBACKEND=Agg MPLCONFIGDIR=\"$PWD/.matplotlib-cache\" "
        r".venv-graph/bin/python reports/clickbench-leaderboard.py --from-db"
        r" (faces hot + package energy; load disk / query power / runnable traces)\2",
        text,
        count=1,
    )

    args.page.write_text(text, encoding="utf-8")
    print(f"Updated {args.page}")


if __name__ == "__main__":
    main()
