# Agent guide

Guidance for AI coding agents working in this repository. Human-oriented documentation lives at [getbent.io](https://getbent.io) (`docs/` in this repo).

Keep changes short and actionable. Preserve shell-script-first orchestration and database-first data flow unless the task explicitly asks otherwise.

## Architecture

- **Shell orchestration** — `benchwarmer`, `runset`, `webreport`, `rates_webreport`, and `limited_webreport` call `pgbench`, `psql`, and OS measurement helpers.
- **Results database** — `init/resultdb.sql` defines the schema (`tests`, `testset`, `timing`, `test_metrics_data`, `metrics_info`, …). Reporting and graphing read from here; do not invent columns. Tests are points in a five-dimensional parameter space (client, scale, script, read/write blend, locality); see [documentation.md](docs/plans/documentation.md) § Benchmark parameter space.
- **Owned, second-grain metrics** — collectors are deliberately simple (`iostat`, `vmstat`, `timed-os-stats`, small SQL like `util/metric-query.sql` for `pg_db_size` / client counts, power helpers) and land in `test_metrics_data` every second. That is the point of the toolkit’s shape: when a load fails mid-run you can trust the trace and see cliffs (e.g. DB size dropping hundreds of GB in a few seconds) that opaque delegated APM stacks never made trustworthy. Painful to keep alive (zombie collectors, Python/Homebrew breakage, TRIM waits) — especially around a new major — but **observable**. Do not “simplify” by outsourcing metrics to an external product unless asked; preserve second-level, file-and-DB-backed capture.
- **Reporting** — SQL in `reports/`; legacy graphs via gnuplot in `plots/`. New work uses Python/Matplotlib/Pandas (`metview.py`, `reports/*.py`). See [docs/plans/plotting.md](docs/plans/plotting.md).
- **Workloads** — under `wl/` and `tests/`; executed by `runset` / `benchwarmer`.

## Workflows

```text
createdb results && psql -f init/resultdb.sql -d results   # once
./newset 'description'                                       # new test set
./runset                                                     # run grid
./benchwarmer <clients>                                      # single run
./webreport | ./limited_webreport 1,6,7 | ./rates_webreport 2,8,9
python3 metview.py <server> <test>                           # per-run metric graphs
```

Streamlit explorer: `explorer/submission-explore.py` (`st.connection` example).

## Conventions

- Shell scripts use `$RESULTPSQL` for results-DB access; follow patterns in `benchwarmer`.
- Register new metrics in `metrics_info`; store samples in `test_metrics_data`.
- **Query Log on every farm run.** `conf/*/conf.d/farm.conf` turns on `logging_collector` and `jsonlog`, so `benchwarmer` tails events into `test_log_data`. `logging.conf` stays a general deployable file, including `log_lock_waits` and the default `log_min_duration_statement=5min`. Each test set overwrites deployed `zz-log-duration.conf` (loads last): pgbench SELECT `5min`, CBC and ClickBench `0`, OSM `10ms`. `util/set-log-duration` writes that file and reloads. `logging_collector` needs a restart. See [docs/plans/query-log.md](docs/plans/query-log.md).
- **JIT stays off.** PG19's default is `jit=off`. Keep that for every workload, including ClickBench. Do not turn JIT on to match an older run. `conf/16`–`18` pin `jit=off` in `network.conf` because those majors default on; `conf/19` pins the same. `benchwarmer` runs `util/require-jit-off` and refuses the test if `SHOW jit` is not `off` on `TESTPORT`, or on `RESULTPORT` when that is a different cluster.
- `tests.script` holds pgbench script names (`select`, …) or workload names (`osm2pgsql%`).
- Many scripts expect GNU coreutils (`nproc`) and optionally gnuplot. Feature-detect where needed (`webreport`, `rates_webreport`).
- **One run log: `logs/pgbent.log` in the checkout** (gitignored; `mkdir -p logs`). Everything run in the background appends to it: `nohup ./runset >> logs/pgbent.log 2>&1 &` and workload drivers. No per-run log files, no directories outside the checkout (`~/pgbent-logs`, `/tmp` — wiped on crash/reboot and loses the only copy of a multi-hour fill). One-off helper scripts, when an existing `wl/` or `util/` tool can't do the job, also live in `logs/` and stay there — they are candidates to become new `wl/` workloads.
- **Log size.** In the prep window before each test (no test running), after confirming the live PG parameters (`SHOW …` on `TESTPORT` / `RESULTPORT`) match what the test is meant to measure, check `ls -lh logs/pgbent.log`. Over 10GB, rotate once: remove any `logs/pgbent.log.1` / `.1.gz`, move `pgbent.log` to `pgbent.log.1`, `gzip` it. Only one previous log is kept.
- **Keep the testing loop running.** A finished test almost always has a next step: the next test, dropping leftovers, cleaning up logs, analysis. Workloads post to Slack #perf-farm (`C0CGMKDNGGY`) through `util/notify-done` when they finish. During farm work, keep a subscription to that channel open, end the turn, and take the next step when the notice arrives. That is the default; it avoids assembling the flow one waiter at a time. A background `while pgrep …; sleep` waiter on the host is still a valid tool when it makes sense (e.g. a step that must start right away with no agent in the loop, or a workload that doesn't notify). See `pg-release-runs` § Fleet notes for its pitfalls.

## Farm git sync (hard rule)

DUT checkouts keep **local edits in tracked `config` / `params`** (`SUDODATA=1`
for package power, `SOCKETS`, ports, archive host, workload pins). That is
intentional: `git diff` shows the farm delta, and stash/pull forces
reconciliation when upstream `config` changes. **Do not** hide those knobs in
`config.local` to “survive” a pull — `config.local` is for secrets only (e.g.
Slack webhook).

Agents have burned farm days by `git checkout -- config`, copying only `params`
back, or running after a wipe left stock `SUDODATA=0`.

**Required workflow on any remote pgbent checkout:**

1. `git stash push -u -m 'farm-sync'` (include dirty `config` / `params`; stash
   **all** local changes if unsure).
2. `git pull --ff-only`.
3. `git stash pop` (or `stash apply` then drop when clean).
4. **Stop if stash pop conflicts or `config` / `params` are not restored
   exactly** to the pre-pull farm values. Resolve the conflict; do not run
   benchmarks on stock upstream `config`.
5. Spot-check: `git diff config` still shows the farm delta (e.g. `SUDODATA=1`).

Never `git checkout -- config`. Never “fix forward” with a fresh repo `config`
and hand-copy a few lines. The stash round-trip **is** the workflow.

## Farm disk leftovers (hard rule)

Before starting any test on a farm host, list database sizes on every online cluster and `df -h`. Drop leftover `cbc` / `clickbench` / `gis` / `pgbench` databases from earlier tests you ran before the next test begins, unless the user says repeats still need them; never from inside workload scripts, and never while a test is running (unlink I/O lands in the test window). Anything but `results` on the results cluster is a misplaced leftover. Leftovers skew performance results (a dirty drive means a re-run before publishing) but not I/O-accounting audits, so flag them rather than block on them for those. Details: `pg-release-runs` § Before starting a test.

## Farm Postgres clusters (hard rule)

Before running benchmarks on any farm host, check `pg_lsclusters` and `SHOW shared_buffers` on every online port:

- At most **two** clusters may be online: the **results** cluster (`RESULTPORT`, shrunk to **`shared_buffers = 1GB`** via `osm-mem-16.conf`) and the **test** cluster (`TESTPORT`, study `shared_buffers`, e.g. `48GB`). Stop every other major (`sudo pg_ctlcluster <ver> main stop`, `start.conf` = `manual`).
- When benchmarking the results cluster itself (`TESTPORT = RESULTPORT` at study `shared_buffers`), stop the other test clusters first — and shrink `RESULTPORT` back to `1GB` (`osm-mem-16.conf` + restart) **before** moving `TESTPORT` to another major. Leaving two `48GB` clusters up on a `128GB` host (court, siren, twilight) pushes anonymous memory into swap on `db_disks`.

## Where to look first

| Task | Start here |
|------|------------|
| Schema / data shape | `init/resultdb.sql` |
| Run orchestration | `benchwarmer`, `runset` |
| SQL reports | `reports/*.sql`, views `test_stats`, `test_metrics_decode`, `test_metrics` |
| Metric usage | `test_metrics_data`, `metrics_info`, then `reports/` |
| Programmatic DB access | `explorer/submission-explore.py` |
| Per-run metric graphs | `metview.py`, [docs/plans/metview.md](docs/plans/metview.md) |
| Plotting migration | [docs/plans/plotting.md](docs/plans/plotting.md) |
| New PG release study (e.g. PG19) | Skills `pg-release-config`, `pg-release-runs`, `pg-release-publish`, `pg-release-polish` in `.cursor/skills/` |
| Graph label layout | [.cursor/skills/scatter-label-layout/SKILL.md](.cursor/skills/scatter-label-layout/SKILL.md) — scatter points (`reports/label_layout.py`) and horizontal bar value labels (`reports/osm-relation-power.py`) |
| Post-wrap polish | [.cursor/skills/pg-release-polish/SKILL.md](.cursor/skills/pg-release-polish/SKILL.md) — slim charts/datasets, labels, thin landing/leaderboard, clear WIP; flow tuning → hardware → regression → power |

## PG18 graph labels

When tuning Matplotlib snapshot graphs, read
[scatter-label-layout/SKILL.md](.cursor/skills/scatter-label-layout/SKILL.md).

**Scatter charts** — one label per dot, inside the plot grid; use
`place_point_labels()` plus per-CPU overrides for crowded markers.

**Horizontal bar value labels** — measure whether the descriptive string fits
inside the bar. Long bars (the ones that extend farthest right) are usually
wide enough for **inside placement with contrast-colored text** (white on dark
bars). Short bars keep **outside-right** labels; set `xlim` from measured label
width so nothing leaves the plot area. See `plot_relation_efficiency()` in
`reports/osm-relation-power.py`.

## Active plans

Plans live under `docs/plans/` in two categories:

**Implementation** — code to build or migrate:

- [plotting.md](docs/plans/plotting.md) — gnuplot → Python (project-wide)
- [metview.md](docs/plans/metview.md) — per-run metrics grapher
- [pgbench-select.md](docs/plans/pgbench-select.md) — Phoronix-comparable SELECT + package power
- [clickbench.md](docs/plans/clickbench.md) — ClickBench faces; **super** 2S cell queued (CPU/Hot compare); Cold 6 NVMe next after that
- [seq-scan-reads.md](docs/plans/seq-scan-reads.md) — Optimizing Seq Scan Reads — Linux (twilight / court)
- [internals-collection.md](docs/plans/internals-collection.md) — per-version map of which Postgres stats each collector captures (`pg_stat_io`, `pg_stat_wal`, checkpointer, wait events, `metric-query-*.sql` tiers)
- [query-log.md](docs/plans/query-log.md) — tail `jsonlog` over SQL into `test_log_data` for pgtune's Query Log panel, joined to `pg_stat_statements` by `query_id`

**Documentation** — topics to write for getbent.io when time allows:

- [documentation.md](docs/plans/documentation.md) — documentation backlog (includes Seq Scan Reads study write-up)

**Long-term goals** — directional ambitions; do not treat as active work unless asked:

- [goals.md](docs/plans/goals.md) — multi-year project direction

Prioritize **Python/Matplotlib** for new graphing work unless the task is explicitly fixing legacy gnuplot output.

## Non-goals

- Do not rewrite shell orchestration in Python unless requested.
- Do not guess schema; read `init/resultdb.sql` or query the DB.
- Do not expand `metview.py` to graph every metric by default without checking the metview plan (priority-range filter + stacked CPU/memory compositions). Do not invent ad-hoc stacks or hard-coded “important metric” name lists outside that design — use `metrics_info.visibility` / decode `vis`.

## Known issues

- Solaris: `benchwarmer` may need `/usr/xpg4/bin/tail` instead of `tail`.
- Crashed benchmarks can leave zombie OS stats processes (see [plotting.md](docs/plans/plotting.md) backlog); clear via `pg-release-runs` (zombie `timed-os-stats` / `newgis`).
- Lab hardware can impersonate software bugs (overclock, thermal power-off, flaky CPUs). Reproduce on a second machine before declaring an upstream regression — see `pg-release-runs` § Recording findings.
- Rising is offline; after any rising archive re-import, re-apply `regress/rising-cpu-backfill.sql` (set 86 two-server guest must be **R7 7700X**, not R9), `regress/rising-mem-backfill.sql` (`server_mem_gb` from MemTotal: 64GB 3950X era, 125 after, 8GB set 98; set 86 is 64 for the remote 7700X), and `regress/rising-disk-backfill.sql` (set names → Intel 750p / Inland Performance 2TB / Sabrent Rocket 4 Plus 2TB / IronWolf 510x4; set 86 disk stays blank).
