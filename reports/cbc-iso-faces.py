#!/usr/bin/env python3
"""CBC iso-cube faces as 2D GB/s heatmaps for one server (starter).

Three faces:
  write% × parallel   — stages × Ver/W/G
  write% × durability — stages × durability
  durability × parallel — Ver/W/G (score = cluster GB/s)

Input CSV columns: vwg,dur,stage,gbs,set
  MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-iso-faces.py \\
    --csv /tmp/twilight-cbc-faces.csv --server twilight
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize

REPO = Path(__file__).resolve().parents[1]
OUT_DEFAULT = REPO / "docs" / "images" / "cbc-iso-faces-twilight.png"

# Ordered low→high write% (placement on the write% axis).
# % splits are estimates — TODO measure from CBC rMB/wMB (see documentation.md).
STAGES = ["selectr", "cluster", "vacuum", "ctas"]
STAGE_LABELS = {
    "selectr": "selectr\n(0% write)",
    "cluster": "cluster\n(60% read / 40% write)",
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--server", default="twilight")
    ap.add_argument("--out", type=Path, default=OUT_DEFAULT)
    args = ap.parse_args()

    df = pd.read_csv(args.csv, header=None, names=["vwg", "dur", "stage", "gbs", "set"])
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
    fig.suptitle(
        f"CBC iso faces — {args.server} (GB/s heatmaps)",
        fontsize=13,
    )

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

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, dpi=160)
    plt.close(fig)
    print(f"wrote {args.out}")
    print(f"GB/s range {vmin:.1f}–{vmax:.1f}; vwgs={vwgs}")
    durs = sorted(df["dur"].unique())
    print(f"durs={durs}")


if __name__ == "__main__":
    main()
