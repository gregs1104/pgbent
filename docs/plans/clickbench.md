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

- [ ] **AMD face** — run the same `work_mem=16GB` pin on the AMD server and fold it into the leaderboard / scatters (board is incomplete without it).
- [ ] **Q14 Darwin profile** — DTrace / Instruments on abbey for Q14 (worst Mac cliff; Darwin clears **10×+** the Linux hot time). That is the main follow-on after the AMD cell lands or in parallel if AMD is blocked.

## Notes

- Regenerator: `reports/clickbench-leaderboard.py --from-db`
- Scripts: generate locally via `util/clickbench` (`tests/cb-*.sql` are gitignored)
- Power metric for this board: **average package watts**, not package energy
