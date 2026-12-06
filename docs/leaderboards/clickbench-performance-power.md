---
layout: home
title: "ClickBench Leaders: Performance vs. Power"
permalink: /leaderboards/clickbench-performance-power/
parent: Leaderboards
nav_order: 3
---

# ClickBench Leaders: Performance vs. Power

Per-query **hot** times (`min(try2, try3)`, seconds) across the farm faces. Published Intel/Spark/Mac pins use `work_mem=16GB`; siren’s first AMD cell is `work_mem=1GB` (parallel=8/jit=off). **CPU 8** (c8: Q1/2/3/4/7/8/20/25) is the warm fast-band latency / executor mark; **Hot 4** / **Hot 8** (h4: Q19/33/34/35; h8 adds Q6/13/14/15) are the warm Memory-mark numbers (parallel / large-`work_mem`; same query IDs as farm `cb_h4`/`cb_h8`; also the out-of-box Mac collation cliffs under stock Darwin — [collation]({{ '/platform/collation/' | relative_url }})). **Cold 6** (c6: Q1/2/3/4/7/8) is the drop-cache NVMe sequential-read study set. **CB16** is `1000 / geomean(hot)` over C8∪H8 (16 of 43); full-suite **score** uses all 43. Package power uses the same 1-second collectors as SELECT/OSM (`PkgWatt` / Darwin / Spark); **average watts** is the ranking power metric. Methodology notes: [ClickBench README](https://github.com/ClickHouse/ClickBench/blob/main/README.md).

Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR="$PWD/.matplotlib-cache" .venv-graph/bin/python reports/clickbench-leaderboard.py --from-db` (faces hot + avg watts; Hot-8 platform scatters; C8/H8/CB16 suite; Abbey collation before/after).

<!-- clickbench-leaderboard:begin -->

Face hot times on **twilight** / **siren** / **court** / **abbey** (**twilight** set 156 · **siren** set 122 · **court** set 35 · **abbey** set 35). **Hot** is `min(try2, try3)` seconds (lower better). **c8** / **h4** / **h8** sum subset hot seconds (CPU 8 = Q1/2/3/4/7/8/20/25; Hot 4 = Q19/33/34/35; Hot 8 adds Q6/13/14/15 — Memory mark, parallel / large `work_mem`). **cb16** is `round(1000 / geomean(hot))` over C8∪H8 (16 of 43); **score** is the same over all 43. Stock Darwin cliffs stay in sets tagged `(stock Darwin)`, not this board. **avg_pkg** / **max_pkg** are package watts from the owned 1-second collectors (average preferred over package energy for this board).

**Suite**

| server | cpu | set | c8 | h4 | h8 | cb16 | score | avg_pkg | max_pkg |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| twilight | i5-13600K | 156 | 21.0 | 286.7 | 349.0 | 108 | 142 | 91.4 | 147.8 |
| siren | R5 9600X | 122 | 15.9 | 271.7 | 326.1 | 131 | 168 | 79.1 | 88.2 |
| court | NVIDIA P4242 | 35 | 19.8 | 257.8 | 322.4 | 114 | 149 | 58 | 86.1 |
| abbey | M4 Max | 35 | 17.3 | 136.7 | 161.2 | 190 | 189 | 27.1 | 42.4 |

![ClickBench score vs average package power]({{ '/images/clickbench-leaderboard-watts.png' | relative_url }})

Speed vs average package power for the published face pins. **Score** is `1000 / geomean(hot)` over all 43; **average watts** is the mean of the owned 1-second package collectors across those faces (preferred over package energy for this board).

**R5 9600X** scores **168** at **79.1 W** avg; **M4 Max** scores **189** at **27.1 W** (**0.9×** score, **2.9×** average watts). Versus **NVIDIA P4242** the score ratio is **1.13×** (168 vs 149; **58 W** avg). **Average watts** is the mean of the owned 1-second package collectors across the 43 hot faces (prefer this over package energy for ranking).

<!-- clickbench-leaderboard:end -->



<!-- clickbench-leaderboard-h8-power:begin -->

---

## Hot-query platform scatters

Hot time vs average package watts on twilight / siren / court / abbey. Y is inverted so **faster is up**; left is cooler. **Hot 4** (cb-h4) is Q19/33/34/35; **Hot 8** (cb-h8) adds Q6/13/14/15 — Memory mark (parallel / large-`work_mem`); Abbey here is the builtin `C.UTF-8` pin.

On the queries that take a while on every system (Q19/Q33/Q34/Q35), the M4 Max often leads at much lower package power.

![ClickBench Q19 hot time vs average package power]({{ '/images/clickbench-leaderboard-q19-scatter.png' | relative_url }})

![ClickBench Q33 hot time vs average package power]({{ '/images/clickbench-leaderboard-q33-scatter.png' | relative_url }})

![ClickBench Q34 hot time vs average package power]({{ '/images/clickbench-leaderboard-q34-scatter.png' | relative_url }})

![ClickBench Q35 hot time vs average package power]({{ '/images/clickbench-leaderboard-q35-scatter.png' | relative_url }})

With locale pinned, Q6/Q13/Q14/Q15 no longer show Darwin sort cliffs — architecture splits (Mac vs AMD vs Intel) show through at similar hot times and very different watts. Stock vs pin before/after on Abbey: [How bad was stock Darwin?]({{ '/platform/collation/#how-bad-was-stock-darwin' | relative_url }}) (sets tagged `(stock Darwin)` stay out of this CPU board).

![ClickBench Q6 hot time vs average package power]({{ '/images/clickbench-leaderboard-q6-scatter.png' | relative_url }})

![ClickBench Q13 hot time vs average package power]({{ '/images/clickbench-leaderboard-q13-scatter.png' | relative_url }})

![ClickBench Q14 hot time vs average package power]({{ '/images/clickbench-leaderboard-q14-scatter.png' | relative_url }})

![ClickBench Q15 hot time vs average package power]({{ '/images/clickbench-leaderboard-q15-scatter.png' | relative_url }})


<!-- clickbench-leaderboard-h8-power:end -->

<!-- clickbench-leaderboard-detail:begin -->

## Hot by query

Per-query hot times in seconds (`min(try2, try3)`, lower better).

| q | i5-13600K | R5 9600X | NVIDIA P4242 | M4 Max |
| --- | --- | --- | --- | --- |
| 1 | 2.2 | 1.6 | 1.9 | 1.7 |
| 2 | 2.8 | 2.1 | 2.6 | 2.3 |
| 3 | 2.8 | 2.3 | 2.7 | 2.4 |
| 4 | 2.6 | 1.8 | 2.5 | 2.0 |
| 5 | 8.0 | 7.1 | 9.1 | 7.8 |
| 6 | 19.8 | 17.4 | 23.5 | 8.9 |
| 7 | 2.5 | 1.8 | 2.4 | 2.1 |
| 8 | 2.7 | 2.2 | 2.6 | 2.3 |
| 9 | 13.3 | 13.3 | 13.9 | 11.2 |
| 10 | 15.1 | 15.1 | 15.6 | 12.6 |
| 11 | 3.6 | 3.0 | 3.4 | 3.2 |
| 12 | 4.0 | 3.2 | 3.6 | 3.4 |
| 13 | 13.0 | 11.2 | 12.7 | 4.7 |
| 14 | 15.9 | 14.1 | 15.4 | 5.6 |
| 15 | 13.5 | 11.7 | 13.0 | 5.4 |
| 16 | 7.2 | 6.4 | 7.1 | 6.3 |
| 17 | 28.9 | 27.4 | 28.8 | 24.8 |
| 18 | 5.6 | 4.9 | 5.1 | 4.4 |
| 19 | 49.6 | 48.3 | 49.6 | 42.8 |
| 20 | 2.5 | 1.8 | 2.4 | 2.0 |
| 21 | 3.2 | 2.9 | 3.1 | 2.9 |
| 22 | 3.7 | 3.3 | 3.4 | 3.1 |
| 23 | 4.1 | 3.3 | 3.4 | 3.3 |
| 24 | 3.2 | 2.9 | 3.2 | 2.9 |
| 25 | 2.8 | 2.4 | 2.7 | 2.5 |
| 26 | 2.9 | 2.4 | 2.6 | 2.5 |
| 27 | 2.9 | 2.4 | 2.7 | 2.5 |
| 28 | 4.1 | 4.4 | 4.1 | 5.3 |
| 29 | 43.0 | 39.5 | 35.9 | 35.1 |
| 30 | 9.6 | 10.5 | 8.1 | 6.4 |
| 31 | 18.6 | 15.2 | 19.7 | 18.0 |
| 32 | 21.6 | 5.9 | 22.8 | 20.4 |
| 33 | 88.3 | 106.0 | 97.2 | 64.1 |
| 34 | 72.2 | 58.9 | 55.3 | 15.0 |
| 35 | 76.6 | 58.4 | 55.7 | 14.8 |
| 36 | 7.0 | 6.4 | 6.6 | 6.4 |
| 37 | 4.1 | 3.6 | 3.8 | 3.1 |
| 38 | 3.2 | 2.9 | 3.1 | 3.0 |
| 39 | 3.0 | 2.6 | 2.8 | 2.6 |
| 40 | 4.2 | 3.3 | 3.8 | 2.6 |
| 41 | 3.7 | 3.5 | 3.5 | 4.2 |
| 42 | 3.6 | 3.3 | 3.4 | 4.2 |
| 43 | 3.0 | 2.6 | 2.9 | 2.9 |

<!-- clickbench-leaderboard-detail:end -->

## Face subsets

Cherry-picked faces: **CPU 8** (warm fast-band), **Hot 4** / **Hot 8** (warm
Memory mark; farm `cb_h4`/`cb_h8`), and **Cold 6** (drop-cache NVMe study).
**CB16** is `1000 / geomean(hot)` over C8∪H8. Methodology notes:
[ClickBench faces plan]({{ '/plans/clickbench/' | relative_url }}).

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

### Hot 4 / Hot 8 (warm)

| subset | Queries | Role |
| --- | --- | --- |
| Hot 4 | 19, 33, 34, 35 | long phases everywhere (≥~40s); farm `cb_h4` |
| Hot 8 | + 6, 13, 14, 15 | Memory mark (parallel / large `work_mem`); farm `cb_h8` |

### Cold 6 (drop-cache NVMe study)

| q | Shape | Why it’s in |
| --- | --- | --- |
| 1–4, 7, 8 | full / near-full scans | cheap agg in RAM; cold start drives parallel sequential reads |

Subset of CPU 8 without Q20/Q25. Protocol: cache drop + `CLICKBENCH_WARMUPS=0`;
sweep parallel workers while watching owned disk MB/s.


