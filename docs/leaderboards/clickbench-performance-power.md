---
layout: home
title: "ClickBench Leaders: Performance vs. Power"
permalink: /leaderboards/clickbench-performance-power/
parent: Leaderboards
nav_order: 3
---

# ClickBench Leaders: Performance vs. Power

Per-query **hot** times (`min(try2, try3)`, seconds) across the farm faces. Published Intel/Spark/Mac pins use `work_mem=16GB`; siren’s first AMD cell is `work_mem=1GB` (parallel=8/jit=off). Full-suite **score** is `round(1000 / geomean(hot))` over all 43 queries. **cb-h4** / **cb-h8** sum hard-part hot seconds — **cb-h4** is Q19/Q33/Q34/Q35 (everywhere ≥~40s; same “add the hard phases” idea as OSM `score_kips`, inverted); **cb-h8** adds Q6/Q13/Q14/Q15. That octet is **doubly useful**: a **PG CPU mark** for queries that need **high parallel query and large `work_mem`** once locale is honest, and still the **out-of-box Mac cliffs** under stock Darwin `en_US.UTF-8` — if the platform sorts badly, these queries show it ([collation]({{ '/platform/collation/' | relative_url }})). Package power uses the same 1-second collectors as SELECT/OSM (`PkgWatt` / Darwin / Spark); **average watts** is the ranking power metric (not package energy). Methodology notes: [ClickBench README](https://github.com/ClickHouse/ClickBench/blob/main/README.md).

Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR="$PWD/.matplotlib-cache" .venv-graph/bin/python reports/clickbench-leaderboard.py --from-db` (faces hot + avg watts; cb-h8 platform scatters).

<!-- clickbench-leaderboard:begin -->

Face hot times on **twilight** / **siren** / **court** / **abbey** (**twilight** set 156 · **siren** set 122 · **court** set 35 · **abbey** set 33). **Hot** is `min(try2, try3)` seconds (lower better). **score** is `round(1000 / geomean(hot))` over all 43; **cb-h4** / **cb-h8** sum hard-part hot seconds (Q19/33/34/35; plus Q6/13/14/15 — parallel/`work_mem` CPU mark; stock Darwin cliffs stay in set tagged `(stock Darwin)`, not this board). **avg_pkg** / **max_pkg** are package watts from the owned 1-second collectors (average preferred over package energy for this board).

**Suite**

| server | cpu | set | hot_geomean | cb_h4 | cb_h8 | score | avg_pkg | max_pkg |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| twilight | i5-13600K | 156 | 7.1 | 286.7 | 349.0 | 142 | 91.4 | 147.8 |
| siren | R5 9600X | 122 | 6.0 | 271.7 | 326.1 | 168 | 79.1 | 88.2 |
| court | NVIDIA P4242 | 35 | 6.7 | 257.8 | 322.4 | 149 | 58 | 86.1 |
| abbey | M4 Max | 33 | 7.4 | 135.3 | 178.3 | 136 | 22 | 42.2 |

![ClickBench score vs average package power]({{ '/images/clickbench-leaderboard-watts.png' | relative_url }})

Speed vs average package power for the published face pins. **Score** is `1000 / geomean(hot)` over all 43; **average watts** is the mean of the owned 1-second package collectors across those faces (preferred over package energy for this board).

**R5 9600X** scores **168** at **79.1 W** avg; **M4 Max** scores **136** at **22 W** (**1.2×** score, **3.6×** average watts). Versus **NVIDIA P4242** the score ratio is **1.13×** (168 vs 149; **58 W** avg). **Average watts** is the mean of the owned 1-second package collectors across the 43 hot faces (prefer this over package energy for ranking).

<!-- clickbench-leaderboard:end -->



<!-- clickbench-leaderboard-h8-power:begin -->

---

## Hard-query platform scatters

Hot time vs average package watts on twilight / siren / court / abbey. Y is inverted so **faster is up**; left is cooler. **cb-h4** is Q19/33/34/35; **cb-h8** adds Q6/13/14/15 (parallel/`work_mem` CPU mark; Abbey here is the builtin `C.UTF-8` pin).

On the queries that take a while on every system (Q19/Q33/Q34/Q35), the M4 Max often leads at much lower package power.

![ClickBench Q19 hot time vs average package power]({{ '/images/clickbench-leaderboard-q19-scatter.png' | relative_url }})

![ClickBench Q33 hot time vs average package power]({{ '/images/clickbench-leaderboard-q33-scatter.png' | relative_url }})

![ClickBench Q34 hot time vs average package power]({{ '/images/clickbench-leaderboard-q34-scatter.png' | relative_url }})

![ClickBench Q35 hot time vs average package power]({{ '/images/clickbench-leaderboard-q35-scatter.png' | relative_url }})

With locale pinned, Q6/Q13/Q14/Q15 no longer show Darwin sort cliffs — architecture splits (Mac vs AMD vs Intel) show through at similar hot times and very different watts. Stock `en_US.UTF-8` Mac cliffs remain in the results DB tagged `(stock Darwin)` for platform validation ([collation]({{ '/platform/collation/' | relative_url }})).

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
| 1 | 2.2 | 1.6 | 1.9 | 10.8 |
| 2 | 2.8 | 2.1 | 2.6 | 10.4 |
| 3 | 2.8 | 2.3 | 2.7 | 10.0 |
| 4 | 2.6 | 1.8 | 2.5 | 9.2 |
| 5 | 8.0 | 7.1 | 9.1 | 14.4 |
| 6 | 19.8 | 17.4 | 23.5 | 15.4 |
| 7 | 2.5 | 1.8 | 2.4 | 8.0 |
| 8 | 2.7 | 2.2 | 2.6 | 7.8 |
| 9 | 13.3 | 13.3 | 13.9 | 16.4 |
| 10 | 15.1 | 15.1 | 15.6 | 17.6 |
| 11 | 3.6 | 3.0 | 3.4 | 7.8 |
| 12 | 4.0 | 3.2 | 3.6 | 7.8 |
| 13 | 13.0 | 11.2 | 12.7 | 9.0 |
| 14 | 15.9 | 14.1 | 15.4 | 9.7 |
| 15 | 13.5 | 11.7 | 13.0 | 9.0 |
| 16 | 7.2 | 6.4 | 7.1 | 9.5 |
| 17 | 28.9 | 27.4 | 28.8 | 24.7 |
| 18 | 5.6 | 4.9 | 5.1 | 4.6 |
| 19 | 49.6 | 48.3 | 49.6 | 42.3 |
| 20 | 2.5 | 1.8 | 2.4 | 2.0 |
| 21 | 3.2 | 2.9 | 3.1 | 2.8 |
| 22 | 3.7 | 3.3 | 3.4 | 3.2 |
| 23 | 4.1 | 3.3 | 3.4 | 3.2 |
| 24 | 3.2 | 2.9 | 3.2 | 2.9 |
| 25 | 2.8 | 2.4 | 2.7 | 2.5 |
| 26 | 2.9 | 2.4 | 2.6 | 2.5 |
| 27 | 2.9 | 2.4 | 2.7 | 2.5 |
| 28 | 4.1 | 4.4 | 4.1 | 5.6 |
| 29 | 43.0 | 39.5 | 35.9 | 33.4 |
| 30 | 9.6 | 10.5 | 8.1 | 6.4 |
| 31 | 18.6 | 15.2 | 19.7 | 17.4 |
| 32 | 21.6 | 5.9 | 22.8 | 19.7 |
| 33 | 88.3 | 106.0 | 97.2 | 62.9 |
| 34 | 72.2 | 58.9 | 55.3 | 14.9 |
| 35 | 76.6 | 58.4 | 55.7 | 15.1 |
| 36 | 7.0 | 6.4 | 6.6 | 6.2 |
| 37 | 4.1 | 3.6 | 3.8 | 3.0 |
| 38 | 3.2 | 2.9 | 3.1 | 2.9 |
| 39 | 3.0 | 2.6 | 2.8 | 2.6 |
| 40 | 4.2 | 3.3 | 3.8 | 2.4 |
| 41 | 3.7 | 3.5 | 3.5 | 4.1 |
| 42 | 3.6 | 3.3 | 3.4 | 3.9 |
| 43 | 3.0 | 2.6 | 2.9 | 2.7 |

<!-- clickbench-leaderboard-detail:end -->




