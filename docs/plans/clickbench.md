---
layout: home
title: ClickBench faces and Darwin cliffs
permalink: /plans/clickbench/
parent: Development plans
nav_order: 7
---

# ClickBench faces and Darwin cliffs

Initial farm investigation is published: face hot times + average package watts on
**twilight** / **court** / **abbey** (`work_mem=16GB`), with **cb-h4** / **cb-h8**
hard-query platform scatters on
[ClickBench Leaders: Performance vs. Power]({{ '/leaderboards/clickbench-performance-power/' | relative_url }}).

## Done (initial pass)

- Three-server face board (Intel / Spark / M4 Max) with suite score vs avg watts
- **cb-h4** (Q19/33/34/35) then **cb-h8** adds (Q6/13/14/15) narrative + inverted-Y scatters
- Hot-by-query table as the closing appendix

## Next

- [x] **AMD face (siren)** — set **122** on the board (`R5 9600X`); local pin is **work_mem=1GB** + parallel=8/jit=off. Still want a matching **work_mem=16GB** rerun before calling the AMD cell final.
- [ ] **Q14 Darwin profile** — DTrace / Instruments on abbey for Q14 (worst Mac cliff; Darwin clears **10×+** the Linux hot time).

## Notes

- Regenerator: `reports/clickbench-leaderboard.py --from-db`
- Scripts: generate locally via `util/clickbench` (`tests/cb-*.sql` are gitignored)
- Power metric for this board: **average package watts**, not package energy
