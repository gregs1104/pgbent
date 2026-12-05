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
- [ ] **Q14 Darwin cliff = collation** — confirmed directionally: stock Q14-shaped
  `COUNT(DISTINCT searchphrase)` on abbey was ~**160s** hot; same plan with
  `searchphrase COLLATE "C"` runs in ~**10.6s** (~**15×**), in line with Linux
  (~14–16s). Not a power/I/O story — ICU/locale text sort/distinct cost. Next:
  confirm which queries in cb-h8 (Q6/13/14/15) are collation-bound, decide whether
  the published face stays default locale (honest Darwin) or documents a fast
  pin (prefer PG17+ builtin `C.UTF-8`), and only then spend DTrace/Instruments
  if something remains unexplained. Operator recipe:
  [Database collation pins]({{ '/platform/collation/' | relative_url }}).

## Notes

- Regenerator: `reports/clickbench-leaderboard.py --from-db`
- Scripts: generate locally via `util/clickbench` (`tests/cb-*.sql` are gitignored)
- Power metric for this board: **average package watts**, not package energy
