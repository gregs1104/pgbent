#!/usr/bin/env python3
"""Starter isometric CBC cube (hex silhouette) for the face-browser sketch.

Three faces meeting at the near corner:
  write% — selectr · vacuum · cluster · ctas
  dur    — replica/on · minimal/off  (two today; four later)
  par    — Ver/W/G ladder (label only on the starter)

  MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-iso-cube.py
"""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "images" / "cbc-iso-cube-starter.png"

# True isometric: three unit axes at 120°. Near corner at origin in plot space.
# Horizontal right = +X, up = +Y. Edges length L.
L = 1.0
DEG = math.pi / 180.0
# Edge directions from near corner (center of hex).
#   write%:  +30° (up-right)
#   dur:    +150° (up-left)
#   par:    +270° (down)
DIRS = {
    "write%": (math.cos(30 * DEG), math.sin(30 * DEG)),
    "dur": (math.cos(150 * DEG), math.sin(150 * DEG)),
    "par": (math.cos(270 * DEG), math.sin(270 * DEG)),
}


def v(ax_name: str, t: float = 1.0) -> tuple[float, float]:
    dx, dy = DIRS[ax_name]
    return (t * L * dx, t * L * dy)


def add(a: tuple[float, float], b: tuple[float, float]) -> tuple[float, float]:
    return (a[0] + b[0], a[1] + b[1])


def face(a: str, b: str) -> list[tuple[float, float]]:
    """Rhombus: origin → a → a+b → b."""
    o = (0.0, 0.0)
    pa, pb = v(a), v(b)
    return [o, pa, add(pa, pb), pb]


def main() -> None:
    # Structural diagram — keep type modest (not the PG18 snapshot 2× scale).
    plt.rcParams.update({"font.size": 11})
    fig, ax = plt.subplots(figsize=(7.2, 6.4))

    faces = [
        ("write%", "dur", "#4C78A8", 0.35),
        ("write%", "par", "#F58518", 0.35),
        ("dur", "par", "#54A24B", 0.35),
    ]
    for a, b, color, alpha in faces:
        poly = Polygon(
            face(a, b),
            closed=True,
            facecolor=color,
            edgecolor="#222222",
            linewidth=1.4,
            alpha=alpha,
            zorder=1,
        )
        ax.add_patch(poly)

    # Axis spines from near corner.
    for name, color in (("write%", "#4C78A8"), ("dur", "#54A24B"), ("par", "#F58518")):
        end = v(name)
        ax.plot([0, end[0]], [0, end[1]], color=color, lw=2.0, zorder=3)
        ax.plot(end[0], end[1], "o", color=color, ms=5, zorder=4)

    # write% ticks (4): selectr, vacuum, cluster, ctas along write% edge.
    write_labels = ["selectr", "vacuum", "cluster", "ctas"]
    for i, lab in enumerate(write_labels):
        t = (i + 1) / 4.0
        p = v("write%", t)
        # tick mark perpendicular-ish toward face interior
        ax.plot(p[0], p[1], "o", color="#4C78A8", ms=4.5, zorder=5)
        off = (0.06, 0.04) if i < 2 else (0.02, 0.08)
        ax.text(
            p[0] + off[0],
            p[1] + off[1],
            lab,
            fontsize=8,
            color="#1a1a1a",
            ha="left",
            va="bottom",
            zorder=6,
        )

    # dur ticks (2 today).
    for t, lab in ((0.5, "replica/on"), (1.0, "minimal/off")):
        p = v("dur", t)
        ax.plot(p[0], p[1], "o", color="#54A24B", ms=4.5, zorder=5)
        ax.text(
            p[0] - 0.04,
            p[1] + 0.05,
            lab,
            fontsize=8,
            color="#1a1a1a",
            ha="right",
            va="bottom",
            zorder=6,
        )

    # par: single ladder callout (detail is Ver/W/G, not every tick here).
    p = v("par", 0.65)
    ax.text(
        p[0],
        p[1] - 0.12,
        "par\nVer/W/G ladder",
        fontsize=9,
        color="#1a1a1a",
        ha="center",
        va="top",
        zorder=6,
    )

    # Face titles near rhombus centroids.
    def mid(a: str, b: str) -> tuple[float, float]:
        pts = face(a, b)
        return (
            sum(p[0] for p in pts) / 4.0,
            sum(p[1] for p in pts) / 4.0,
        )

    ax.text(*mid("write%", "dur"), "write%", fontsize=11, ha="center", va="center", fontweight="medium")
    ax.text(*mid("write%", "par"), "write% × par", fontsize=9, ha="center", va="center", color="#444444")
    ax.text(*mid("dur", "par"), "dur × par", fontsize=9, ha="center", va="center", color="#444444")

    ax.text(
        0.0,
        0.08,
        "near corner",
        fontsize=7,
        ha="center",
        va="bottom",
        color="#666666",
    )
    ax.plot(0, 0, "o", color="#111111", ms=5, zorder=7)

    ax.set_aspect("equal")
    ax.axis("off")
    pad = 0.35
    ax.set_xlim(-L - pad, L + pad)
    ax.set_ylim(-L - pad, L + 0.55)
    ax.set_title("CBC iso cube (starter) — high scale × low concurrency", fontsize=12, pad=8)

    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=160)
    plt.close(fig)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
