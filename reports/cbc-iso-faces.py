#!/usr/bin/env python3
"""CBC iso-cube faces as 2D GB/s heatmaps from the local results database.

Three faces:
  write% × parallel   — stages × Ver/W/G
  write% × durability — stages × durability
  durability × parallel — Ver/W/G (score = cluster GB/s)

Reads reports/cbc-iso-faces.sql against RESULTS_CONN (default dbname=results).
Empty cells stay blank when that server's copy has not landed a tick yet.

  MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-iso-faces.py
  MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-iso-faces.py --server court
"""

from __future__ import annotations

import argparse
import io
import os
import subprocess
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize

REPO = Path(__file__).resolve().parents[1]
SQL_PATH = REPO / "reports" / "cbc-iso-faces.sql"
OUT_DIR = REPO / "docs" / "images"
DEFAULT_CONN = os.environ.get("RESULTS_CONN", "dbname=results")
# Linux hosts that ran the CBC iso-face grid. Abbey is opt-in via --server.
DEFAULT_SERVERS = ("court", "siren", "twilight")

# Ordered low→high write% (placement on the write% axis).
# % splits are data-only disk ratios (WAL removed) from reports/rw-ratio.sql.
STAGES = ["selectr", "cluster", "vacuum", "ctas"]
STAGE_LABELS = {
    "selectr": "selectr\n(0% write)",
    "cluster": "cluster\n(55% read / 45% write)",
    "vacuum": "vacuum\n(50% read / 50% write)",
    "ctas": "ctas\n(100% write)",
}
DURS = ["replica/on", "minimal/off"]  # two today; second may be empty


def vwg_key(label: str) -> tuple:
    ver, w, g = label.split("/")
    return (int(ver), -1 if w == "-" else int(w), int(g))


def pivot_matrix(
    df: pd.DataFrame,
    rows: list[str],
    cols: list[str],
    row_col: str,
    col_col: str,
    *,
    agg: str = "first",
) -> np.ndarray:
    """Build a heatmap matrix. agg=max collapses extra free axes (high-score)."""
    mat = np.full((len(rows), len(cols)), np.nan)
    for i, r in enumerate(rows):
        for j, c in enumerate(cols):
            hit = df[(df[row_col] == r) & (df[col_col] == c)]
            if hit.empty:
                continue
            if agg == "max":
                mat[i, j] = float(hit["gbs"].max())
            else:
                mat[i, j] = float(hit["gbs"].iloc[0])
    return mat


def draw_heat(
    ax: plt.Axes,
    mat: np.ndarray,
    row_labels: list[str],
    col_labels: list[str],
    title: str,
    cmap,
    norm: Normalize,
) -> None:
    im = ax.imshow(mat, cmap=cmap, norm=norm, aspect="auto")
    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels, rotation=45, ha="right", fontsize=8)
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels, fontsize=8, linespacing=1.15)
    ax.set_title(title, fontsize=11)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            val = mat[i, j]
            if np.isnan(val):
                ax.text(j, i, "—", ha="center", va="center", color="#888888", fontsize=8)
            else:
                # Dark text on light cells, light on dark.
                tcolor = "#111111" if norm(val) < 0.55 else "#f7f7f7"
                ax.text(j, i, f"{val:.1f}", ha="center", va="center", color=tcolor, fontsize=8)
    return im


def sql_body(path: Path) -> str:
    lines = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.lstrip()
        if stripped.startswith("--") or stripped.startswith("\\"):
            continue
        lines.append(line)
    return "\n".join(lines).strip().rstrip(";")


def fetch_faces(sql_path: Path, conn: str) -> pd.DataFrame:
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


def chart_title(df: pd.DataFrame, server: str) -> str:
    cpu = ""
    if "cpu" in df.columns:
        names = [str(v) for v in df["cpu"].dropna().unique() if str(v).strip()]
        if names:
            cpu = names[0]
    label = f"{cpu} ({server})" if cpu else server
    return f"CBC iso faces — {label}"


def draw_server(df: pd.DataFrame, server: str, out: Path) -> None:
    vwgs = sorted(df["vwg"].unique(), key=vwg_key)

    # Face A: write% × par (all stages; durable slice when multiple durs exist)
    face_wp = pivot_matrix(df, STAGES, vwgs, "stage", "vwg", agg="max")

    # Face B: write% × dur — collapse across par with high-score (max GB/s)
    face_wd = pivot_matrix(df, STAGES, DURS, "stage", "dur", agg="max")

    # Face C: dur × par — cluster GB/s as the face score
    cluster = df[df["stage"] == "cluster"]
    face_dp = np.full((len(DURS), len(vwgs)), np.nan)
    for i, d in enumerate(DURS):
        for j, v in enumerate(vwgs):
            hit = cluster[(cluster["dur"] == d) & (cluster["vwg"] == v)]
            if not hit.empty:
                face_dp[i, j] = float(hit["gbs"].max())

    vals = np.concatenate(
        [face_wp[~np.isnan(face_wp)], face_wd[~np.isnan(face_wd)], face_dp[~np.isnan(face_dp)]]
    )
    vmin, vmax = float(vals.min()), float(vals.max())
    norm = Normalize(vmin=vmin, vmax=vmax)
    cmap = plt.cm.YlOrRd

    plt.rcParams.update({"font.size": 10})
    fig, axes = plt.subplots(3, 1, figsize=(10.5, 9.5), constrained_layout=True)
    fig.suptitle(chart_title(df, server), fontsize=13)

    stage_labels = [STAGE_LABELS[s] for s in STAGES]
    draw_heat(axes[0], face_wp, stage_labels, vwgs, "write% × parallel", cmap, norm)
    axes[0].set_ylabel("write%")
    axes[0].set_xlabel("parallel (Ver/W/G)")

    draw_heat(
        axes[1],
        face_wd,
        stage_labels,
        DURS,
        "write% × durability (cell = max GB/s over parallel)",
        cmap,
        norm,
    )
    axes[1].set_ylabel("write%")
    axes[1].set_xlabel("durability")

    draw_heat(
        axes[2],
        face_dp,
        DURS,
        vwgs,
        "durability × parallel (cell = cluster GB/s)",
        cmap,
        norm,
    )
    axes[2].set_ylabel("durability")
    axes[2].set_xlabel("parallel (Ver/W/G)")

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar = fig.colorbar(sm, ax=axes, fraction=0.025, pad=0.02)
    cbar.set_label("GB/s")

    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=160)
    plt.close(fig)
    print(f"wrote {out}")
    print(f"GB/s range {vmin:.1f}–{vmax:.1f}; vwgs={vwgs}")
    durs = sorted(df["dur"].unique())
    print(f"durs={durs}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", help="draw one server; default is every server in the query")
    ap.add_argument("--conn", default=DEFAULT_CONN)
    ap.add_argument("--csv", type=Path, help="optional CSV override (server,vwg,dur,stage,gbs,set)")
    ap.add_argument("--out", type=Path, help="output PNG; only valid with --server")
    args = ap.parse_args()

    if args.csv:
        df = pd.read_csv(args.csv)
    else:
        df = fetch_faces(SQL_PATH, args.conn)

    if args.server:
        servers = [args.server]
    else:
        servers = [s for s in DEFAULT_SERVERS if s in set(df["server"])]

    if args.out and len(servers) != 1:
        raise SystemExit("--out requires --server")

    drew = 0
    for server in servers:
        sub = df[df["server"] == server].copy()
        if sub.empty:
            print(f"skip {server}: no local CBC face rows")
            continue
        out = args.out or (OUT_DIR / f"cbc-iso-faces-{server}.png")
        draw_server(sub, server, out)
        drew += 1
    if drew == 0:
        raise SystemExit("No iso-face rows to draw")


if __name__ == "__main__":
    main()
