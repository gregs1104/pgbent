#!/usr/bin/env python3
"""
ClickBench leaderboard: Performance vs. Power.

Writes the three-server face hot table (work_mem=16GB) into
docs/leaderboards/clickbench-performance-power.md.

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

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_paths import REPO_ROOT

DEFAULT_CONN = "host=localhost dbname=results user=gsmith password=secret"
SQL_PATH = REPO_ROOT / "reports" / "clickbench-faces-hot.sql"
POWER_PAGE = REPO_ROOT / "docs" / "leaderboards" / "clickbench-performance-power.md"
BLOCK_BEGIN = "<!-- clickbench-leaderboard:begin -->"
BLOCK_END = "<!-- clickbench-leaderboard:end -->"

# Display order: Intel → Spark → Mac (hot table + Suite).
SERVERS = ("twilight", "court", "abbey")
# Short CPU labels for the hot-by-query table; Suite keeps server + cpu.
SHORT_CPU = {
    "twilight": "i5-13600K",
    "court": "NVIDIA P4242",
    "abbey": "M4 Max",
}
H4 = (19, 33, 34, 35)
H8 = (6, 13, 14, 15, 19, 33, 34, 35)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Write ClickBench Performance vs. Power hot table"
    )
    parser.add_argument(
        "--from-db",
        action="store_true",
        help="Query the results DB and update docs/leaderboards/clickbench-performance-power.md",
    )
    parser.add_argument("--sql", type=Path, default=SQL_PATH)
    parser.add_argument("--page", type=Path, default=POWER_PAGE)
    parser.add_argument("--conn", default=os.environ.get("RESULTS_CONN", DEFAULT_CONN))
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


def block_markdown(df: pd.DataFrame) -> str:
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

    summary_cols = ["server", "cpu", "set", "hot_geomean", "cb_h4", "cb_h8", "score"]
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
        f"(Q19/33/34/35 everywhere ≥~40s; plus Q6/13/14/15 for Mac-only 100s+ cliffs).\n\n"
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
    raise SystemExit(f"Missing {begin} / {end} markers in {POWER_PAGE.name}")


def main() -> None:
    args = parse_args()
    if not args.from_db:
        raise SystemExit("Generate with --from-db")

    df = fetch_sql_table(args.sql, args.conn)
    inner = block_markdown(df)
    if not args.page.exists():
        raise SystemExit(f"Missing page {args.page}")
    text = args.page.read_text(encoding="utf-8")
    # Keep the static intro; only replace the marked block.
    args.page.write_text(
        replace_marked_block(text, BLOCK_BEGIN, BLOCK_END, inner),
        encoding="utf-8",
    )
    print(f"Updated {args.page}")


if __name__ == "__main__":
    main()
