---
layout: home
title: "ClickBench Leaders: Performance vs. Power"
permalink: /leaderboards/clickbench-performance-power/
parent: Leaderboards
nav_order: 3
---

# ClickBench Leaders: Performance vs. Power

Per-query **hot** times (`min(try2, try3)`, seconds) across the farm faces with `work_mem=16GB`. Full-suite **score** is `round(1000 / geomean(hot))` over all 43 queries. **cb-h4** / **cb-h8** sum hard-part hot seconds — **cb-h4** is Q19/Q33/Q34/Q35 (everywhere ≥~40s; PG CPU comparison pin, same “add the hard phases” idea as OSM `score_kips`, inverted); **cb-h8** adds Q6/Q13/Q14/Q15 (Mac-only 100s+ cliffs). Methodology notes: [ClickBench README](https://github.com/ClickHouse/ClickBench/blob/main/README.md).

Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR="$PWD/.matplotlib-cache" .venv-graph/bin/python reports/clickbench-leaderboard.py --from-db` (runs `reports/clickbench-faces-hot.sql`).

<!-- clickbench-leaderboard:begin -->

Face hot times on **court** / **twilight** / **abbey** (`work_mem=16GB`, **court** set 35 · **twilight** set 156 · **abbey** set 26). **Hot** is `min(try2, try3)` seconds (lower better). **score** is `round(1000 / geomean(hot))` over all 43; **cb-h4** / **cb-h8** sum hard-part hot seconds (Q19/33/34/35 everywhere ≥~40s; plus Q6/13/14/15 for Mac-only 100s+ cliffs).

**Suite**

| server | set | hot_geomean | cb_h4 | cb_h8 | score |
| --- | --- | --- | --- | --- | --- |
| court | 35 | 6.716 | 257.8 | 322.4 | 149 |
| twilight | 156 | 7.063 | 286.7 | 349.0 | 142 |
| abbey | 26 | 8.219 | 371.8 | 957.6 | 122 |

**Hot by query** (seconds)

| q | court | twilight | abbey |
| --- | --- | --- | --- |
| 1 | 1.893 | 2.175 | 1.702 |
| 2 | 2.596 | 2.823 | 2.338 |
| 3 | 2.684 | 2.8 | 2.372 |
| 4 | 2.488 | 2.613 | 1.97 |
| 5 | 9.13 | 8.043 | 7.701 |
| 6 | 23.539 | 19.849 | 177.0 |
| 7 | 2.427 | 2.549 | 2.007 |
| 8 | 2.604 | 2.736 | 2.288 |
| 9 | 13.873 | 13.299 | 11.171 |
| 10 | 15.631 | 15.058 | 12.928 |
| 11 | 3.38 | 3.596 | 3.155 |
| 12 | 3.562 | 3.972 | 3.396 |
| 13 | 12.686 | 13.023 | 123.9 |
| 14 | 15.399 | 15.95 | 160.2 |
| 15 | 13.036 | 13.5 | 124.7 |
| 16 | 7.079 | 7.232 | 6.137 |
| 17 | 28.8 | 28.863 | 23.533 |
| 18 | 5.064 | 5.649 | 4.972 |
| 19 | 49.584 | 49.606 | 39.687 |
| 20 | 2.389 | 2.48 | 2.009 |
| 21 | 3.105 | 3.206 | 2.779 |
| 22 | 3.448 | 3.687 | 3.113 |
| 23 | 3.398 | 4.061 | 3.266 |
| 24 | 3.153 | 3.207 | 2.775 |
| 25 | 2.696 | 2.811 | 2.463 |
| 26 | 2.627 | 2.855 | 3.318 |
| 27 | 2.735 | 2.853 | 2.432 |
| 28 | 4.13 | 4.12 | 5.703 |
| 29 | 35.912 | 42.992 | 55.802 |
| 30 | 8.064 | 9.617 | 6.234 |
| 31 | 19.701 | 18.65 | 17.323 |
| 32 | 22.77 | 21.566 | 18.997 |
| 33 | 97.222 | 88.331 | 61.652 |
| 34 | 55.252 | 72.154 | 135.8 |
| 35 | 55.724 | 76.576 | 134.6 |
| 36 | 6.62 | 6.962 | 6.217 |
| 37 | 3.756 | 4.072 | 4.837 |
| 38 | 3.119 | 3.243 | 4.141 |
| 39 | 2.811 | 3.006 | 2.673 |
| 40 | 3.764 | 4.205 | 4.993 |
| 41 | 3.545 | 3.698 | 4.079 |
| 42 | 3.419 | 3.61 | 3.997 |
| 43 | 2.857 | 3.009 | 2.742 |

<!-- clickbench-leaderboard:end -->
