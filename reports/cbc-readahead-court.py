#!/usr/bin/env python3
"""Court CBC selectr read-ahead ladder (set 41) for the Linux platform page."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt

from pg18_style import ANNOTATION_FONTSIZE, use_pg18_style

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / "docs" / "images" / "cbc-readahead-court.png"

# Court set 41: selectr only, ascending+descending passes aggregated by multi=RA KB.
# Peak/avg from nvme0n1_rMB/s → GB/s.
ROWS = (
    # ra_kb, peak_gbs, avg_gbs
    (128, 8.81, 7.61),
    (256, 8.64, 7.19),
    (512, 8.65, 7.37),
    (1024, 9.09, 7.75),
    (2048, 10.59, 9.18),
    (4096, 9.50, 8.23),
    (8192, 9.26, 8.25),
)


def main() -> int:
    use_pg18_style()
    ra = [r[0] for r in ROWS]
    peak = [r[1] for r in ROWS]
    avg = [r[2] for r in ROWS]

    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    ax.plot(ra, peak, marker="o", linewidth=2.4, color="#1f77b4", label="peak")
    ax.plot(ra, avg, marker="s", linewidth=2.0, color="#ff7f0e", label="avg")
    ax.set_xscale("log", base=2)
    ax.set_xticks(ra)
    ax.set_xticklabels([str(v) for v in ra])
    ax.set_xlabel("read_ahead_kb")
    ax.set_ylabel("NVMe read GB/s")
    ax.set_ylim(6.5, 11.2)
    ax.grid(True, which="major", linestyle="--", alpha=0.4)
    ax.legend(loc="upper left", frameon=False)

    # Call out the lab default / hotspot (keep label inside the axes).
    hot_x, hot_y = 2048, 10.59
    ax.annotate(
        "2048 (lab default)",
        xy=(hot_x, hot_y),
        xytext=(1100, 10.25),
        textcoords="data",
        fontsize=ANNOTATION_FONTSIZE,
        arrowprops=dict(arrowstyle="->", color="#333333", lw=1.2),
        ha="right",
        va="center",
    )

    ax.set_title("NVIDIA P4242 CBC selectr: OS read-ahead ladder", pad=12)
    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=160)
    print(f"Wrote {OUT}")
    plt.close(fig)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
