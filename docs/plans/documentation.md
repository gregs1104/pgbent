---
layout: home
title: Documentation backlog
permalink: /plans/documentation/
parent: Development plans
nav_order: 1
---

# Documentation backlog

Topics worth writing for [getbent.io](https://getbent.io) when there is time and focus. These are **documentation plans**, not code tasks—unlike [plotting.md](plotting.md) and [metview.md](metview.md).

## How to use this file

- Check off `- [ ]` → `- [x]` when a page or substantial section ships on the docs site.
- **Existing** links point at partial coverage in repo or docs today.
- Nested bullets mirror the original outline; sub-items can ship independently.

## Already documented (reference)

| Area | Location |
|------|----------|
| Overview, workloads, getting started | `docs/index.md`, `docs/intro.md` |
| Public OSM / pgbench SELECT rankings | `docs/leaderboards.md` (`/leaderboards/`); OSM disk and power on `/leaderboards/osm-performance-power/` |
| Setup, running, results, reports | `docs/setup.md`, `docs/running.md`, `docs/results.md`, `docs/reports.md` |
| Workloads (pgbench, OSM, CBC) | `docs/workloads/` |
| Comparing versions / conn_method | `docs/workloads/select.md` § Comparing versions |
| Tuning studies | `docs/model/` |
| Platform guides (Linux RA / dirty / pdflush / coalescing, Darwin LaunchAgent) | `docs/platform/` |
| Troubleshooting, versions | `docs/troubleshooting.md`, `docs/versions.md` |

---

## Backlog

### Database-first design

Explain how pgbent's feature set and implementation reflect a **database-first** application style: the results DB as the system of record, shell scripts as thin orchestration, SQL views and reports as the primary analysis interface, and graphing/streamlit as consumers—not separate silos of state.

- [ ] **Design essay** — why separate test vs results databases; `$RESULTPSQL`; views over raw tables; auditable workloads vs opaque pipelines
  - Existing: `docs/index.md` § Design philosophy (brief); `docs/intro.md` § Metrics; [AGENTS.md](../../AGENTS.md) § Architecture
  - Tie to: schema hierarchy, query cookbook, set comparisons; long-term
    archive → DB-only graphs → logical replication in [goals.md](goals.md)
    § Results distribution

### Sample schema

Document the results-database hierarchy: how **server → test set → script → scale → clients → test run** fit together, and what each table holds.

- [ ] **Server / set / script / scale / clients hierarchy**
  - Existing: `init/resultdb.sql` (`server`, `testset`, `tests`); `docs/intro.md` § Test sets; `docs/results.md` § Test sets comparison
  - Include: serial numbers, `testset.info`, multi-server `server` column, relationship to `test_wrap` / summary views

### Benchmark parameter space

Document how pgbent thinks about tests as a **5D OLTP storage space**, with **test set** holding configuration constant while one **face** is explored. Defer a standalone docs page until there is UI to demonstrate; capture the model here for now. Feature direction: [goals.md](goals.md) § OLTP storage-space face browser.

**Why five axes — size + ACID.** The dominant faces are **scale / batch / concurrency / parallelism / durability**. That is **size** plus the ACID ranges spoken as workload behavior: Atomicity → **batch** (how much settles together); Isolation → **concurrency** (clients / queue depth); Durability → **dur** (sync/WAL); Consistency’s practical farm face shows up as **parallelism** (how parallel work and resources are allocated — workers, gather, I/O tier, node cache, ClickBench parallel depth). Analytics sit in other spaces; do not force them into this one.

**Founding idea (8.2 vs 8.3).** Map a workload grid, run each cell **3–5 times**, and graph means with **error bars**. The original axes were **scale × clients** (size × concurrency). Anything you can capture to a text file and import can become an axis or a plotted metric later — power sampling normalized across hardware is the modern example (`pgbent_powermon` → `test_metrics_data`). GUCs and durability knobs are the same idea: discrete points on a face of the space, told apart in SQL (`test_settings`), not by inventing a new product.

**Five dominant faces** (spoken form; schema hints in parentheses):

1. **Scale** (size) — working-set / memory pressure (`tests.scale`, `dbsize`). Not raw GB alone: ClickBench is low scale because it fits in RAM.
2. **Batch** (Atomicity) — how much work is issued before the system must settle: txn/scatter batch, `work_mem`, checkpoint spread (`checkpoint_timeout`, `max_wal_size`, completion target), MULTI / combine / read-ahead.
3. **Concurrency** (Isolation) — `tests.clients`, queue depth, how many independent actors hit the system.
4. **Parallelism** — allocation of parallel activity inside a run: CBC Ver/W/G (detail under `par` on the board), OSM I/O tier + `OSMNODECACHE`, ClickBench parallel depth. Board cell label is **par**.
5. **Durability** — `wal_level`, `fsync`, `synchronous_commit`, … in `test_settings` (OSM’s four faces; ClickBench create/load time; often pinned in the test set when not the free face).

**Protocol-local / secondary** (not a sixth dominant face): **read/write mix** (CBC stages sample it; OSM’s write% is fixed), **latency** / connection path, **cache** / locality, platform quirks (ClickBench collation). These appear on a protocol’s iso cube when they matter for that corner.

A **test set** holds configuration constant while one face of the space is explored. Every study maps only a chunk of the full space for the storage under test; the whole space is never exhaustively searched. What people call “parameter tuning” is cutting these faces and looking for edges.

**Exploration process (how grids are cut).** Slice a **2D face at medium spacing** (and often vary a third parameter slowly across faces). Review the grid for **hotspots**, then turn up detail only there. When the interesting cells sit on the **edge of the grid**, expand that edge in the review phase rather than densifying the whole face. That is the process that found the NVIDIA CPU peak and the select-pages / select-range peak; Court's select-range MULTI edge is the same feedback pattern. OS / GUC knobs that are swept rarely (governor, read-ahead, trim, coalescing) stay in the set name or in `tests.multi` when the value is a multiplier; they are not worth full database wiring. Presentation today: `\crosstabview` / gnuplot crosstabs (heat maps optional — color for readers who do not light up peaks on a number grid).

**UI sketch (5D without rotating a hypercube).** Compose **2 + 3**:
- **Outer display** — a **2D grid** of two free parameters (the face being cut; same job as today’s crosstab).
- **Each grid cell** — an **isometric projection of a cube with a hex silhouette**: one corner centered in the cell, three faces in a **120°** spread for the other three axes.

That nests the remaining three dimensions inside each cell instead of flipping to another crosstab or trying to spin a 5D object. Feature home: [goals.md](goals.md) § OLTP storage-space face browser. Crosstabs remain the working artifact until a board exists.

**Prototype board (enough data to build).** Fixed outer **3×3** grid: axes **scale** × **concurrency/clients** (low / medium / high on each). **Five named protocols** already occupy distinct spots; each brings its **own isometric parameter triple**. Remaining cells stay empty until something else lands there. **Scale here is working-set / memory pressure**, not raw GB alone — **ClickBench** is **low scale** because the dataset **fits 100% in memory**.

Example layout (concurrency ↑, scale →):

| concurrency \ scale | **low** | **medium** | **high** |
|---------------------|---------|------------|----------|
| **high** | **SELECT**<br>`batch · lat · cache` | | |
| **medium** | | | **OSM**<br>`batch · dur · par` |
| **low** | **ClickBench**<br>`batch · dur · par` | **select-64**<br>`batch · lat · io` | **CBC**<br>`write% · dur · par` |

The point of naming SELECT / select-64 / ClickBench / OSM / CBC on the board is pedagogical as much as coverage: the **5D size+ACID idea sounds heavy** until each cell is a **bite-size workload** you can run and reason about — same space, smaller teaching units.

| Outer cell (scale × concurrency) | Protocol | Iso face A | Iso face B | Iso face C (tuning) |
|----------------------------------|----------|------------|------------|---------------------|
| **low × high** | pgbench small **SELECT** (e.g. scale **100**, many clients) | **batch** (atomicity surrogate — work per client/transaction) | **lat** (latency; connection path implied) | **cache** / locality; **not** write% or durability |
| **low × low** | **ClickBench** (in-memory hits; low concurrency query faces) | **batch** (`work_mem` — atomicity / batch-size surrogate) | **dur** (durability; shows up on DB creation / load time) | **par** (how deeply parallel to take the computation). Collation/locale is a **platform quirk**, not a board axis — see [clickbench.md](clickbench.md) |
| **medium × low** | **select-64** / `select-scatter-64` — classic **1 client, low queue depth** random index→heap | **batch** (scatter-N) | **lat** | **io** (I/O class / coalescing); **not** write% or durability |
| **high × medium** | **OSM** (planet-class, middling parallel) | **batch** (checkpoint tuning — timeout / `max_wal_size` / completion target; write % is **fixed** for this protocol so it is not a board axis) | **durability** (four sync/WAL faces — primary OSM cut) | **par** (parallel activity allocation — Darwin I/O tier shapes parallel resources; `OSMNODECACHE` steers which parallel processes get more) |
| **high × low** | **CBC** host-chart (e.g. scale **400**, 1 client) | **write %** (four ticks) | **durability** (two today; four later) | **par** (Ver/W/G detail under this label) |

**CBC iso cube (worked example).** Outer board cell stays high scale × low concurrency. The hex-silhouette cube uses:

| Face | Ticks |
|------|--------|
| **write%** | four stages low→high write: `selectr` (0%) → `cluster` (45%) → `vacuum` (50%) → `ctas` (100%) — keep all four. Measured data-only disk splits (WAL removed, `reports/rw-ratio.sql`); axis labels in `reports/cbc-iso-faces.py` |
| **dur** | **two** points today: `replica`/`fsync=on` (host-chart) and `minimal`/`fsync=off` (fast extras). Room to grow to **four** later (OSM-style durability set) without changing the face |
| **par** | ordered Ver/W/G ladder (e.g. `17/-/8` · `18/3/8` · `18/8/8` · `19/12/8` · `19/12/16` …); board label stays **par**, ladder detail as today in `reports/cbc-vwg.py` |

Scores on the cube are still stage GB/s (selectr read; CLUSTER/VACUUM/CTAS peak either), same high-score rule as the Ver/W/G charts. Starter drawing: `docs/images/cbc-iso-cube-starter.png` from `reports/cbc-iso-cube.py`. Face heatmaps (one server): `reports/cbc-iso-faces.py` → e.g. `docs/images/cbc-iso-faces-twilight.png` / `cbc-iso-faces-court.png` (write%×par, write%×dur, dur×par). Twilight dur×par grid **complete** (2026-12-13): nine Ver/W/G ticks × two dur faces — durable **167/168/170/171/186/187/172–174** + minimal/off **176/183/177/185/178/188/179/182/180**, including **`19/8/12`** (**187**/**188**). Redraw: `docs/images/cbc-iso-faces-twilight.png`. Soft durable CTAS on **171/173/174** (~5 GB/s) still visible (real mid-band; not noise). Siren PG18 **8/8**/**8/12** hole-fill is separate. **Court** iso faces **complete** (2026-12-15): durable **16/-/8** (**56**), **18/3/8** (**40**), **18/12/16** (**55**) + `minimal/off` **59** / **58** / **57**. Durability tax clearest on CTAS/VACUUM; selectr already near the ceiling. Redraw: `docs/images/cbc-iso-faces-court.png`.

Shared idea: outer grid is **scale × concurrency**; each iso cube picks three of **batch / dur / par** (plus protocol-local lat/cache/io/write% when needed). Together that is the five dominant faces — **size + ACID**. Platform quirks stay off the big board. Matplotlib polygons. Data already in results for these cells.

- [ ] **5D OLTP storage space (write-up)** — **scale / batch / concurrency / parallelism / durability** (= size + ACID); test set as held axes; **3×3 scale×concurrency prototype** with iso cells; SELECT/ClickBench/select-64/OSM/CBC filled; medium → hotspot → edge; point at face browser in [goals.md](goals.md)
  - Existing: `docs/intro.md`; crosstabs; `reports/cbc-vwg.py`; [seq-scan-reads.md](seq-scan-reads.md); `docs/workloads/osm.md`; ARM select-scatter; [clickbench.md](clickbench.md)
  - Future home: section under Results internals or extension of intro/results (not `docs/benchmark-space.md` until warranted)
  - Include: origin story above; repeats/`SETTIMES`; metrics-as-axes; verbal dimensions; analytics = other spaces; prototype board above; **in-RAM = low scale** for ClickBench
- [ ] **3×3 iso face-browser prototype (code)** — Matplotlib board: outer scale×concurrency grid; hex-silhouette cubes in filled cells (SELECT, ClickBench, select-64, OSM, CBC); leave empty cells blank
- [ ] **CBC write% stage splits (measure)** — replace estimated read/write % on the write% axis (`selectr` 0 / `cluster` ~40 / `vacuum` ~50 / `ctas` 100) with measured rMB:wMB (or equivalent) from CBC runs; rationale for the estimate was CLUSTER must read index+data to rewrite, VACUUM need not read the index
  - **First pass (2026-12-19)** — `reports/rw-ratio.sql` computes all three per test (+ disk minus WAL). Durable host-chart sets, court / siren / twilight agree within ~3 pts on disk:

    | stage | disk w% | disk w% minus WAL | estimate |
    |-------|---------|-------------------|----------|
    | selectr | 0.1 | 0.1 | 0 |
    | INDEX | 22 | 21 | — |
    | CLUSTER | 52 | 42–45 | ~40 |
    | VACUUM | 63–67 | ~50 | ~50 |
    | CTAS | 100 | 100 | 100 |

    Other families (disk / minus WAL): OSM **58–60 / ~52**, pgbench init **73 / 64**. The estimates were data-only splits; the WAL-subtracted disk number reproduces them.
  - **Logical methods (buffer writes vs blks_read, or vs read+hit) fail on CBC.** CREATE INDEX / CLUSTER write through bulk paths that skip shared buffers (PG16 court **56**: CLUSTER 1.2% buffer-write share while disk shows ~50%); CTAS new-page extends land as `blks_hit`, so read+hit buries writes. They are still fair for buffer-driven loads, on pre-17 rows with real `buffers_backend`: OSM **57.6%**, pgbench init **52%** (vs blks_read). On PG17+, with no backend writes collected yet, OSM drops to **29%**, so don't quote logical numbers from 17+ until the fix has collected new data.
  - **Collector bug (fixed in `benchwarmer`)** — PG17+ query emitted `buffers_alloc` before the literal `0 AS buffers_backend`, so every PG17+ row has alloc in `buffers_backend` and `buffers_alloc = 0` (why read-only selects showed writes = reads). Now rebuilds backend writes from `pg_stat_io` (17: `writes`; 18+: `write_bytes/8192`). Repair old rows with `regress/bgwriter-pg17-backfill.sql` (not yet run on any DB). Needs farm redeploy (stash → pull → pop).
  - **Relation extends collected (`buffers_extend`, PG16+) — does NOT recover INDEX/CLUSTER writes.** `pg_stat_io` relation extends (18+: `extend_bytes/8192`) land in `test_bgwriter.buffers_extend` → `write_internals.extend_mbph` → `submission`. First hypothesis was that this is where CREATE INDEX / CLUSTER bulk writes were hiding; **disproved 2026-12-19**. Court set **60** (PG18, 18/3/8 minimal/off): CTAS extends **61.67M** blocks (505 GB, equal to its backend writes: same blocks counted twice), INDEX **0**, CLUSTER **1**. A PG18 scratch test confirms it: CREATE INDEX ×2 and CLUSTER on a 326 MB table moved `pg_stat_io` by 0 / 0 / 1 blocks, CTAS by 41.7k (~326 MB). Index builds and CLUSTER use the smgr bulk-write path, which `pg_stat_io` doesn't count. The earlier "~786M `bulkwrite` blocks" on court came from CTAS-style loads using the bulk-write buffer ring. So the extend column covers shared-buffer extends only (CTAS/COPY), overlaps `backend_mbph`, and is not additive with it. **Disk minus WAL remains the only way to see INDEX/CLUSTER writes.** older results DBs get the column from `prequel.sql` (with `tests.db_disks`); old rows stay NULL; `rw-ratio.sql` shows it as `w_pct_ext`. Set **60** also verified the 17+ backend-writes fix: selects now show 0 backend writes and the real `buffers_alloc` (set 58, same config before the fix, had alloc in the backend column).
  - **Disk weaknesses:** includes WAL and any non-PG traffic; meaningless when cached (scale-100 SELECT / hot ClickBench show "99% write" from trickle — `min_mb` floor in the report); Darwin `diskN_MB/s` is combined so no split. **Fixed (2026-12-19..20):** `write_internals` disk columns used to average device rows (diluting avg on multi-disk hosts, siren CBC avg write was 1/3) and only knew Mac `disk0` (Abbey stripe set **41** was NULL). They now sum the **database devices** per second, truncating to the second because Linux device rows in one sample differ by microseconds. Database devices come from `tests.db_disks`: `benchwarmer` detects them on Linux (data dir + `pg_wal` + tablespaces → `df` → `lsblk -s` whole disks, so md/LVM resolve to members; `'none'` when `TESTHOST` is remote) and stores Darwin `DISKLIST` as given. That keeps siren/twilight OSM source, flat-nodes, temp and root/log disks out no matter how loose `DISKLIST` is (it now only controls import). History: `regress/db-disks-backfill.sql` sets each set's busiest device, plus explicit stripes/splits (abbey **40/41** `disk5 disk7`; siren **49** `nvme0n1 nvme2n1`, a one-off with `pg_wal` moved to the Firecuda that gave no speedup); the view falls back to the test's busiest device if still NULL. Busiest-device is wrong for runs that barely touch disk (in-RAM SELECT / hot ClickBench sets land on the root/log disk), and NVMe numbers shuffle across boots — including mid-set reboots (twilight **76**, **98**, **101**). Both **siren** (2,925/2,928 tests) and **twilight** (2,179/2,187 tests) are now resolved per test by `regress/db-disks-from-mounts.py`, reading each test's `pg_settings.txt` (`Data directory filesystem:` when present on newer `pgbent_tune info` runs, else the `mount` table against the host timeline, and `'none'` on client-only runs like siren **54/63/64** and twilight **103/114**). Drive-stamp audits also fixed historical `server_disk` / `submission.disk` drift where `server.server_disk` stayed frozen on `SK41 2TB`: `regress/siren-disk-backfill.sql` relabeled siren **4–7** (`FireCuda 530 4TB`; sets **8–33** confirmed on `/sk41`), and `regress/twilight-disk-backfill.sql` relabeled 1,215 twilight tests — **1–50** `FireCuda 530 4TB` (`/fire4tb`), **51–52** `Sabrent Rocket 4 Plus 2TB` (`/rocket`), **76–98** / **105** / **107–111** `Crucial T705 2TB` (`/crucial`, then `/fire` mountpoint reuse at ~7.7–8.0 GB/s write), and a blank row in **124** `Fury G5 4TB` (note: sets **53–75** in-RAM `scale=100` SELECT left `server_disk` as `SK41 2TB` though PGDATA lived on `/` with 0 GB on `/sk41`; 48 twilight tests have no `test_metrics_data` rows; 41 of them have `iostat.csv` / `vmstat.csv` / `psql.log` in their results directory and predate `metrics2csv`. **TODO when twilight is back online:** run `./metrics2csv <test> twilight` **one test at a time** for 267 269 270 271 273 276–287 290 291 292 294 295 296 297 300 301 304 339–345 (OSM, sets 5–52), 449 484 512 1070 (init), 636 2623 2624 (select). **Never `metrics2csv recurse`** — it re-imports every test and can wipe good data; it exists for fixing early defects on new servers. Tests 443–447 (set 55) and 643 / 652 (set 64) have no metric files and stay empty. Afterwards re-run `regress/db-disks-from-mounts.py --server twilight --check` and spot-check `write_internals` for the FireCuda / Rocket OSM loads). Verified on court PG16/PG18 (`nvme0n1p2` → `nvme0n1`); md/LVM resolution not yet exercised on a live host. Verified: abbey **39** unchanged, abbey **41** stripe CTAS **6545** / CLUSTER **7596** / selectr **5558** MB/s peak (matches the hand-summed legs), siren **130** avg ×3 with peaks unchanged, twilight mid-set reboots (**76**, **98**, **101**) and cached runs (**82**, **153**, **156**) clean, court **55** unchanged. Needs a `submission` rebuild (~21 min) to propagate `write_internals` disk numbers into `submission`. **Rising (2026-12-20):** sets **62–102** have mount tables and are resolved per test (`/rocket` 62–67, `/inland` 68+); sets **3–61** predate `pg_settings.txt` and keep busiest-device (every set there is single-active-disk, plus `md127` for the IronWolf RAID in 26–29). Findings: NVMe numbering flipped between sets **98** and **99** (Ubuntu 23.04 reinstall: `/inland` moved `nvme0n1` → `nvme1n1`), so busiest-device had picked the root disk for the 990-test CRL set **98** and for **99–102**; and rising sets **75–78** (titled “Rocket 2TB 22.04”) ran on the Inland (`/inland` at 3–4.4 GB/s; the Rocket did 6.1–6.65 GB/s in 63–67), so they are restamped `Inland Performance 2TB`. CRL sets (client rate limited SELECT, CPU studies) are not disk studies; their disk stamps follow the mount table and are otherwise academic.
  - **Decided (2026-12-19):** iso-face write% labels use disk minus WAL; only change from the estimates is CLUSTER 40% → **45%** (`reports/cbc-iso-faces.py` relabeled). Twilight/court face PNGs redraw after the next all-server CBC sync.
  - **INDEX (`cbc-t04-index`) explored, not promoted (2026-12-19):** measured **21%** write (disk minus WAL), the only stage between selectr 0 and CLUSTER 45. It stays out of the highlights (platform chart, iso faces) because it ranks platforms the same as CLUSTER: best durable peak GB/s @400, INDEX vs CLUSTER, court **10.4 / 11.2**, siren **9.7 / 11.1**, twilight **8.6 / 10.0** (CLUSTER rebuilds the index, so the overlap is expected). Its peak also hides the 21%: the read scan and the index write come in separate phases that each run ~9–10 GB/s, so only the run average shows the split.

### Platform / farm ops

- [x] **New farm server onboarding (doc)** — [new-farm-server.md](../platform/new-farm-server.md) + `util/bootstrap-farm-host`; written while bringing **`super`** online (SSH done; results DB / NOPASSWD sudo still open)
- [ ] **Darwin VACUUM ~1.7 GB/s ceiling (platform dissect)** — Abbey CBC VACUUM stuck ~**1.4–1.7 GB/s** while selectr ~**6 GB/s** and stripe CTAS/CLUSTER **beat** fabric writes (set **41** proved the disk). Same class as ClickBench slow-sort → [collation](../platform/collation.md): document and isolate as a **Darwin platform** concern, not a drive miss. Evidence + queue in [seq-scan-reads.md](seq-scan-reads.md) § Darwin / Mac CBC. Future home: `docs/platform/` Darwin sibling (or section under [darwin.md](../platform/darwin.md))

### Basic log format

Document what pgbent writes during a run and how it lands in the results DB.

**Why first-party collectors.** Metrics are owned in-process (`iostat`, `vmstat`,
`timed-os-stats`, small SQL such as DB size / client counts every second), not
delegated to an external APM. Experiments that handed metrics off lost
second-level troubleshooting and left Greg unsure which traces to trust. Release
weeks always mean a lot of lab firefighting; that granularity is how failures
like a mid-import table rewrite (DB size cliff in ~5s) get diagnosed. Document
this design choice alongside the formats.

The schema grew the same way: each year a study needed extra metadata, so
another column landed — never a grand design. When a published number looks
wrong, the check is the text files behind `test_metrics_data` (siren SELECT
rounding every 32-client face to 200 W; the 1-second `PkgWatt` series was
~62 W at 1 client and 199.6 on the PPT rail). A monitoring-system sample
would not have that detail, and 60-second averages hide the same cliffs.
That is why the collector work stays.

- [ ] **Queries** — pgbench log lines, latency samples, custom SQL capture format
  - Existing: `timing` table (CSV staging), `tests` summary columns; `export-latency-metric.sql` as OHLC export sketch
  - Implementation: out-of-DB per-second summary is a side of the gnuplot latency migration — [plotting.md](plotting.md) (pandas/numpy, not Perl)
- [ ] **Capture automation and process pruning** — how collectors start/stop, zombie cleanup on crash
  - Existing: `benchwarmer`, `metrics2csv`, `util/pgbent_powermon`; known issue in [plotting.md](plotting.md) backlog; zombie `timed-os-stats` note in `pg-release-runs`

### Metric import ideas

- [ ] Patterns for bringing external metrics into `test_metrics_data` (formats, naming, registration in `metrics_info`)
  - Existing: `init/metrics_map.csv`, `metrics_info` prefix/multiplier model, `metview.py` query as consumer example
  - Prefer extending the simple collector path over replacing it with a black-box agent

### Database metrics suggestions

End-to-end guide for Postgres-side metrics collection.

- [ ] **Capture scripts** — periodic SQL attached to a run (`pg_stat_*`, `pg_buffercache`, custom)
- [ ] **Parsing scripts** — shell/Python that normalizes collector output
  - Existing: `metrics2csv`, `util/results-parse`, `util/power-sensors-parse`
- [ ] **Intermediate storage**
  - [ ] Multi-column vs single-value metric formats (`test_stat_database` wide rows vs `test_metrics_data` name/value pairs)
  - Existing: `init/resultdb.sql` (`test_stat_database`, `test_statio`, `test_bgwriter`, `test_metrics_data`)

### Sample processing queries

Worked examples readers can run against the results DB.

- [ ] **Latency as a metric** — OHLC and similar time-bucket aggregations over `timing`
  - Existing: `export-latency-metric.sql`; per-second min/avg/max in `metview.py` / `test_metric_summary`
- [ ] **Buffer stats** — reads from `test_bgwriter`, buffer-cache views, checkpoint pressure
  - Existing: `reports/bufreport.sql`, `reports/bufsummary.sql`, `reports/write_internals.sql`
- [ ] **MB/s comparison table** — throughput columns on `test_stats` / submission views
  - Existing: `test_stats` (`hit_bps`, `read_bps`, `check_bps`, …); Streamlit explorer
- [ ] **Views**
  - [ ] Combining test and DB metrics in one query (`test_metrics_decode`, joins to `tests`)
  - [ ] Latency and metrics overlays on a shared time axis
  - [ ] **Overlay builder app** — choose fields to overlay (fun standalone tool; document spec even if unbuilt)
  - Existing: `test_metrics`, `test_metrics_decode`, `test_metric_summary` in `init/resultdb.sql`; `metview.py` (single-metric time series)

### Query aggregation

Patterns for heavy or rolling analysis over large result sets.

- [ ] **Materialized queries** — when to pre-aggregate vs live views
- [ ] **Streaming window** — rolling windows over `test_metrics_data` / `timing` without loading full runs into memory
  - Existing: `date_trunc` grouping in `metview.py`, `reports/` SQL examples

### Set comparisons

- [ ] How test sets are defined, compared, and graphed across configuration changes
  - Existing: `docs/results.md`, `docs/reports.md`; `./webreport`, `./limited_webreport`, `./rates_webreport`; `reports/compromise_params.sql`

### Replication to central node

- [ ] Architecture for consolidating results from multiple benchmark hosts into one results database
  - Existing: multi-`server` schema in `init/resultdb.sql`; `explorer/submission-explore.py`, `explorer/results-bridge.sql` (partial)

### Use

Operator-facing workflows once data is in the results DB.

- [ ] **Web report** — `./webreport` output layout, regeneration, HTML under `results/`
  - Existing: `docs/results.md`; implementation plan in [plotting.md](plotting.md) (gnuplot → Python)
- [ ] **Crosstab comparison charts** — client × scale grids, set-over-set overlays
  - Existing: gnuplot scripts in `plots/`; `reports/compare.py`, `reports/bars.py`
- [ ] **Test CRUD** — insert/update/delete tests and sets, cleanup bad runs
  - Existing: `docs/reports.md` § cleanups; `latest_set`, `list_orderbyset` helpers mentioned in reports doc

---

### Tuning studies (measured write-ups)

Published studies live under `docs/model/` today. New measured work that is still in flight can sit as a plan until the page ships.

- [ ] **Optimizing Seq Scan Reads — Linux** — map sequential-read peaks on Linux storage with the five-dimensional grid process above
  - Scope: **x86 twilight** and **arm64 court** so far (DGX Spark); Darwin after Linux is understood
  - Early probes: **select-pages** / select-range read at good speed, but index-lookup overhead dominates too much of the path for a pure seq-scan study
  - Current face: CBC **`selectr` / `t02`–`t03`** (and related CBC scan stages) with medium-spacing cuts on batch size (read-ahead → `tests.multi`), then worker / I/O GUCs, densifying hotspots and expanding edges
  - **Arc closed for storage gen:** Postgres **>14 GB/s** for a cycle finishes pgbent **following the PCIe 5.0 curve** — see [seq-scan-reads.md](seq-scan-reads.md). Publish the measured write-up; do not reopen “chase the SSD rating.”
  - Existing: [seq-scan-reads.md](seq-scan-reads.md) (living study plan); `docs/workloads/cbc.md`; `reports/cbc-best.sql`; Court/twilight CBC sets
  - Future home: `docs/model/`-style measured write-up (or a workloads sibling), not a leaderboard row

- [ ] **Linux NUMA on multi-socket** — platform guide (sibling to [linux.md](../platform/linux.md)) for locality, interleave, pinning, and how prepared SELECT / pgbench workers interact with nodes
  - **Why now:** farm finally has a quiet 2S instrument — **`super`** (2× EPYC 7702 / 256 threads). Single-socket desktops never taught this page.
  - **Power story:** `super` is also the **prior-gen cores/watts** reference against desktop Gen5 efficiency — same jobs, more sockets thrown at them. Use it that way in power write-ups, not as another PCIe 5.0 GB/s peak hunt.
  - **Extreme `shared_buffers`:** first farm instance large enough (~504 GB) to watch pools far past desktop norms; queued on [pgbench-select.md](pgbench-select.md) § Next on `super` (not started).
  - **Why careful:** public multi-socket TPS and “just set this sysctl” write-ups are often method-shaped marketing, not reproducible locality studies. Prefer measured cells on `super` with second-grain metrics over lore.
  - First signal (2026-12-13 probe): sockets prepared **`-j 64`**, T=60 — unbound 256/512 ≈ **1.33M / 1.54M**; node0-locked ≈ **1.54M / 1.59M** (~**+16%** at 256, ~**+3%** at 512). Formal set **2** unbound peak still **1.67M** @ 1024. Trails `siren` ~2.1M; locality helps mid-client, less at the plateau. Details: [pgbench-select.md](pgbench-select.md) § NUMA SELECT probe.
  - Still open for the platform guide: direct postmaster `numactl` (membind stuck after `pg_ctl`), 1024c on one node, interleave control, power/`Busy%` with TPS.
  - Same host’s other first study: ClickBench scores on `super` — see [clickbench.md](clickbench.md) § Next (`super` face); memory mark expected between 2-channel siren and high-bandwidth abbey.
  - Future home: `docs/platform/linux-numa.md` (or a section under Linux standard OS tuning) + optional measured notes under `docs/model/`

## Suggested doc structure (when writing)

These topics likely become one or more pages under a new **Results internals** or **Metrics guide** section rather than scattered edits:

0. Database-first design (framing essay)
1. Schema and hierarchy (Sample schema)
1b. Benchmark parameter space (five dimensions, pivots, test set as slice)
2. Capture pipeline (Basic log format + Database metrics suggestions)
3. Storage formats (Intermediate storage)
4. Query cookbook (Sample processing queries + Query aggregation)
5. Comparison and publishing (Set comparisons + Use)
6. Multi-host (Replication)

## Out of scope here

- Agent/developer workflow → [AGENTS.md](../../AGENTS.md)
- Code roadmaps → [plotting.md](plotting.md), [metview.md](metview.md)
- Inline `# TODO` in source → stay near the code

## Writing conventions

- Match tone of `docs/intro.md` and `docs/results.md` for operational guides; `docs/model/*.md` for measured tuning write-ups.
- Link to Streamlit results or `reports/*.sql` when citing examples.
- Images live under `docs/images/` for the Jekyll site.
