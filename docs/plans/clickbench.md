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
- **cb-h4** (Q19/33/34/35) then **cb-h8** adds (Q6/13/14/15) — parallel/`work_mem` PG CPU mark *and* out-of-box Mac sort cliffs (platform validation) + inverted-Y scatters
- Hot-by-query table as the closing appendix

## Next

- [x] **AMD face (siren)** — set **122** on the board (`R5 9600X`); local pin is **work_mem=1GB** + parallel=8/jit=off. Still want a matching **work_mem=16GB** rerun before calling the AMD cell final.
- [x] **Q14 Darwin cliff = collation** — stock Q14-shaped
  `COUNT(DISTINCT searchphrase)` on abbey was ~**160s** hot; `COLLATE "C"` ~
  **10.6s** (~**15×**), in line with Linux. Whole-DB pin **builtin `C.UTF-8`**
  (via `util/clickbench` locale env) lands Q14 ~**13.6s** without a simplified
  substitute workload. Republish faces after set **33** (16GB + pin). Lightweight
  demo without `hits.tsv`: `util/collate-bench` + `tests/collate-distinct*.sql`.
  Recipe: [Database collation pins]({{ '/platform/collation/' | relative_url }}).

## Notes

- Regenerator: `reports/clickbench-leaderboard.py --from-db`
- Scripts: generate locally via `util/clickbench` (`tests/cb-*.sql` are gitignored)
- Board cells: `wl/clickbench-faces all` auto-`newset`s via `util/clickbench-set-info`
  (`ClickBench faces — all 43 hot, work_mem=…, parallel=…/jit=…, collation=…`).
  Reports match `info LIKE 'ClickBench faces — all 43 hot%'`. `SKIP_NEWSET=1` to append.
- **Stock vs pinned Mac:** keep libc/`en_US` faces tagged `(stock Darwin)` for
  platform validation (`reports/clickbench-faces-stock-darwin.sql`); CPU board
  ranking (`reports/clickbench_face_sets.sql`) prefers `collation=builtin` and
  skips stock cells. Abbey **33** = pinned CPU; Abbey **26** = stock cliffs.
- Power metric for this board: **average package watts**, not package energy
