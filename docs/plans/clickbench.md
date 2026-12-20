---
layout: home
title: ClickBench faces and Darwin cliffs
permalink: /plans/clickbench/
parent: Development plans
nav_order: 7
---

# ClickBench faces and Darwin cliffs

Initial farm investigation is published: face hot times + average package watts on
**twilight** / **court** / **abbey** (`work_mem=16GB`), with **Hot 4** / **Hot 8**
platform scatters on
[ClickBench Leaders: Performance vs. Power]({{ '/leaderboards/clickbench-performance-power/' | relative_url }}).

## Done (initial pass)

- Three-server face board (Intel / Spark / M4 Max) with suite score vs avg watts
- **Hot 4** (Q19/33/34/35) then **Hot 8** adds (Q6/13/14/15) — warm Memory mark
  (parallel / large `work_mem`) *and* out-of-box Mac sort cliffs (platform validation) +
  inverted-Y scatters. Same query IDs as farm `cb_h4` / `cb_h8` (Hot, not Hard).
- **CPU 8** (Q1/2/3/4/7/8/20/25) warm fast-band latency mark + **CB16**
  (`1000/geomean` over C8∪H8)
- Hot-by-query table as the closing appendix

## Next

- [x] **AMD face (siren)** — set **122** on the board (`R5 9600X`); local pin is **work_mem=1GB** + parallel=8/jit=off. Still want a matching **work_mem=16GB** rerun before calling the AMD cell final.
- [x] **Temp spill vs `work_mem` (2026-12-20)** — `write_internals.temp_mbps` (from `pg_stat_database.temp_bytes`, whole-run average) now flows into `submission`. Every 16GB face set spills **0 bytes**; the 1GB sets spill on Linux in exactly three queries: **Q17** (~1.1 GB, ~7–10% slower), **Q19** (~9.5 GB, ~10–13%), **Q33** (~17 GB, **25–33%** slower — the only spill that really costs). Abbey 1GB (set **23**) also spills on Q5/6/9/10/18/32/34/35 (~0.2–15 GB) with almost no runtime cost — Darwin plans spill where Linux does not. Abbey set **31** (256MB) spilled 163 GB on the load test.
- [x] **Q14 Darwin cliff = collation** — stock Q14-shaped
  `COUNT(DISTINCT searchphrase)` on abbey was ~**160s** hot; `COLLATE "C"` ~
  **10.6s** (~**15×**), in line with Linux. Whole-DB pin **builtin `C.UTF-8`**
  (via `util/clickbench` locale env) lands Q14 ~**13.6s** without a simplified
  substitute workload. Republish faces after set **33** (16GB + pin). Lightweight
  demo without `hits.tsv`: `util/collate-bench` + `tests/collate-distinct*.sql`.
  Recipe: [Database collation pins]({{ '/platform/collation/' | relative_url }}).
- [x] **2S EPYC face (`super`) — done (2026-12-13)** — prior-gen **cores/watts** reference for the power story (not a Gen5 GB/s chase). PG17 set **3**,
  `osm-mem-512` + `work_mem-16` + builtin `C.UTF-8`, gather 8 / jit off.
  Board-style vs published pins (lower sum / higher score better):
  **c8 37.0** · **h4 385.1** · **h8 447.6** · **cb16 81** · **score 84** ·
  avg_pkg **157** W (siren 15.9/326/131/168 @79 W; abbey 17.3/161/190/189
  @27 W; twilight 21/349/108/142 @91 W). Hits **67 GB** in **192 GB**
  `shared_buffers` — fully memory-resident — yet slower than the desktops on
  both CPU and Hot marks. Hypothesis “Hot 8 between siren and abbey” **missed**:
  2S/DDR4-2667 trails both. Log `logs/super-clickbench-20261213-1716.log`.
- [ ] **Cold 6 NVMe study** — `wl/clickbench-cold6` (per-query `pgbent_drop_caches`
  + `CLICKBENCH_WARMUPS=0` on Q1/2/3/4/7/8). First cell on twilight; then sweep
  parallel workers (8→16→32) while watching owned disk MB/s to grade which faces
  best track sequential NVMe read speed.

## Face subsets

Cherry-picked faces for marks that separate cleanly on the farm. **CB16** is
`1000 / geomean(hot)` over C8∪H8; full-suite **score** still uses all 43.

### CPU 8 (warm)

| q | Shape | Why it’s in |
| --- | --- | --- |
| 1 | `COUNT(*)` full scan | baseline executor throughput |
| 2 | `COUNT` + filter | predicate + scan |
| 3 | `SUM` / `COUNT` / `AVG` | multi-agg arithmetic |
| 4 | `AVG(UserID)` | tightest fast-band spread among AMD-led faces |
| 7 | `MIN` / `MAX(EventDate)` | aggregate extrema |
| 8 | small `GROUP BY` | hashagg that still fits in cache |
| 20 | `UserID = const` | point-lookup / filter quality |
| 25 | `ORDER BY … LIMIT 10` | top-N without the mem-shaped `GROUP BY URL` path |

Zero overlap with Hot 8. Left out Mac-leaning Q40/Q22, distinct-heavy
Q11/Q12 (edge mid-band), and near-duplicate top-N faces Q26/Q27.

### Hot 4 / Hot 8 (warm)

| subset | Queries | Role |
| --- | --- | --- |
| Hot 4 | 19, 33, 34, 35 | long phases everywhere (≥~40s); farm `cb_h4` |
| Hot 8 | + 6, 13, 14, 15 | Memory mark (parallel / large `work_mem`); farm `cb_h8` |

Warm-cache numbers (today’s board). Not “Hard” — H means Hot.

### Cold 6 (drop-cache NVMe study)

| q | Shape | Why it’s in |
| --- | --- | --- |
| 1–4, 7, 8 | full / near-full scans | cheap agg once rows are in RAM; cold start unleashes parallel sequential reads |

Subset of CPU 8 **without** Q20 (point lookup) or Q25 (top-N). Protocol:
cache drop + `CLICKBENCH_WARMUPS=0`; try1 (or dedicated cold metric) is the
score. Sweep `max_parallel_workers_per_gather` (and related caps) through
8 → 16 → 32 while watching owned disk collectors — grade which of the six
best track NVMe sequential read speed.

## Notes

- Regenerator: `reports/clickbench-leaderboard.py --from-db`
- Scripts: generate locally via `util/clickbench` (`tests/cb-*.sql` are gitignored)
- Board cells: `wl/clickbench-faces all` auto-`newset`s via `util/clickbench-set-info`
  (`ClickBench faces — all 43 hot, work_mem=…, parallel=…/jit=…, collation=…`).
  Reports match `info LIKE 'ClickBench faces — all 43 hot%'`. `SKIP_NEWSET=1` to append.
- Subset scopes: `util/clickbench-set-info {all\|h4\|h8\|c8\|c6\|cb16}`
- **Stock vs pinned Mac:** keep libc/`en_US` faces tagged `(stock Darwin)` for
  platform validation (`reports/clickbench-faces-stock-darwin.sql`); CPU board
  ranking (`reports/clickbench_face_sets.sql`) prefers `collation=builtin` and
  skips stock cells. Abbey **33** = pinned CPU; Abbey **26** = stock cliffs.
- Power metric for this board: **average package watts**, not package energy
