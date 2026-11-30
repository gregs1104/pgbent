---
layout: home
title: "ClickBench Leaders: Performance vs. Power"
permalink: /leaderboards/clickbench-performance-power/
parent: Leaderboards
nav_order: 3
---

# ClickBench Leaders: Performance vs. Power

Per-query **hot** times (`min(try2, try3)`, seconds) across the farm faces with `work_mem=16GB`. Full-suite **score** is `round(1000 / geomean(hot))` over all 43 queries. **cb-h4** / **cb-h8** sum hard-part hot seconds — **cb-h4** is Q19/Q33/Q34/Q35 (everywhere ≥~40s; PG CPU comparison pin, same “add the hard phases” idea as OSM `score_kips`, inverted); **cb-h8** adds Q6/Q13/Q14/Q15 (Mac-only 100s+ cliffs). Package energy uses the same 1-second collectors as SELECT/OSM (`PkgWatt` / Darwin / Spark). Methodology notes: [ClickBench README](https://github.com/ClickHouse/ClickBench/blob/main/README.md).

Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR=\"$PWD/.matplotlib-cache\" .venv-graph/bin/python reports/clickbench-leaderboard.py --from-db (faces hot + package energy; load disk / query power / runnable traces)` (faces hot + package energy; load disk / query power / runnable traces).

<!-- clickbench-leaderboard:begin -->

Face hot times on **twilight** / **court** / **abbey** (`work_mem=16GB`, **twilight** set 156 · **court** set 35 · **abbey** set 26). **Hot** is `min(try2, try3)` seconds (lower better). **score** is `round(1000 / geomean(hot))` over all 43; **cb-h4** / **cb-h8** sum hard-part hot seconds (Q19/33/34/35 everywhere ≥~40s; plus Q6/13/14/15 for Mac-only 100s+ cliffs). **suite_kj** / **h4_kj** are package energy (kilojoules) from the 1-second power integral over those faces; **avg_pkg** / **max_pkg** are watts.

**Suite**

| server | cpu | set | hot_geomean | cb_h4 | cb_h8 | score | suite_kj | h4_kj | avg_pkg | max_pkg |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| twilight | i5-13600K | 156 | 7.1 | 286.7 | 349.0 | 142 | 158.8 | 57.6 | 91.4 | 147.8 |
| court | NVIDIA P4242 | 35 | 6.7 | 257.8 | 322.4 | 149 | 97.1 | 33.9 | 58 | 86.1 |
| abbey | M4 Max | 26 | 8.2 | 371.8 | 957.6 | 122 | 90.6 | 25.8 | 26.4 | 42.6 |

**Hot by query** (seconds)

| q | i5-13600K | NVIDIA P4242 | M4 Max |
| --- | --- | --- | --- |
| 1 | 2.2 | 1.9 | 1.7 |
| 2 | 2.8 | 2.6 | 2.3 |
| 3 | 2.8 | 2.7 | 2.4 |
| 4 | 2.6 | 2.5 | 2.0 |
| 5 | 8.0 | 9.1 | 7.7 |
| 6 | 19.8 | 23.5 | 177.0 |
| 7 | 2.5 | 2.4 | 2.0 |
| 8 | 2.7 | 2.6 | 2.3 |
| 9 | 13.3 | 13.9 | 11.2 |
| 10 | 15.1 | 15.6 | 12.9 |
| 11 | 3.6 | 3.4 | 3.2 |
| 12 | 4.0 | 3.6 | 3.4 |
| 13 | 13.0 | 12.7 | 123.9 |
| 14 | 15.9 | 15.4 | 160.2 |
| 15 | 13.5 | 13.0 | 124.7 |
| 16 | 7.2 | 7.1 | 6.1 |
| 17 | 28.9 | 28.8 | 23.5 |
| 18 | 5.6 | 5.1 | 5.0 |
| 19 | 49.6 | 49.6 | 39.7 |
| 20 | 2.5 | 2.4 | 2.0 |
| 21 | 3.2 | 3.1 | 2.8 |
| 22 | 3.7 | 3.4 | 3.1 |
| 23 | 4.1 | 3.4 | 3.3 |
| 24 | 3.2 | 3.2 | 2.8 |
| 25 | 2.8 | 2.7 | 2.5 |
| 26 | 2.9 | 2.6 | 3.3 |
| 27 | 2.9 | 2.7 | 2.4 |
| 28 | 4.1 | 4.1 | 5.7 |
| 29 | 43.0 | 35.9 | 55.8 |
| 30 | 9.6 | 8.1 | 6.2 |
| 31 | 18.6 | 19.7 | 17.3 |
| 32 | 21.6 | 22.8 | 19.0 |
| 33 | 88.3 | 97.2 | 61.7 |
| 34 | 72.2 | 55.3 | 135.8 |
| 35 | 76.6 | 55.7 | 134.6 |
| 36 | 7.0 | 6.6 | 6.2 |
| 37 | 4.1 | 3.8 | 4.8 |
| 38 | 3.2 | 3.1 | 4.1 |
| 39 | 3.0 | 2.8 | 2.7 |
| 40 | 4.2 | 3.8 | 5.0 |
| 41 | 3.7 | 3.5 | 4.1 |
| 42 | 3.6 | 3.4 | 4.0 |
| 43 | 3.0 | 2.9 | 2.7 |

<!-- clickbench-leaderboard:end -->

<!-- clickbench-leaderboard-joules:begin -->

![ClickBench score vs package energy]({{ '/images/clickbench-leaderboard-joules.png' | relative_url }})

Speed vs energy for the published face pins (`work_mem=16GB`). **Score** is `1000 / geomean(hot)` over all 43; **kJ** is total package energy from the 1-second power integral summed across those face tests.

**NVIDIA P4242** scores **149** at **97.1 kJ**; **Apple M4 Max Studio** scores **122** at **90.6 kJ** (**1.2×** score, **1.1×** joules). Versus **i5-13600K** the score ratio is **1.05×** (149 vs 142). **kJ** is the sum of 1-second package integrals over the 43 hot faces (same collectors as SELECT/OSM).

<!-- clickbench-leaderboard-joules:end -->

<!-- clickbench-leaderboard-traces:begin -->

Methodology traces from **court** (NVIDIA P4242), set **33** — best finished full-suite **query** cell (score **149**, avg **41.4 W** / peak **86 W** / **74.9 kJ**).
 Face **suite_kj** above is the sum over the 43 hot faces; these charts are the continuous load + 43-query cells that share the same collectors.

**Load disk** — minute buckets of the owned 1-second iostat collectors on the COPY/`VACUUM` cell. Average is what a minute-grained sample would report; Maximum is the peak 1-second reading in that minute. Disk is combined read+write on data volume `nvme0n1`.

![ClickBench load disk average vs 1-second maximum]({{ '/images/clickbench-leaderboard-load-disk.png' | relative_url }})

**Query package power** — minute buckets of the owned 1-second package collectors (`PkgWatt` / Darwin `Combined_Power_mW` / Spark `soc_pkg_power2_input`) on the 43-query cell.

![ClickBench query package power average vs 1-second maximum]({{ '/images/clickbench-leaderboard-query-power.png' | relative_url }})

**Query parallelism** — minute buckets of vmstat **`r`** (runnable processes) on the same query cell. Owned second-grain stand-in for system load average on this farm (we do not yet store `/proc/loadavg`).

![ClickBench query runnable average vs 1-second maximum]({{ '/images/clickbench-leaderboard-query-runnable.png' | relative_url }})


<!-- clickbench-leaderboard-traces:end -->
