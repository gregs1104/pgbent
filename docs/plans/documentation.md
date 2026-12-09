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

**Why five axes.** Each ACID property shows up as a *range* of workload behavior: Atomicity → commit size / locality; Consistency → WAL strategy; Isolation → client count; Durability → sync/write options; plus **scale**. That is the cube. Analytics workloads sit in other spaces; do not force them into this one.

**Founding idea (8.2 vs 8.3).** Map a workload grid, run each cell **3–5 times**, and graph means with **error bars**. The original axes were **scale × clients**. Anything you can capture to a text file and import can become an axis or a plotted metric later — power sampling normalized across hardware is the modern example (`pgbent_powermon` → `test_metrics_data`). GUCs and durability knobs are the same idea: discrete points on a face of the space, told apart in SQL (`test_settings`), not by inventing a new product.

Dimensions (spoken form used in studies; schema columns in parentheses):

1. **Size / scale** — `tests.scale`, `dbsize`
2. **Clients** — `tests.clients` (Isolation range)
3. **Locality / caching** — working-set fit vs RAM, cache warmth, connection path, OSM node cache, … (Atomicity / access locality)
4. **Batch / operation size** — range length, MULTI / `-Dmultiplier`, read-ahead KB, I/O combine size, … (Atomicity / commit and I/O batch)
5. **Durability** — `wal_level`, `fsync`, `synchronous_commit`, and related GUCs held in `test_settings` (Durability + Consistency/WAL face)

A **test set** holds configuration constant while one face of the space is explored. Every study maps only a chunk of the full space for the storage under test; the whole space is never exhaustively searched. What people call “parameter tuning” is cutting these faces and looking for edges.

**Exploration process (how grids are cut).** Slice a **2D face at medium spacing** (and often vary a third parameter slowly across faces). Review the grid for **hotspots**, then turn up detail only there. When the interesting cells sit on the **edge of the grid**, expand that edge in the review phase rather than densifying the whole face. That is the process that found the NVIDIA CPU peak and the select-pages / select-range peak; Court's select-range MULTI edge is the same feedback pattern. OS / GUC knobs that are swept rarely (governor, read-ahead, trim, coalescing) stay in the set name or in `tests.multi` when the value is a multiplier; they are not worth full database wiring. Presentation today: `\crosstabview` / gnuplot crosstabs (heat maps optional — color for readers who do not light up peaks on a number grid).

- [ ] **5D OLTP storage space (write-up)** — name the cube; ACID→ranges origin; test set as held axes; 2D face as the unit of work; medium → hotspot → edge; crosstab as today’s artifact; point at face browser in [goals.md](goals.md)
  - Existing: `docs/intro.md` (client × scale only); `limited_webreport`, `reports/compromise_params.sql`, reports `\crosstabview`; living example in [seq-scan-reads.md](seq-scan-reads.md)
  - Future home: section under Results internals or extension of intro/results (not `docs/benchmark-space.md` until warranted)
  - Include: origin story above; repeats/`SETTIMES`; metrics-as-axes (power, WAL rates, …); verbal five dimensions above; note analytics = other spaces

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
  - Existing: [seq-scan-reads.md](seq-scan-reads.md) (living study plan); `docs/workloads/cbc.md`; `reports/cbc-best.sql` (PG19) and `reports/cbc-best-pg18.sql`; Court/twilight CBC sets
  - Future home: `docs/model/`-style measured write-up (or a workloads sibling), not a leaderboard row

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
