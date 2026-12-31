---
name: pg-release-runs
description: >-
  Open and run pgbent studies during a PostgreSQL release cycle such as PG19:
  flag a study with newset on each participating machine, run the workload
  (osm2pgsql planet load, pgbench grids, or custom), validate, and ship the
  results with upload/download for assembly. Use when a new study topic comes up, when preparing a
  server for a release cycle, or when launching or babysitting study runs.
disable-model-invocation: true
---

# Release study runs

## Publish cycle (two snapshots)

The public cadence is roughly **two years between “middle” study campaigns**,
with two getbent.io snapshots per major:

1. **Release snapshot** — fair, unified configs (same `shared_buffers`,
   durability corners, SELECT faces) so CPUs and majors compare cleanly.
   19rc1 is that snapshot for PG19.
2. **Mid-cycle studies** — *after* that release snapshot, still inside the
   publish cycle: GUC retunes, OS upgrades, hardware swaps, Planet refresh,
   packing experiments. This is where `shared_buffers` 48→32 and Study 3
   belong. A new Ubuntu/Debian release can eat most of a mid-cycle (years
   that have one). PG18’s mid-cycle was largely the multi-process GIS /
   osm2pgsql fallout, so little else moved.
3. **Final snapshot** — before the next major’s release work; freeze what
   the mid-cycle learned. These skills came online while Greg was finishing
   the **PG18 final snapshot**; they document a cycle that was already in
   motion.

“Post release-snapshot” **is** mid-publish, not “publishing is over.” Do not
retune the unified fair cells until the release snapshot is frozen; then open
mid-cycle adjustments deliberately.

A release cycle starts with **no studies**. When a topic comes up (a new
GUC, a suspected regression, new hardware, an OS setting), a study is opened by
flagging test sets with `newset` on each machine that will take part. Several
studies run in parallel across the fleet. Once enough machines have reported,
the study's data is assembled (see `pg-release-publish`). Config prep is
covered by `pg-release-config`.

**New-version tooling period.** Every major starts with a stretch of getting
the farm onto the new packages (conf.d, PGDG/Homebrew, OSM stack, collectors,
`newset` labels). That period is **already over for PG19**. **2026-10-20 —
19rc1 validated:** took the top leaderboard spots with a tiny delta over
18. The leaderboard is how this lab judges a release; it's easier than
tracking medians. Everything tested — three Linux platforms plus a Mac.
Siren OSM import finished; that closes the SELECT-then-OSM pair on the 9950X. **PG17** and **PG18** each
dragged for months because a real defect showed up (Ubuntu packaging bug in
17, GIS bug in 18). Community **19rc1 testing deadline is 2026-11-12**; this
lab is **weeks ahead**. **2026-10-27 — 19rc1 lab data wrap:** all rc1
archives local, `submission` rebuilt (**13 588** rows / 7 servers). Court
OSM hardware-best **148**, twilight **188** Gi + **125** Gi cells, siren
SELECT **15–19** (fair PG16 **2.06M**), charts regenerated. Mid-cycle
studies (shared_buffers 48→32, OS upgrades) stay open; release-snapshot
cells are frozen.

## Siren 9950X retirement (full data)

Retire **9950X + SK51** with a complete pack before the chip comes out.
Twilight already **leads relations/s** (4590 vs 4529); this OSM is the
9950X archive and a second rc1 pass, not a bid for the relations crown.
**2026-10-23 — 9950X testing closed.** Set **108** has durable **3265**
(4.49h / 668 overall / score 1176) and alternate **3266** (4.14h / 725 /
1454; `fsync` off / `wal_level=minimal` / FPW off) — in the beta4 fast
band. **2026-11-07 — 9600X reinstalled** (9950X out). `server` row on
siren updated for the new CPU / core count; decade picks that up on the
next upload/download. No agent SSH.
**Court 19rc1 testing wrapped** (2026-10-27). Set **12** test **148**
(fast, `max_wal_size=256GB`) is the new **hardware-best** OSM score on
the Spark — see court host note.

Hands-on on siren (no agent SSH):

1. Put **PG19 rc1** back on **SK51** if it is not already there (catalog
   **20261006**, `debug_assertions` off).
2. **Empty `;`** (`wl/empty-grid`, `SCRIPT=nothing`) on the existing
   scale-100 database (`SKIPINIT=1`). Same cell as SELECT: 90s,
   `SETTIMES=2`, clients `1 2 4 8 16 32 64`. **Sockets `;` and
   sockets simple `constant` are in** (set 107). `;` 1-client
   **281,019** / **280,201**; peak **4.05M** simple / **3.81M**
   prepared at 32 (re-run 3254 / 3251). 64-client prepared **3252**
   is 3.65M TPS, avg 7 μs, P90 0, max **1.45 s** — repeating stalls
   on the per-row plot, not a connect() artifact. That is why every
   `pgbench -l` row is copied. Sockets `constant` is in both faces:
   simple 1-client **179,635** (5.6 μs), peak **2.48M** at 32, 1.79M at 64;
   prepared 1-client **212,745** (4.7 μs), peak **2.96M** at 32, 2.24M at 64.
   Execute `SELECT 1` +1.1 μs, plan it +0.9 μs, lookup +2.9 μs.
   Then TCP faces if the box is staying up. Then OSM.
3. **OSM 19rc1** set **108**: durable **3265** 4.49h; alternate **3266**
   4.14h. That closes 9950X tests. Power down.
4. Swap to **9600X**.

## Comparing versions

Hold `conn_method` constant. An early mixed `latest_set` on siren put PG18
sockets next to 19beta4 host and looked ~25% down. That was a **test-method
error**, not debug assertions — `SHOW debug_assertions` was off on those
beta4 rows anyway. Not worth chasing; cover the whole connection grid once
the RC is ready. Always sweep the four faces (sockets vs host, simple vs
prepared): PG18 connection study, kept as a code exercise. Phoronix switched
to prepared years ago and reset public history; numbers went up, few noticed.
Public note: [Comparing versions](../../../docs/workloads/select.md).

Scale 100 SELECT is ~1.6GB in RAM; a disk swap between pins does not matter.

Siren 9950X, 90s, 32 clients, mean of two `SETTIMES`, same `conn_method`:

| pin | conn | TPS |
| --- | --- | ---: |
| 18.3 | sockets prepared | 2,013,812 |
| 19rc1 | sockets prepared | 2,058,653 |
| 19beta4 | host prepared | 1,500,701 |
| 19rc1 | host prepared | 1,517,063 |

19 took the ranking cell with a tiny delta over 18 and over 19beta4. Beta packages can still ship
`--enable-cassert` (wiki); that was not this drop.

SELECT also publishes **transactions per joule** per client count (same
1-second `PkgWatt` integral as OSM kJ). At the 200 W PPT rail every face
burns the same ~17.8 kJ in 90s; sockets prepared does about twice the
work of localhost TCP simple. Energy efficiency is the virtuous side of
the protocol fan.

## How a study is identified

`./newset 'description'` inserts a `testset` row (`server`, `set` serial, `info`).
Every test run afterward on that machine belongs to that set until the next `newset`.
In `submission`, these appear as:

| Column | Source | Scope |
|--------|--------|-------|
| `batch` | `testset.info`, the newset description | **The cross-machine study key** |
| `batch_id` | `testset.set` | Per-server serial; not comparable across machines |
| `server` | `SERVERNAME` | Machine |
| `category` | `testset.category` | NULL means publishable; set it to retire or hide a set |

Study SQL selects by these columns. The PG18 dirty-memory study used
`server='siren' AND batch_id BETWEEN 35 AND 41`, which is a single-machine study selected by set range.
For a multi-machine study, **use the same description prefix on every machine**
so assembly can match on `batch`.

## Opening a study

**Method (since 8.2 vs 8.3).** Map a workload **grid**, run each cell **3–5 times**,
graph means with **error bars**. Original axes were scale × clients
(`SETTIMES` / `runset`). Anything capturable to a text file and imported can
be an axis or plotted metric — power normalized across hardware is the
template; durability GUCs, `shared_buffers`, and `maintenance_work_mem` are
discrete points on the same idea, split in reports via `test_settings`. A
study that stops at one run per corner is unfinished. **Last step:** write a
query that shows the study (see `pg-release-publish`). For PG19 that is SQL +
static getbent.io pages — not a hosted Streamlit app.

```
Study: <topic>
- [ ] Write down the question and the grid axes (GUC, node cache, scale, …)
- [ ] Plan repeats per cell (OSM: 3–5 via repeat-gis / complete; CPU-bound SELECT: `SETTIMES=2` unless the two diverge; noisier pgbench: `SETTIMES` 3+). **Do not default to a ton of runs** — they take too long. Published SELECT ladders keep the **highest** TPS at a point when core-ratio artifacts or obvious trend-breaking noise show up; if a cell is in doubt, **pile more results onto that point** to raise confidence rather than grinding every client count equally.
- [ ] Confirm the active set is still the right batch (same major version, same planet, same non-GUC context)
- [ ] Choose the participating machines and the shared conf/<N> baseline
- [ ] On each machine: apply the setting → reload/restart → run the workload (same set)
- [ ] Reports split variants via test_settings (fsync, wal_level, shared_buffers, …), not via a new set
```

### When to call `newset`

A set is a **batch of related work**, not one config. Trying a new set for every
GUC change was a mess; the PG18 history is full of sets that mix parameter
combinations on purpose.

That mix is intentional and supported by the reports. `reports/osm-speed.sql`,
the OSM submission helpers (`reports/submission.sql`, `submission-best-osm.sql`,
`write_internals.sql`), and the published study SQL pull common GUCs into each
row — `shared_buffers` / `shared_gb`, `maintenance_work_mem`, `max_wal_size`,
`checkpoint_timeout`, `fsync`, `wal_level`, checksums, parallel-maintenance
workers — so variants in one set stay distinguishable without a new batch.

Call `./newset` when you need a **named batch**, for example:

- A new PostgreSQL major (or a named beta/RC campaign worth separating)
- A new raw planet dump / OSM data vintage
- A different workload script family, client topology, or hardware role that should not mix with the current batch
- **Opening a study** that should stand alone later — same description prefix on every
  participating machine so assembly can select it. PG18's published sections
  (checkpoint, dirty memory, network, …) started as sets flagged this way, then
  became study SQL and results pages. Use a clear `testset.info` while the topic
  is live; GUC variants *inside* that study stay in the same set.

Do **not** open a new set just to flip `osm-wal-*`, `osm-fsync-*`, `osm-fpw-*`,
`osm-mem-*`, `maintenance_work_mem`, or other GUCs on the baseline. Change the
files, reload, keep running under the same `testset.info`.

### Backfill into an earlier set (temporary set, then reassign)

When adding runs that belong with an **older** published/comparison set (e.g.
siren PG18 minimum-durability bridge into the set-70-era durable envelope) while
you are already mid-stream on a later set:

1. **`./newset '… temporary backfill …'`** — park the current work; new runs land
   in this scratch batch.
2. **Run and confirm** the backfill cells look accurate (hours, rates, GUCs in
   `test_settings`, WAL volume, etc.).
3. **Move the tests** into the target earlier set (no FK from `tests.set` →
   `testset`; still do it carefully on that server only):

```sql
-- example: temp set 72 → historical set 70 on siren
BEGIN;
UPDATE tests SET set = 70 WHERE server = 'siren' AND set = 72;
DELETE FROM testset WHERE server = 'siren' AND set = 72;
COMMIT;
```

4. **`./newset '…'` again** for the batch you were already using (or the next
   study), and keep adding there. The temporary `testset` row is gone; the
   reassigned `tests` rows now report with the earlier set’s `info` / batch.

Do **not** leave the temporary set around once the move is confirmed — assembly
and study SQL key off `batch` / `batch_id`, and a leftover empty or half-moved
set confuses both. Confirm row counts before/after the `UPDATE`. This is a
**Greg-operated** results-DB edit on the source machine (then `./upload`); agents
do not invent set-number surgery unless asked.

**PG18 minimum-durability backfill on siren:** stopped 2026-10-16 (Ways
deaths). The temporary-set → reassign path remains the way to land a later
bridge cell into an older comparison set.

Rules for running studies in parallel:

- **One active set per machine.** Runs go to whichever set was flagged last.
- **Change one GUC (or node-cache) variable at a time** within that set so
  `test_settings` stays attributable. Reset the previous variant before the next.
- **Baseline runs can feed several studies.** PG18's leaderboard and power studies
  drew on the same default-config OSM loads in shared sets.
- **Ask before setting `category`** on another study's sets; it removes them from publishing.
  Set it on the source machine, because the central copy is replaced on every `download`.

## Server prep (once per server per cycle)

```
- [ ] In ~postgres/pgbent: `git stash && git pull && git stash apply`
      The server's checkout will not have `conf/<N>` until this pull. `config` and `params` are dirty on every host, so stash first and apply after.
      **Stop if stash apply conflicts or `config` is not restored** — farm knobs
      (`SUDODATA=1`, ports, …) live in tracked `config` on purpose (`git diff`
      visibility). Do not `checkout -- config`, do not hide them in `config.local`,
      do not run on stock upstream `config`. See `AGENTS.md` § Farm git sync.
      **Ship `wl/` and `tests/` via the public repo, then pull.** Copying a
      script onto the box is the exception (court set 8: checkout at
      `8fc7fec` with dirty OSM `params`, `component-faces` not on origin
      yet). Do not make scp the default.
- [ ] Install PostgreSQL <N> (plus PostGIS, hstore for OSM) and deploy conf/<N>/conf.d
- [ ] Edit ./config: TESTHOST/TESTPORT/TESTDB, RESULTHOST/RESULTDB, SERVERNAME, DISKLIST, ARCHIVE
- [ ] **Linux `DISKLIST`** — set to the database disk device name(s) as they appear in
      `iostat` / `lsblk` (no `/dev/` prefix). Default in `config` is `DISKLIST="sda"`.
      NVMe hosts need something like `DISKLIST="nvme0n1"`. Wrong or stale values mean
      `metrics2csv` / `csv2gnuplot` produce no `iostat.csv`, so disk metrics never land
      in `test_metrics_data` (seen on court until corrected). On Linux `DISKLIST` only
      decides which devices get *imported* (comma-separated substrings; a loose `nvme`
      is fine and keeps side disks observable). Which devices count as the database is
      detected per test by `benchwarmer` (data dir + `pg_wal` + tablespaces → whole
      disks via `lsblk`) into `tests.db_disks`; `write_internals` disk MB/s sums only
      those. Watch for `WARNING: database disk … does not match DISKLIST`. Darwin:
      `DISKLIST` (BSD names, e.g. `disk5,disk7`) narrows iostat capture and is stored
      as `db_disks` as given.
- [ ] Results DB schema current: after the farm git sync (stash → pull → pop) brings
      in the new `prequel.sql` block, apply only its new statements by hand
      (`benchwarmer` does no schema changes). The 2026-12 block adds
      `test_bgwriter.buffers_extend` and `tests.db_disks`; without them the
      `benchwarmer` bgwriter insert and `tests` update fail. Never run the whole file
      on an existing DB (it drops/recreates tables). Do **not** install
      `write_internals` / `submission` on a farm node (see the upload note below);
      those views are rebuilt only on the analysis DB.
- [ ] Install sudo helpers in /usr/local/bin with NOPASSWD rules (see each script header):
      util/pgbent_tune (governor=performance, readahead 4096, fstrim)
      util/pgbent_powermon (power sampling; set SUDODATA=1 in tracked config on the DUT)
      util/pgbent_perf (perf record/report for OSMRELPROF=1 relation profiling)
      util/pgbent_blktrace (bounded blktrace + btt latency sample; osm-rel-prof and
      BLKTRACE=1 benchwarmer runs such as wl/arm-miss-isolation; apt install blktrace)
      util/pgbent_tune also disables NVMe interrupt coalescing when nvme-cli is installed
- [ ] Update the `server` table row (cpu/mem/disk/OS) if hardware changed — submission reports the human-readable disk from it
- [ ] Confirm osm2pgsql version: `osm2pgsql --version`; set SCRIPT to match — but see **OSM stack freeze** below before upgrading packages
- [ ] Planet + flat nodes paths: PLANET_FILE / NODES_FILE (defaults ~/osm/planet-latest.osm.pbf and nodes.db beside it). nodes.db must not land in results/; twilight may override NODES_FILE onto /fury0
```

`SERVERNAME` defaults to the hostname. It is part of every study key, so keep it stable for the whole cycle.
It must not contain `-`, because `download` parses the server name from the archive filename.

If a setup mistake (wrong `DISKLIST`, missing power import path, etc.) is fixed after runs
already finished, re-import from the on-disk logs without re-running the workload:

```bash
./metrics2csv recurse   # from the pgbent checkout; walks results/<server>/<test>/
```

That regenerates CSVs (including `iostat.csv` once `DISKLIST` matches) and reloads
`test_metrics_data` for every result directory. Safe only when no test is actively
writing those directories.

### Repair a finished OSM run with missing artifacts / TPS

When the load completed (`results.txt` has `osm2pgsql took … overall`) but
post-process died (Homebrew Python `init_sys_streams` / `Bad file descriptor`
during Darwin `metrics2csv`, empty `results.json`, null `tps`), rebuild without
re-running osm2pgsql:

```bash
# from the pgbent checkout on that server
util/repair-osm-result <test> <server>           # artifacts + TPS only
util/repair-osm-result <test> <server> --metrics # also re-run metrics2csv
```

`repair-osm-result` parses `results/<server>/<test>/results.txt`, writes
`results.json`, and fills **that** `tests` row. `util/art-import.sql` is
write-once (exact `server`/`test`, never `{}`, never replace a populated
cell) so repair is the path that can fill `{}` after a finished load.
Then sets OSM TPS to kNodes/s. Add `--metrics` once the Python/`DISKLIST`
issues are fixed.

A hard power-off of the DUT also takes the **results cluster** (siren: PG17
`:5433` on the same box). The old post-process used `max(test)` plus
`art-import` on **latest start_time**, and a failed OSM parse is `{}`.
That stamped `end_time=now()` **and replaced artifacts with `{}`** on the
last good cell — siren **3047** (set 72) was not uploaded yet, so it is
gone; **3083** was the later incomplete start. This is why durable became
the default (fewer trips) and why upload archives exist. `benchwarmer`
now `INSERT … RETURNING test`, will not close an incomplete OSM row, and
will not import `{}`. Salvage: `grep overall results/<server>/<test>/results.txt`
then `util/repair-osm-result` if the summary line survived.

Not repairable: incomplete loads (no overall line, tiny `dbsize`) — delete
those test rows/dirs instead. `nodes.db` belongs next to the planet file,
not in `results/`. Abbey set 11 test **64**
was recovered this way (404 kNodes/s); test **66** was still mid-load.

**Who runs studies.** Greg defines the matrix and points an agent at a host; he does
not babysit the loads himself. Commit conf / skill / report changes in the repo
first; the agent then pulls and executes on the target machine. Do not invent
host-only steps that are not yet in the repo.

**Why the metrics kit is painful on purpose.** New-release weeks always look like
this lab: broken post-process, zombie collectors, TRIM waits, mid-load failures.
Second-by-second first-party metrics (`iostat` / `vmstat` / `timed-os-stats` /
`metric-query.sql` DB size, …) into `test_metrics_data` are how you see *what*
happened (e.g. twilight 2599’s ~220GB `pg_db_size` cliff when `planet_osm_line`
was rewritten). Delegating that layer to other tools historically lost
granularity and trust. Keep the simple collectors; fix their edges — do not
replace them with an opaque stack mid-cycle. See `AGENTS.md` § Architecture.

The schema was never meant to be this large. Each year some study needs extra
metadata, so another column or metric lands. The 19rc1 SELECT power table is
the method: every face rounded to **200 / 200 W** looked copied; the 1-second
`PkgWatt` files showed 1-client ~62 W and 16+ clients pegged at **199.6**
(PPT rail). A monitoring-system average would have erased that check. Combined
with per-second averaging hiding cliffs, this lab is stuck with the collector
work on purpose.

### OSM stack freeze (hold regression points)

Do **not** casually upgrade osm2pgsql / PostGIS / related loader packages mid
cycle just because a newer build is available. Greg intentionally runs an older
pinned OSM stack so throughput stays comparable across majors and hosts; the
loader is part of the regression baseline, not “always latest.”

Cadence: refresh the whole stack about **every two years**, aligned with the
major **Debian/Ubuntu** schedule — and **this is that year** (2026 / PG19).
Until a few clean PG19 collections are in on the current pins, leave
`osm2pgsql` where it is (Linux fleet currently **1.11**; abbey may differ on
Homebrew — do not “fix” the others up to match without an explicit cutover).
After that data is in, upgrade to the new stack as its own deliberate step
(newset / note in study text), not as drive-by `apt upgrade` during a matrix.

**Where to explore.** Use **twilight** for PG19 study matrices (durability 2×2,
checksums on/off, `shared_buffers` / node-cache sweeps, `maintenance_work_mem`).
It is not the fastest box, but it has more RAM and disk than the alternatives,
so it tolerates WAL volume, swap pressure, and leftover clusters. **siren** and
**abbey** run out of memory or disk regularly — keep them on known-safe configs
and short backfills, not on “mess around” corners. Siren remains useful for
process notes and tight comparisons once a winner is known; it is a poor place
to discover that a corner needs 1.5TB of WAL.

**Lab CPU / thermal stability (roles flipped).** Treat hard power-off under OSM
load as a **hardware** failure class, not a Postgres bug. Greg does not run the
lab at full capacity over the summer for this reason. The post-PG18 plan was
to retire this lab and move the workload onto approved **datacenter** iron;
that did not happen. The farm is **Greg-owned** hardware now — do not assume a
DC cutover, a company disk refresh, or that siren’s 2TB / 240mm limits are
temporary corporate inventory. Finish the OSM/PG19 cells on these boxes.

| Host | CPU | Notes |
|------|-----|--------|
| **siren** | **9600X** (was **9950X**) | **2026-11-07 — 9600X back in** (9950X retirement pack closed; `server` row updated on box). **2026-10-18 — OSM probe finished in 4.07h** (clean hold through Ways; replacement for the wiped cell). **2026-10-18 — 32 clients is the max**: **2,011,141** then **2,016,484 TPS** (PG18, sockets SELECT, 90s). The two sets agree; halt after the second — CPU-bound SELECT is this tight, so **`SETTIMES=2`** is the default and a third only if they diverge. The missing rear vent had been capping this chip; ~2M is the 9950X unlocked. `newset` **`pgbench SELECT`** on **PG18**: **on-box UNIX vs localhost TCP** (overhead only; split on `conn_method`). Set **106** sockets prepared: PG18 **2,011,141** / **2,016,484** at 32 clients. Early 19beta4 **1.50M** cells in that `latest_set` were **host prepared** (method error, not asserts). **19rc1** covered the whole connection grid; sockets prepared **2.06M**. **2026-10-20 — 19rc1 SELECT+OSM done on the 9950X** (took the top leaderboard spots, tiny delta over 18; OSM import finished). Siren SELECT set is the **starter pgbench leaderboard**. **Retirement pack before 9600X:** empty `;` + `constant` + nothing 32/64 re-run (latency + watts, both configs) + one 4h OSM with `OSMRELPROF=1` (also re-tests rc1). Twilight already leads relations/s. Usual 18↔19 regression pair is **pgbench SELECT (small scale) + OSM (writes)**. True remote TCP at **128 clients** waits on the **new 2S**. `PREPARED=1` in params, `SUDODATA=1` already in `config`. Rear ST120 works **hard by the end of each 90s** and **harder during latency import** (`pgbench -l` at this TPS is a second heat spike). Thermal fix first was the right order. Rear **Lian Li ST120** exhaust is in; AIO pair also ST120s, **AIO cleaned of heavy dust**. Earlier heat had the new exhaust **maxed** (~**75°C**); it **chugged through Ways** (the old death phase) and in **Relation** the fan is at **medium** with **~60°C**. Chassis looks thermally fixed. **No agent SSH** — when a box is this fragile, Greg has to be hands-on to fix it; remote poking is how it gets worse. Data via `download`. **9950X SELECT** sockets grid is in (`wl/select-grid`, halt after two sets); then **9600X** for the OSM comparison SKU. The comparison / joules charts are done as graphics; they still have a **hole between high-power x86** (9950X **1046 kJ**, 13600K **824 kJ**) **and low-power ARM** (Apple **224 kJ**, NVIDIA **671 kJ**). **9600X** is that middle point — even better than the 9700X that was in the plan. OSM barely moved **9600X→9950X**. **2026-10-18 — Greg is looking for the 9600X** (the physical chip). PG19 sets 70/71 are enough for 18↔19. The **9600X** is the comparison SKU this box should publish: OSM barely used the 9950X’s second CCD (`Tccd2` ~43°C while Tctl/Tccd1 sat in the 80s), so the 16-core swap did not buy planet-load speed, only package watts (9950X **70 W** avg / **180 W** peak / **1046 kJ** vs Apple **8 W** / **37 W** / **224 kJ**). A 6-core **9600X** at nearly the same OSM score (~**47 W** avg / **89 W** peak on this board) is the bang-for-buck point on the system-comparison chart and a fairer fight against the Mac. **9950X** is still the short-pgbench / ~1M TPS chip; the 240mm AIO plus a missing rear fan could not hold OSM. Overhaul order: **1. rear airflow** done (Lian Li ST120 exhaust 2026-10-18, AIO ST120s cleaned). **1b. OSM probe** done: **4.07h**, held through Ways. Chassis is usable. **2. 19rc1 SELECT+OSM** done on the 9950X (2026-10-20). **3. retirement pack** (empty `;` + `constant` + nothing 32/64 re-run + 4h OSM with `OSMRELPROF=1`). **4. switch to 9600X** for the OSM / system-comparison SKU. Do not keep the 9950X here hoping AC will hold Ways. **2026-10-16 evening — parked.** Died in **Ways** again. Do **not** retry PG18 low-durability / thin-WAL on this chassis; that corner is what trips the board, and those cells get re-run after the WAL vs fsync split anyway. Downloaded set **70** (PG18.3 durable) vs set **71** (PG19 fast 2974/2975/3009/3010 and durable 3011–3013) is enough for the 18↔19 regression; twilight 117 vs 118 and abbey 11 fill the rest of the fleet. Rear case fan was the first fix (installed 2026-10-18); the 2026-10-16 Ways deaths were hot air staying in a chassis with none. Cooler is a **240mm AIO** (undersized for 9950X; 9600X was stable). **9600X→9950X barely moved OSM**, as expected (second CCD idle); the buy was for **short pgbench / ~1M TPS** (perceptually important). OSM *might* improve on a 9950X **after a larger heatsink**, not in this chassis. Workaround is the **room AC**, same as keeping the lab alive at **100°F** outside — not a CPU swap mid-grid. `wl/osm-import` `RECOVERY=3600` is an **informed** hour between planet loads (AIO/room heat dump); Greg expected another crash and wanted **`k10temp` live**. 2026-10-15 hard off; 2026-10-16 way ingest (`Node(10791148k …) Way(1133809k …) Relation(0)`); same-day restart still heat-soaked, `sensors` **Tctl 79°C / Tccd1 78.5 / Tccd2 42.6**, died in **Node** phase. Later the same day, cooled+AC **cleared Nodes at peak Tctl 87°C**; Ways sat ~**77°C** for a while with intake ~**68°F** (room normally **71°F**), then **still died in Ways** — 3°F of AC was not enough for the rest of that pass. Delete incomplete tests; thermal **starts as the host vanishing**. After the beta cells: rear fan (done), OSM probe (**4.07h**, done), then 9950X SELECT cells, then 9600X. Confirmed chip **`k10temp-pci-00c3`**: collect `sensors -u k10temp-*` (no sudo) → `Tctl_temp1_input` (package, vis 9) plus `Tccd1`/`Tccd2` (split, vis 5) — **do not average the CCDs**. The split is the teaching sample: **Tccd2 stayed ~43°C while Tccd1/Tctl sat in the 80s** — the second CCD is not on the OSM critical path, so extra cores on that die do not help a struggling load (and dump all the watts onto one hot chiplet). Live samples work; shutdown looks like the **motherboard cutting power near 90°C Tctl**, before the 9950X hits Tjmax throttle. Hands-on only — do not SSH. |
| **twilight** | **13600K** (was **14900K**) | **188GB** RAM, **Fury G5 4TB**. Roles used to be reversed: the **14900K** made twilight the unstable box. Back on a cool-running **13600K** it is trouble-free again — preferred host for long PG19 matrices. Mild SELECT off-ratio vs power-of-two. **Fairness follow-up (after other pending farm work):** add `pgsysinfo` thread points (**20** / **40** / **80**) to the Intel SELECT grid so pgbench can pin better to cores/threads — same class of fix as court’s Spark fills. This scheduling-ratio problem is old: Greg’s 2008 CFS / pgbench regression thread on LKML ([May 2008](https://lkml.iu.edu/hypermail/linux/kernel/0805.3/0797.html)) is the main history; pgbench **workers** support was added so multi-client runs had a shot under that scheduler. **Want to try:** physical **14900KS** on hand — still looks like the top of Intel’s all-time desktop lineup and a fairer head-to-head vs siren’s **9950X** (**16c / 32t**) than the **13600K**; **14900KS** is **24c / 32t** (same thread count). Future farm pin when thermal/schedule allows (not an OS-upgrade blocker). **2026-10-22 — up, no expected downtime.** Unused majors **14/15/17/18** `start.conf` **manual** (they all come up `auto` each boot; stop them). Results **16:5432** stays. **19rc1** test cluster recreated on the Fury symlink (`/var/lib/postgresql/19/main` → `/fury1/19/main`, catalog **202610061**). Set **119** `PG19 rc1`: sockets prepared SELECT **done** (2610 init, 2611–2624; 64-client **838k** / **757k**). **2026-10-22 11:06 ET — boot `/` hit 100%** during 2624 post-process: leftover **PG15** logs (179G + stuck `logrotate` copying 128G onto `postgresql-15-main.log.1`). 15 is down and its datadir is gone. Killed logrotate 1056, truncated both files as postgres (`/` back to ~34% / 296G). Empty `params` made face 2 fly through 0-TPS host cells; wiped 2625–2662 junk; **do not wipe 2610–2624**. 2622–2624 have TPS but no latency import. Remaining three faces resumed 11:11 (`remaining-faces.sh`). **Four faces done 13:22** (14 ok cells each face, 0 blank TPS). **OSM started 13:35** `repeat-gis` on set **119** (durable; do not `wl/osm-import`). TRIM was short on the fresh cluster (`/fury1` 4.5 GiB); first loop skipped the 3600s recovery. Test **2706** `osm2pgsql-1.11` / 5 clients / scale 75000. Nodes done 13:48 (10791148k @ 14.6M/s). **Ways healthy 14:01** (~99M @ 126k/s); live iostat writes on **nvme0n1** `/fury1` (~90 MB/s), not boot **nvme3n1**; planet reads **nvme2n1**; nodes.db on **nvme1n1**. gis 104 GB, WAL 33 GB. Pins: 19rc1 catalog **202610061**, fsync on / `wal_level=replica`, 48GB buffers. Do not `touch complete` yet (first load). `pgbent_perf` still not installed — no `OSMRELPROF`. See **Twilight boot + Fury 19 recreate**. Abbey has not gotten PG19 yet. |

Other machines:

- **abbey** — Mac Studio on Homebrew. **No PG19 during RC** — brew lags
  PGDG; every major still gets a brew pass **after** release bottles
  (PostGIS linked). Court is the ARM OSM cell. Abbey RC work is four-face
  SELECT + `nothing` / `constant` on **PG18** plus the OSM WAL vs fsync
  2×2. PG17 planet sets 8–10 done. **2026-10-16 — PG18 set 11 bundled
  cells:** fast 64/66 (7.43h/404, 7.49h/400) and durable 67/68
  (11.17h/268, 11.10h/270). Uploaded **2026-10-16**. **2026-10-22 — OSM
  2×2 unparked** on the same set: `wal_level` and `fsync` as separate
  controls, FPW on. First corner **replica + fsync off**. Do not
  `wl/osm-import` (it `newset "OSM"`). No `conf.d`; fold `conf/18/conf.d`
  into `postgresql.conf`. Capacity-constrained; not the exploration host. **Collector Python:** `./util/setup-python` → `.venv`
  (official CPython 3.12, not brew `python3` 3.15). PATH:
  `$HOME/repos/pgbent/.venv/bin` **before** brew python, **after** brew
  `shellenv` so `psql`/`pgbench` stay 18.6. Always `bash -lc`. After reboot
  wait out Spotlight/`mds*` and the end-of-recovery checkpoint before
  SELECT. `wl/select-faces` is copied; params still OSM until that driver
  rewrites them.
- **court** — NVIDIA DGX Spark (ARM64). As of 2026-10-14: **DGX OS 7.6.0 /
  Ubuntu 24.04.5**, kernel **`7.0.0-1019-nvidia`**. Spbm power works (test 13+);
  `DISKLIST="nvme0n1"` or `iostat.csv` is empty. **Done sets 26/27 (2026-11-18):**
  four-face SELECT scale-100 / 90s fills — sockets prepared **~485k** @10/16,
  **~960k** @20, **~533k** @32, **~547k** @40 (highest TPS; 16 beat set-7’s
  ~392k on re-run but still half of `nproc`). Mixed-core off-ratio confirmed.
  **PG18 set 4:** fast 16/17
  (7.81h/384, 7.74h/387) then durable 18 (8.68h/346) — about **+12% / −10%**
  vs abbey’s bundled **+49% / −33%**. **PG19 rc1 set 5** has enough to start
  with: durable **20/21/22** (8.73h/343, 8.78h/342, 8.50h/353) and fast **23**
  (8.30h/361, `fsync` off). **2026-10-19 — halted:** `stop-set cleanup` wiped
  unfinished **24**; `shutdown -h now`. SSH closed. Came back **2026-10-20**.
  OSM stayed parked through set 8 SELECT. **2026-10-21 — set 6 aborted because
  the box rebooted**, not because a sort failed. Tests 26–32 were one
  sockets-prepared pass; 64-client `COPY` of 55M `timing` rows was still
  wrapping (`timing.csv` 2.5G at 23:54) when watchdog ping to
  `192.168.50.1` failed and it **shut down at 00:07** (`Network is
  unreachable`). Disk-full is the known ingest failure mode (siren 31GB);
  court still has ~2T free. **Retest:** `wl/select-faces` (logs rc,
  continues). Skip 20-bucket / per-row gnuplot above 10M rows is
  optional time, not the court bug. New set, `SKIPINIT=1`. **Watchdog
  off:** Debian `watchdog` was leftover from a resolved power-management
  hang. Disabled the service and set `run_watchdog=0` /
  `run_wd_keepalive=0`. Kernel `[watchdogd]` left alone. **Do not use
  ping-to-gateway as a reboot trigger on this LAN.** The 10Gb segment
  (`192.168.50.0/24`, court `enP7s7` at 10Gb) is not fully reliable.
  Suspected path: **ARP handoff between the Mikrotik 10G switch and
  the Asus consumer routers upstream of it**. Default **MAC aging
  5 min** can drop court’s idle port mapping; next Mikrotik visit
  raise Bridge Host Table Aging / MAC Aging Time to **2h+**. Same
  signature as **~2s ping** until the ARP entry reappears; the
  watchdog reboot was the miss that stayed `Network is unreachable`.
  Do not configure the Mikrotik or Asus gear from here. A failed
  ping to `192.168.50.1` is a LAN glitch, not a hung host. Treat SSH
  drops the same way — retry, do not reboot. **Set 7 four faces
  done** 2026-10-21 22:09 UTC (`four faces done`, tests 33–88, all
  four `conn_method`s × 14).   No OSM after. **Set 8 done** 2026-10-22 20:21 UTC
  (`component faces done`, tests 89–144, sockets nothing+constant
  × prepared/simple × 14, 0 blank). 1-client means: `;` **100,843**
  simple / **94,911** prepared; `SELECT 1` **70,185** simple /
  **83,630** prepared. Wiped aborted set-6 **32** (5.9G `pgbench -l`
  leftovers) and init **25**. **2026-10-27 — 19rc1 OSM wrapped on court.** Set **12** test
  **148** (`PG19 rc1 OSM fast max_wal_size=256GB`): `fsync=off` /
  `wal_level=minimal` / `max_wal_size=256GB` / `maintenance_work_mem=8GB`
  / `shared_buffers=48GB`, **7.65h**, overall **392** kNodes/s, OSM
  score **~570** (`score_kips` from artifacts). That is the new
  **hardware best** on the current Planet for this box (beats PG18
  set-4 **566** / **387** overall; prior 19rc1 fast **23** was **521** /
  **361** at `max_wal=100GB`). Older PG16 **591**/425 cells used a
  smaller Planet and **20GB** `maintenance_work_mem` — platform history,
  not the fair Intel/AMD compare. Greg gave Spark every fair tuning
  tweak that fits the desktop matrix; **no more 19rc1 OSM on court**
  unless a mid-cycle study opens. Drop the `osm-max-wal-256` conf.d
  drop-in when idle. Durable set **9** **145**/**146** and earlier set
  **5** stay as the durable/profile archive (145/146 relation `perf`
  mostly unusable). Unreliable about booting; force-restart procedure
  not written down yet.
- **rising** — **5950X** now (was **3950X** in the 2022 `SELECT 1` /
  `;` notes). Large pgbench + OSM archive on the box. **2026-10-22 —
  will not start.** SSD may have lost state after a long power-down,
  or it needs a BIOS fix; Greg has not sorted which. Do not mix 2022
  rising TPS into the siren 19rc1 table. Not the 9600X joules-hole
  SKU. Do not start, probe the disk, or flash BIOS from here. CBC
  already published a 5950X / 128GB / Inland 2TB point.

## Near-term deadline (lab downtime)

**By Monday (solar power upgrade — lab goes down):**

1. **Basic PG19 verification** finished — enough clean durable (and planned
   alternate) OSM loads to trust the major, not the full GUC matrix yet.
2. **Court Spark PG19 OSM** — **done** (set **12** test **148** hardware
   best; 19rc1 OSM on court wrapped 2026-10-27).
3. **PG18 CPU vs power study at publication quality** — refresh/complete
   `osm-power` (and relation-power as needed) with current fleet points
   (including court Spark / abbey M-series / twilight·siren AMD·Intel as data
   allows); graphs + getbent.io page worthy of citing. Prefer data already
   collecting on the four boxes. Agent SSH: **abbey, court, twilight**.
   **siren** is Greg-only: a fragile thermal/disk box stays **hands-on**;
   do not SSH or change it. Still in the review loop via data Greg pulls
   over (`download` / results DB) — pair-programming split across the farm,
   not a blind spot. The 2TB squeeze is why it is easy to make worse remotely.
   Normally this is “buy a larger disk”; as of late 2025 fast 4TB pricing and
   availability make limping cheaper. Lab expansion was **July 2025** on purpose:
   early price rise read as the start of a swing boom (not luck) — do not
   “fix” the squeeze by retuning WAL upward.

Do **not** start the big twilight GUC exploration (durability 2×2 corners,
checksums, buffers, …) until Fury TRIM is understood and this Monday bar is
met. After the outage, resume the PG19 study sequence below.

**2026-10-16 — twilight parked (set 118 done).** Set 118 (`PG19 beta4`) is in
the assembly DB (`twilight-20261016-163051.tar.gz`): fast 2593–2595
(~4.8h / 623–628) and durable 2596, 2597, 2600, 2601 (~5.05h / 586–597),
about **+6%**. Box was powered down 2026-10-18; **back 2026-10-22** on 19rc1
(set 119). Four-face SELECT done 13:22 after the PG15-log disk-full (see
twilight host note). OSM `repeat-gis` started 13:35, same set; test **2706** **Ways healthy 14:01** (Fury `nvme0n1` writes confirmed).

**Siren retirement `OSMRELPROF` is the 9950X archive**, not the x86 peer
slot. Twilight still **leads relations/s** and remains the later control.

**After set 119 SELECT + usual OSM:** 128GB + `OSMRELPROF` vs court. The
comparison chart’s x86 peer for court’s relation `perf` is twilight:
**i5-13600K** is reliable, almost matches 9950X score (1407 vs 1480), and
**leads relations/s** (4590 vs 4529) at less package energy. Court’s Spark
reports **~121Gi**; twilight’s extra **188GB** would gift the node-cache /
OS-cache packing. Equalize with a Linux **`mem=`** kernel cap (GRUB) so
`MemTotal`, dirty ratios, and `pgsysinfo` / `server.mem_gb` all look like
the 128GB class — keep `osm-mem-128` as the Postgres tier. Then a **few
durable 19rc1** planet loads with `OSMRELPROF=1` (same path as court:
`pgbent_perf`, artifacts in the test dir). Not the big GUC matrix; TRIM
still taxes each `newgis`.

**Twilight report both RAM sizes** — do not collapse 128G-class into
188GB. `tests.server_mem_gb` is **188** (physical) vs **125** (GRUB
`mem=131G` → ~125 Gi `MemTotal`); set names say `mem=128G`. Leaderboard
already partitions on `mem_gb`. Keep both rows public.

| set | cell | mem_gb | hours | overall | score | notes |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| **119** | durable (best of 2706–2708) | **188** | ~5.09 | **589** | **~1061** | full RAM |
| **120** | fast **2710** | **125** | 5.01 | **599** | **~1213** | `fsync` off / minimal |
| **121** | durable **2711** | **125** | 5.43 | **553** | **~1040** | `OSMRELPROF` 10m **OK** |
| **122** | low-durable **2712** | **125** | 4.93 | **608** | **~1118** | replica + `fsync` off; **prof OK** |

**Profiles:** local `results/twilight/2711/` and `2712/` each have
`osm-rel-perf.data` (~780–820 MB), `osm-rel-perf-report.txt` (~12 MB,
65k samples, 0 lost), and `osm-rel-prof.log` (600s cap, done). **2710**
had no `OSMRELPROF`. Extra RAM did not buy hours (125 Gi fast/low-durable
match or beat 188 Gi durable wall-clock).

**False valley — PG16 SELECT on siren (set 112).** Sockets prepared 32c
**1,844,854** / **1,830,907** looked like a deep major dip vs PG15
**2.12M** / PG17 **2.07M**. **Not a Postgres regression:** `test_settings`
shows **`shared_buffers=1GB`** (`131072` 8kB pages) on every set-112 row;
peer SELECT peaks on 15/17/18/19 are **48GB** (`6291456`). Fresh PG16
cluster — config was copied from a PG17 instance that had already been
shrunk to 1GB (results-style / `osm-mem-16` class), not remembering that
cut. PG15 was fine because that major had been used before with the good
48GB study config. Set 112 stays in the archive; history keeps **max** TPS
so fair 48GB rows displace it — no longer in `SKIP_CPU_MAJOR`.

**Re-run (hands-on; no agent SSH).** Fix conf to **48GB** `shared_buffers`
(match 15/17/18/19 SELECT cells), restart, confirm, then fish **only** the
ranking cell:

```bash
# TESTPORT → PG16; SHOW shared_buffers must be 48GB before runset
psql -p "$TESTPORT" -c 'SHOW shared_buffers;'   # expect 48GB
./newset 'PG16 sockets prepared 32c peak re-run'
echo "SCRIPT=select" > params
echo "SETTIMES=5" >> params
echo "RUNTIME=90" >> params
./pgsysinfo >> params
cat >> params <<'EOF'
SCALES=100
SETCLIENTS="32"
SOCKETS=1
PREPARED=1
SKIPINIT=1
EOF
./runset
```

History keeps the **max** row. Do **not** cite the early 1GB-`shared_buffers`
1.84M rows as the PG16 face.

**2026-10-27 — fair PG16 SELECT closed.** After fixing `shared_buffers` to
**48GB**, set **112** sockets-prepared 32c peaked at **2,061,991** TPS
(also **2,053,302** / **2,046,260** / **2,005,389**). Placeholder cleared;
SELECT history regenerated with real **15–19** 9950X points.

**Closed — PG18 sockets-prepared peak fish (siren), 2026-11-07.** Published
max remains set **106** **2,016,484** TPS (32c sockets prepared). Tried
leaning the write-era conf for this fantasy cell: **`bgwriter_delay`**
back to default **200ms** (was **10ms**), and a **no page-checksums**
cluster (PG18 default checksums on). Both ran lower than the existing
results; tests deleted on siren (no upload). Not a measurable checksum
or BGW story on this workload — leave the published PG18 point alone.
(Checksum overhead as a dedicated PG18 study was deferred when the GIS
index-build bug took focus; this SELECT fish was the late revisit.)

**`server_mem_gb` under a mem= cap.** `benchwarmer` copies
`server.server_mem_gb` onto each `tests.server_mem_gb` row. Leave the
`server` row at the **physical** size (**188** on twilight) — that is the
chassis. For every test run under the GRUB cap, **manually**
`UPDATE tests SET server_mem_gb = 125 WHERE …` after the run (visible
`MemTotal` ≈ 125 Gi). Too late to flip `server.server_mem_gb` to 125
before the mem=128G series; set **120** test **2710** was corrected to
**125** on 2026-10-25. Do the same for set **121** (and later capped
cells) when each test row lands.

**19rc1 OSM on court — wrapped 2026-10-27.** Fast hardware best is set
**12** test **148** (`max_wal_size=256GB`, **7.65h** / overall **392** /
score **~570**). Durable archive: set 5 **20/21/22** + set 9 **145/146**
(relation `perf` mostly unusable). Download court when convenient so the
public OSM board can replace the PG16 Spark row. Community rc1 testing
deadline is **2026-11-12**; this lab should be weeks ahead.

Fleet notes (update as needed):

- **Standing testing loop.** Runs usually have a next step (next test, drop
  leftovers, log cleanup, analysis). Keep a subscription to Slack #perf-farm
  (`C0CGMKDNGGY`) open during farm work; each workload's `util/notify-done`
  post is the handoff, so end the turn and act when it arrives. A
  host-side `while pgrep` waiter is still fine when it makes sense (a step
  that must start right away with no agent in the loop, or a workload that
  doesn't notify). Mind the pitfalls below.
- **Do not** use `pgrep -f` patterns that appear in the waiter’s own
  `bash -c '...'` string — twilight’s Oct 15 `wait-then-repeat` matched
  itself forever and never started `repeat-gis` after 2600 finished.
- Starting `repeat-gis` under a live OSM load would `newgis` mid-import; only
  attach a loop when idle, or wait on PIDs that cannot match the waiter.

## PG19 study sequence

Ordered mid-cycle topics after the **19rc1 release snapshot**. Finish (or
park with enough data) before opening the next; do not fan out a second
matrix on PG18. OS upgrades and Planet refresh sit in the same window.

1. **Durability and WAL volume vs throughput** (open now — first PG19 study)
2. **Checksum overhead** (`data_checksums` on vs off) — deferred from PG18
3. **Node cache vs `shared_buffers`** (48→32 on `osm-mem-128`; after durable baselines match)
4. **`maintenance_work_mem` sweep** (after memory packing is settled)

### Platform / workload knobs (not GUC studies; after court is predictable)

Same one-parameter style as GUC work: fix the face, change one benchmark
setting, record it (`SETCLIENTS` / `tests.multi`), compare. Does **not**
gate OS cutover. See [ARM study § Next probes](../../../docs/studies/arm-random-read-vs-x86/index.md):

1. **OSM process parallelism on ARM (court)** — ladder osm2pgsql
   `--number-processes` / `SETCLIENTS` off the long-standing x86 **5**;
   ARM mixed-core may want a different peak.
2. **`select-scatter-N` ladder** — scripts for **2 / 4 / 8 / 16** (and
   optionally **1**) beside **64**; cold/hot miss grid on **court +
   twilight**. Standard single-row SELECT is the **select-1** end of the
   family; scatter sizes are separate scripts with matching `MULTI=N`
   (not `select-range`-style MULTI on one file).

## After 19rc1 release snapshot: OS upgrades (siren, twilight)

Mid-cycle work — do **not** start until the release-snapshot cells have wrapped
(siren dump, twilight set 119 SELECT+OSM + 128G corners, abbey WAL/fsync 2×2, court set 8,
OSM Power Spark cell as needed).

### Siren OS wrap (before the upgrade)

9600X mid-AM5 line is **PG18 + PG19 only** — enough to establish a basic
CPU regression line. Do **not** chase PG15–17 on this chip: that deep
backfill was done on the **9950X** to show long-term SELECT history can
mislead; repeating that time investment for the 9600X is not needed.
Older SELECT history on this host is still **9950X**. Hands-on; no agent SSH.

1. **Four-face SELECT on PG18** (same scale/runtime/`SETTIMES=2` as set
   **118**): sockets / sockets prepared / host / host prepared.
   **2026-11-19 — set 121 local + `submission`.** Sockets prepared peak
   **~887k** @32 (PG18) vs set **118** PG19 **~879k** @32 — basic 18+19
   9600X SELECT line is in.
2. **19rc2 durable OSM** (`fsync=on`, `wal_level=replica`, `max_wal_size=100GB`):
   **2026-11-19 — set 120 local + `submission`**, face confirmed
   (`fsync=on` / `wal_level=replica` / `synchronous_commit=on`). Tests
   **3576**/**3577**: **~4.37h** / score **1154** and **~4.34h** / **1128**
   (fast set **117** remains **1354**). Set **119** was `on`/`minimal`
   (**1256**), not full durable.
3. **Geekbench 7** on the current OS — **done** for siren (**915891**);
   see farm roster under OS cutover. Pair with a post-upgrade run so
   OS/kernel moves are visible outside Postgres.

Skip before upgrade: PG15–17 SELECT or OSM on 9600X, more AIO/RA on siren,
anything that needs twilight’s disk headroom. Archives
`siren-20261119-083836` / `twilight-20261119-085437` ingested; siren wrap
Postgres cells + twilight latest (incl. fast OSM **152** / score **1038**)
are in `submission`. Pre-upgrade GB7 banked. **Twilight PG18 SELECT faces
done (2026-11-19):** set **153** — sockets prepared **826633** @64 (vs
set **119** PG19 **838453**); `select-history` has 13600K 18→19.
**2026-11-19 — pre-OS wrap closed for court / siren / twilight** (SELECT,
OSM, GB7 as applicable). **Darwin I/O-class (QoS) closed (2026-11-20):**
unclamp is required for Relations/scatter; it is **not** by itself a fix
for OSM index wall time. **Open follow-up:** Study 5 — OSM index maint shape on Abbey
**tier 0** and on Linux (do not re-open brew-tier matrices).
**Desired Homebrew fix (not farm matrix):** extend `brew services` options so
the LaunchAgent I/O/QoS tier is adjustable — right long-term fix vs forever
`pg_ctl` on Abbey (see `docs/platform/darwin.md`).
**OS cutover next** (siren + twilight only).

### OS cutover (after the wrap)

**Geekbench protocol:** three runs; keep the **best** (normally by **multi-core**
score). If a run’s **single-core** is awful, discard that run instead and use
the best remaining. If there is **no clear single winner** (e.g. one run leads
multi, another leads single), keep the **two best**. Upload keepers to the
public profile [browser.geekbench.com/user/232126](https://browser.geekbench.com/user/232126).
**Licensed vs preview:** a licensed Geekbench install can skip uploading —
Greg uses that for private testing. Preview builds are the other deal: you
support the preview program by **uploading every result** (no private keep).
**Court (DGX Spark / aarch64):** stock x86 builds do not apply — grab the
**Linux/AArch64** preview from
[geekbench.com/preview](https://www.geekbench.com/preview/) (unsupported /
may mis-report system info; every run goes public). Preview builds are a
little **less tightened down** than licensed releases — run-to-run scatter
is wider, so “keep two best” shows up more often here.
**Court GB7 preview banked (2026-11-18):** no clear best — kept both
[914986](https://browser.geekbench.com/v7/cpu/914986) **2606**/**23501**
(best multi) and [914966](https://browser.geekbench.com/v7/cpu/914966)
**2639**/**23089** (best single); DGX Spark / ARMv8 / 20 cores /
**~2.8 GHz**. Residual court vs farm x86 (after coalescing + fair client
grid) is suspected **proportional to clock** — desktop x86 here is
**~5.7 GHz** territory (~**2×**); not expected to reach parity on this
envelope.
GB scores are **hardware detail / OS-vintage pins**, not a Postgres predictor —
correlation with pgbent SELECT/OSM is poor. Greg tried hunting a GB5 sub-test
that tracked PG; none did. Their old **SQLite** sub-test was especially
unreliable (smartly removed). Do not use GB to explain or rank PG cells.

**Pre-upgrade GB7 farm roster (2026-11-18/19)** — profile
[browser.geekbench.com/user/232126](https://browser.geekbench.com/user/232126).
**Abbey skipped** (no OS upgrade planned). Keepers:

| Host | CPU | Keeper | Single / Multi |
|------|-----|--------|----------------|
| **twilight** | i5-13600K | [914656](https://browser.geekbench.com/v7/cpu/914656) | **2506** / **17253** |
| **court** | DGX Spark | [914986](https://browser.geekbench.com/v7/cpu/914986) + [914966](https://browser.geekbench.com/v7/cpu/914966) | **2606**/**23501** + **2639**/**23089** |
| **siren** | R5 9600X | [915891](https://browser.geekbench.com/v7/cpu/915891) | **3055** / **14596** |

Twilight trio (keeper **914656** best multi; singles all fine): also
[914688](https://browser.geekbench.com/v7/cpu/914688) **2511**/**17243**,
[914674](https://browser.geekbench.com/v7/cpu/914674) **2505**/**17223**.
Beats the Geekbench Browser [i5-13600K reference](https://browser.geekbench.com/processors/intel-core-i5-13600k)
(**2370** / **15969**) — likely AIO cooling vs air coolers pulling the
average down. Twilight PG18 SELECT (set **153**) for `select-history` is
in; no further Postgres cells required before cutover on the three Linux
boxes.

1. Upgrade **siren** and **twilight** to the new OS releases (Greg names
   the targets; do not guess Debian/Ubuntu versions).
2. **Geekbench 7** again on the new OS; both GB7 runs should appear on the
   same public profile for the hardware detail write-up.
3. Re-test the main **SELECT faces** and **OSM** on the same 19 pin so an
   OS/kernel move cannot hide as a Postgres change. Usual pair: pgbench
   SELECT (small scale) + OSM (writes).
4. `./newset` with an OS-vintage batch so assembly can split pre/post OS.

Hands-on on siren (no agent SSH). Agent SSH twilight. **Court** is done
for this wrap (no OS upgrade in this pass). **Abbey QoS clamp chase
closed** — not a cutover blocker; no further brew-vs-`pg_ctl` matrix.
Index retune on tier 0 is Study 5 (separate). `super` already showed a
24.04 vs 26.04 SELECT drop and then died — treat an OS retest as
environment until a second host agrees.

**Execution.** Once a study’s matrix is written down here (and any conf fragments
are in git), Greg points the agent at **twilight** to run it. Repeat / validate
on other hosts only after twilight shows which corners matter — and prefer
known-safe settings on siren/abbey so they do not OOM or fill the disk mid-matrix.

### Study 1: durability / WAL volume vs throughput

**Question.** On the medium-frequency checkpoint envelope (`max_wal_size=100GB`,
`checkpoint_timeout=30min`), how much of the fast→durable gap is **WAL volume**
(`wal_level`) versus **sync waits** (`fsync` / `synchronous_commit`)?

Abbey PG18 set 11 paid a **severe** bundled penalty: fast 7.43–7.49h / 404–400
kNodes/s vs durable 11.10–11.17h / 270–268. Some systems are WAL-volume
driven; abbey is suspected **Darwin fsync** (APFS / `fsync` behavior, not
`wal_level`). Bundled `osm-sync-fast` / `osm-sync-durable` (conf 16–18) flipped
all of `wal_level`, `fsync`, `synchronous_commit`, and `full_page_writes` at
once and cannot answer that. Conf 18 and 19 split them:

| File pair | Axis | Default |
|---|---|---|
| `osm-wal-replica` / `osm-wal-minimal` | WAL volume (`max_wal_senders=0` with minimal) | replica |
| `osm-fsync-on` / `osm-fsync-off` | `fsync` + `synchronous_commit` | on |
| `osm-fpw-on` / `osm-fpw-off` | full-page writes | on |

**2×2** (same set; `test_settings`; **FPW held on**). **2026-10-22 — abbey
set 11 is running it on PG18** (Homebrew fold; Darwin fsync-suspect).
First corner **replica + fsync off**. Siren is parked (Ways deaths).
Twilight after set 119 OSM is the Linux comparison. Do not run a third
bundled fast/durable repeat.

| | `osm-fsync-on` | `osm-fsync-off` |
|---|---|---|
| `osm-wal-replica` | current durable | fat WAL, no sync waits |
| `osm-wal-minimal` | thin WAL, durable waits | WAL+sync off (add `osm-fpw-off` only to match historical fast) |

Fat-WAL (`replica` + `fsync` off) belongs on twilight’s disk headroom, not on
siren’s 2TB squeeze. `git pull` on siren does not change GUCs (conf.d is a
copy). Do not `cp` into `/etc/postgresql/19/main/conf.d` until its PG19 cells
finish.

**PG18 — backfill on siren: stopped 2026-10-16.** Do not retry PG18
fast/minimal / thin-WAL on siren (those Ways deaths were 240mm + no rear
fan). Those corners are re-run after the WAL vs fsync split, not by burning
more bundled cells on this chassis. Rear fan is in; leftover PG18 OSM is
the probe (**4.07h** 2026-10-18, replacement for the wiped cell). Hands-on only — do
**not** SSH siren.

**18↔19 from data already on decade.** Siren set **70** PG18.3 durable
(2970–2973, 4.45–4.52 h / 663–673) vs set **71** PG19 durable (3011–3013,
4.34–4.44 h / 675–690) and PG19 fast (2974/2975/3009/3010, 4.03–4.17 h /
719–744). **19rc1 durable 4.49h** matches that beta4 durable band. Twilight
117 (PG18.3 fast) vs 118 (PG19 fast+durable). Abbey set 11 is PG18 only
(Mac).

### Study 2: checksum overhead

**Deferred from PG18** — planned then, pushed forward to deal with GIS bugs.
PG18 defaulted `data_checksums` on for new clusters; the question never got a
clean OSM grid.

**Question.** What is the throughput / CPU / WAL cost of page checksums on the
same durable medium-checkpoint baseline used after study 1? Rows already carry
`data_checksums` via `test_settings` (`write_internals` / submission `csum`).

**How to run it.** Checksums are **cluster-level** (initdb / `pg_checksums`), not
a GUC flip on a live data directory. Prefer a second cluster on twilight (siren
already had an `18-nocheck` pattern) with checksums off, same `conf/19` otherwise,
same planet load, 3–5 repeats. Compare against checksums-on baselines from study
1 — do not retune durability or memory in this matrix. Publish via study SQL
keyed on `csum` / `data_checksums`.

### Study 3: node cache vs shared_buffers

Do **not** open this until study 1 has a durable baseline worth keeping and the
participating servers share that durable `conf/19` plus the same one-point OSM
load (`osm2pgsql-1.11`, 5 clients, same `scale` / `OSMNODECACHE`). Prefer all
four (siren, twilight, abbey, court) on PG19 when practical; do not block the
memory study forever on court if the others already match.

**Question.** The PG17 OSM config was a local maximum: high memory use that delivered peak throughput. Parallel GIN / index work in PG18 destabilized that peak (see the final PG18 retune commit). On 128GB hosts the node-cache phase packs `osm2pgsql` RSS (~60GB at scale 75000), `shared_buffers` (48GB in `osm-mem-128`), and shared memory into RAM and spills into the default ~15GB swap. When the loader enters the index phase it **drops the node cache**; Postgres pages that were pushed out are not pulled back automatically, then `maintenance_work_mem` × parallel maintenance workers allocates on top. Suspect the fix is to shrink **either** the osm2pgsql node cache (`scale` / `OSMNODECACHE` in `params`) **or** `shared_buffers` (`osm-mem-*`), not to keep chasing the PG17 packing.

**2026-10-26 — PG19 mid-cycle (after 19rc1 release snapshot).** Keep
**48GB** on the frozen fair comparison cells. In this mid-cycle window, cut
`osm-mem-128` `shared_buffers` **48 → 32GB** (and revisit
`effective_cache_size`) so 128GB-class packing has headroom — court OOMed
osm2pgsql mid-Relations on ~122 Gi with only 16 G swap; twilight survives
the same config with more swap / a few more GiB. Change the conf.d tier
once, rebaseline, and carry the winner into the **final snapshot** before
the next major.

**How to run it.** Explore the matrix on **twilight** first (agent-driven once
Greg points at it). `./newset` with a shared description prefix; change one
variable at a time (`osm-mem-*` tier or `scale` / `OSMNODECACHE`), keep
durability durable, and let report SQL separate rows via `test_settings`.
Compare hours, `overall_kips`, `score_kips`, `index_kips`, and swap/iowait across the index
transition. Replicate only interesting corners on other hosts; avoid packing
experiments on siren/abbey until twilight shows they fit. Promote a winner into
`conf/19` only with a commit that cites the study.

### Study 4: maintenance_work_mem

Open only after study 3 has picked a memory packing (or confirmed the current
one). Sweep additional `maintenance_work_mem` values on **twilight** under that
fixed durable + buffer/cache baseline — one GUC at a time, same set — watching
index-phase throughput and whether larger values revive the PG18-era
parallel-maintenance pain. Do not mix this sweep with durability, checksums, or
`shared_buffers` changes.

### Study 5: OSM index maint shape — Darwin tier 0 + Linux (open 2026-11-30)

**Scope honesty.** This may never run as a full matrix. A **small Abbey/Mac
pass on tier 0** is enough to learn whether PG18 can get back near PG17’s
faster index-build history. Linux (more workers, or fewer with much more
maint mem, toward the ~14 GB/s Gen5 ceiling) is optional follow-on if that
Mac probe is interesting — not a prerequisite.

**Premise.** Abbey: unclamping (`pg_ctl` / `tests.multi=0`) is the **only**
fix for the Relations problem — keep tier 0 for all further Abbey OSM.
The I/O-tier discovery reset the mental model of macOS: brew clamp was
quietly handicapping Relations-shaped work, so prior “Mac is slow at X”
reads need re-checking on tier 0. Indexes are the remaining sore spot —
PG17 was a competitive index-building platform on Abbey; PG18 is not, even
after fair `OSMNODECACHE=75000` redos (8 GB×workers=8 / 100 GB WAL vs PG17’s
20 GB / 2 workers / 256 GB WAL). ClickBench text-sort cliffs also show
Darwin can be expensive at sorting; index builds may need a different
shape than Linux defaults.

**Minimum Mac probe (do this first).** Tier 0, fast face, `OSMNODECACHE=75000`,
`MULTI=0`: restore **PG17-shaped maint** — `max_parallel_maintenance_workers=2`
and `maintenance_work_mem=20GB`. Compare index wall / `index_kips` /
line+poly seconds / overall hours to PG17 cells and to set **29** (tier 0,
workers=8, maint 8 GB). One clean run (cool disk if needed) answers whether
the old shape still works under unclamp.

**Optional / later.** WAL 256 GB ± `checkpoint_timeout=60min` on Abbey;
Linux maint sweeps on twilight (workers **>8**, or fewer with much more
`maintenance_work_mem`) aimed at index-phase write peaks toward the
[rated Gen5 ceiling](docs/platform/disks.md) (~14–15 GB/s; PG17 stalled
~11 GB/s). Do not mix brew clamp back into Abbey OSM work.

### Recorded setup: court, PostgreSQL 18 via PGDG (arm64, 2026-10-15)

Court was on Ubuntu’s `postgresql-16` (not PGDG). Goal: install PG18 from
[apt.postgresql.org](https://wiki.postgresql.org/wiki/Apt) the way twilight does
on amd64, then cut pgbent over. **PGDG publishes `noble`/`arm64` packages** —
`postgresql-18` 18.6 and `postgresql-18-postgis-3` 3.6.x are in the index.

**Do not `apt install` while an OSM load is on PG16.** The install upgrades
`postgresql-common` (257 Ubuntu → 293 PGDG) and refreshes `postgresql-16-postgis-3*`,
which is unsafe under osm2pgsql. Add the repo anytime; install only when the
cluster is idle (after `repeat-gis` finishes / `complete`).

#### Already done (2026-10-15, mid set-3 load)

As `gsmith` on court:

```bash
sudo install -d /usr/share/postgresql-common/pgdg
sudo curl -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc --fail \
  https://www.postgresql.org/media/keys/ACCC4CF8.asc
# /etc/apt/sources.list.d/pgdg.list (twilight-style major pin):
#   deb [arch=arm64 signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] \
#     http://apt.postgresql.org/pub/repos/apt noble-pgdg main 18
sudo apt-get update
# Simulated only:
#   sudo apt-get install -s postgresql-18 postgresql-18-postgis-3 \
#     postgresql-18-postgis-3-scripts
```

Repo was live; packages resolved. Install deferred until idle, then completed
**2026-10-15**:

- `apt-get install` PGDG `postgresql-18` 18.6 + PostGIS 3.6.4 (also refreshed
  `postgresql-common` / PG16 PostGIS). **`pg_createcluster 18 main --start`**
  was required — package install did not auto-create the cluster
  (`create_main_cluster` off in createcluster.conf).
- Port **5433** (`16/main` remains **5432** for the results DB).
- Deployed `conf/18/conf.d` by copy (fast-sync active in tree: `fsync=off`,
  `wal_level=minimal`, `shared_buffers=48GB`, `max_wal_size=100GB`,
  `checkpoint_timeout=30min`). `pg_hba` matched 16’s trust LAN block.
- `config`: `TESTPORT=5433`, `RESULTPORT=5432` (results stay on 16),
  `DISKLIST=nvme0n1`. `util/newgis` + PostGIS OK. `./newset 'PG18'`.
- **Shrunk results cluster:** flipped `16/main` from `osm-mem-128` (48GB) to
  `osm-mem-16` (`shared_buffers=1GB`) and restarted — see **Two majors in
  parallel** below. Then `nohup util/repeat-gis` (test 16, `osm2pgsql-1.11`,
  scale 75000); do **not** re-run `wl/osm-import` (it would `newset "OSM"`).

#### When told to fire up the new cluster (done on court 2026-10-15)

Historical checklist (for the next Spark / similar host):

1. Confirm idle: no `osm2pgsql` / `benchwarmer` / `repeat-gis`.
2. `sudo apt-get install -y postgresql-18 postgresql-18-postgis-3 postgresql-18-postgis-3-scripts`
3. If `pg_lsclusters` has no 18: `sudo pg_createcluster 18 main --start`
4. Pull pgbent as postgres; `sudo cp ~postgres/pgbent/conf/18/conf.d/* /etc/postgresql/18/main/conf.d/`
5. Trust `pg_hba` from `conf/pg-hba.trusted` / existing 16; restart 18
6. `TESTPORT=<18 port>`, keep `RESULTPORT` on the results major; `util/newgis`; `./newset 'PG18'`

Reference: twilight’s `/etc/apt/sources.list.d/pgdg.list` pins `noble-pgdg main 19`
(with 17/18 lines commented). Court uses the same file shape with `main 18`.

#### Court: `OSMRELPROF` on durable PG18; stretch = PG19 (2026-10-16)

Court’s Linux post-process path is fine (no Darwin/`init_sys_streams` hiccup).
It is the slowest box on this OSM cell, so durable repeats trail the fleet —
good place to shake out relation-phase perf collection.

**Done on court 2026-10-16:** installed `/usr/local/bin/pgbent_perf` + NOPASSWD;
after fast test 17 (`complete`), flipped to durable (`fsync=on`,
`wal_level=replica`), set `OSMRELPROF=1`, restarted `repeat-gis` (same set).
Expect `osm-rel-perf.data` / report / `osm-rel-prof.log` under each new test
dir. If `perf record` fails on Spark (permissions / PMU), fix from that log;
do not block durability collection.

**Court PG19 rc1 set 5** is enough to start: durable **20/21/22**
(8.73–8.78h / 342–353) and fast **23** (8.30h / 361). **2026-10-22 —
set 9 test 145** is the extra durable cell with `OSMRELPROF=1` and the
1h stop (22/23 were unreadable after the 8GB cap). Do not start a
second court OSM while 145 runs. The matching x86 `perf` series is
**twilight at `mem=128G`**, not siren.

### Two majors in parallel (test + results)

This is why the small (**1GB `shared_buffers`**) results clusters hang around
on the **previous major**. **Do not put `results` in a beta instance.** After
a catalog version bump (PG19 rc1 vs beta4 is the example), that datadir can
be unreadable — `pg_upgrade` will not save it, and the history is gone. Keep
`RESULTPORT` on a released major until you choose to migrate. The test cluster
can be thrown away and recreated; the results cluster cannot.

pgbent often keeps **two clusters online** on one host: the **test** major
(OSM / pgbench, fat memory settings) and an older **results** major (just the
`results` database). `config` splits them:

| Knob | Role |
|------|------|
| `TESTPORT` | Active study cluster (`gis`, large `shared_buffers`) |
| `RESULTPORT` | Results DB — usually the previous major; **do not** set this equal to `TESTPORT` while the old cluster still holds history |

Leaving the results major on its old OSM memory tier (e.g. `osm-mem-128` →
48GB) **doubles** the shared-memory bill next to a 48GB test cluster and can
starve the load. After cutover, shrink the results cluster before starting
OSM:

```bash
# on the results major's conf.d (example: court 16/main)
cd /etc/postgresql/<results-major>/main/conf.d
sudo mv osm-mem-128.conf osm-mem-128.off   # or whichever fat tier is active
sudo mv osm-mem-16.off osm-mem-16.conf     # shared_buffers = 1GB
sudo pg_ctlcluster <results-major> main restart
psql -p <RESULTPORT> -c 'SHOW shared_buffers;'   # expect 1GB
```

`osm-mem-16.conf` in `conf/<N>/conf.d` is the intended “results babysitter”
size (1GB). Keep other OSM-oriented GUCs on that cluster harmless; the point
is not to retune results performance — only to stop it gobbling RAM.

Also stop every major that is neither test nor results (`pg_lsclusters` /
`systemctl stop postgresql@…`) so idle clusters are not sitting on memory.
Siren’s pattern: results on 17, test on 19, everything else stopped. Court’s
PG18 cutover (2026-10-15): results on **16:5432 @ 1GB**, test on **18:5433 @
48GB**. Twilight after the 2026-10-22 boot: results **16:5432**, test
**19:5437**, **14/15/17/18** stopped and `start.conf` **manual**.

### Twilight boot + Fury 19 recreate

Twilight keeps many PGDG majors installed. `postgresql.service` starts every
cluster with `start.conf` **auto**, so a reboot brings up 14+16+17+18+19
together (15’s datadir is already gone). **Each boot:** `pg_lsclusters`,
stop every major that is not results or test, and set those
`/etc/postgresql/<N>/main/start.conf` lines to **manual** plus
`systemctl daemon-reload` so the next boot does not repeat the pile-up.
Leave **16/main** (results, port 5432) and **19/main** (test, port 5437)
**auto**. Packages stay installed.

**PG15 logs on boot `/`.** 15’s datadir is gone but
`/var/log/postgresql/postgresql-15-main.log` was **179G** (2023–2025).
Boot `logrotate` (pid 1056, 2026-10-22) copied it to `.log.1` and filled
`/` (0 bytes free). `stop-set` does not kill `wl/select-faces`; kill that
PID too. Truncate 15 logs **as postgres** (`sudo truncate` as gsmith was
denied). Empty `params` (disk-full `pin()` / `mv`) makes later faces
0-TPS — restore params before resuming.

**19 datadir is a symlink** (`/var/lib/postgresql/19/main` →
`/fury1/19/main`). A catalog bump (beta4 → rc1) cannot `pg_upgrade`. Debian
PostgreSQL also does **not** support running `initdb` directly when a catalog
change needs a new data directory. The only supported route is the
`pg_*` wrappers exclusively (`pg_dropcluster`, `pg_createcluster`,
`pg_ctlcluster`). That is why this looks odd: create on the boot-disk
default path with `pg_createcluster`, then rsync/relink onto Fury. Do not
`initdb -D /fury1/19/main`.

1. Save `/etc/postgresql/19` (conf.d, `pg_hba`, port).
2. `pg_ctlcluster 19 main stop`.
3. `mv /fury1/19/main /fury1/19/main.orig` **before** dropcluster follows
   the link (that tree was ~919GB of beta4 `gis`).
4. `rm` the dangling `/var/lib/postgresql/19/main` symlink.
5. `pg_dropcluster 19 main` (warns if the data directory is already gone).
6. `apt-get install` `postgresql-19` **rc1** (and jit / PostGIS).
7. `pg_createcluster 19 main --port 5437 --locale en_US.UTF-8` on the boot
   disk (do not `--start` yet).
8. `rsync -aHAX` that new `main/` to `/fury1/19/main/`.
9. Remove the boot-disk copy, `ln -s /fury1/19/main /var/lib/postgresql/19/main`.
10. Restore saved `conf.d` + `pg_hba.conf`; keep the rc1 `postgresql.conf`.
11. `systemctl start postgresql@19-main`. If the unit fails, start with
    `pg_ctlcluster 19 main start` and read
    `/var/log/postgresql/postgresql-19-main.log`.

Confirm `version()` is 19rc1, `pg_control_system()` catalog **202610061**,
`debug_assertions` off, `fsync` on / `wal_level=replica`, `shared_buffers=48GB`.
Results stay on 16. Fresh cluster has no `pgbench` database — `createdb -p 5437
pgbench` before `wl/select-faces` (benchwarmer’s checkpoint wait connects to
`$TESTDB`). Then `./newset 'PG19 rc1'` and the four-face sweep; `util/newgis`
waits until OSM (Fury TRIM tax).

During OSM validation, a brief `iostat` look confirms writes landed on the
Fury datadir disk (`nvme0n1` = `/fury1`), not the boot SSD (`nvme3n1`).
Nodes/`nodes.db` is `/fury0` (`nvme1n1`); the planet file is `/fury2`
(`nvme2n1`). Wait until the **Way** phase — that is when write volume to
the database shows up. Earlier phases will not prove the symlink.

Migrate results onto the new major only when ready (see **Migrating the
results database** below); until then, `RESULTPORT` stays on the shrunk old
cluster.

### Recorded setup: siren, PostgreSQL 19 (2026-10-13)

Taken from the `gsmith` and `postgres` shell histories. Failed typos are omitted. Older major versions stay installed; this setup does not remove PostgreSQL 18. On this host the benchmark drive is `/sk51` (same disk as the PG18 `main` cluster) and Debian assigned port **5437**. See **Siren hardware** above for 9950X power-off-under-load / possible 9600X rollback after initial PG19 results.

As `gsmith`. The PGDG source line ends in the major version to install:

```bash
sudo mkdir /sk51/19
sudo chown postgres:postgres /sk51/19
# /etc/apt/sources.list.d/pgdg.list:
#   deb http://apt.postgresql.org/pub/repos/apt/ bookworm-pgdg main 19
sudo apt update
sudo apt install postgresql-19 postgresql-19-postgis-3-scripts
```

The data-directory move below is specific to siren's 2TB disk. `conf/19` sets `max_wal_size = 100GB`, and that OSM load plus the planet database barely fits 2TB, so the old PG18 cluster had to be moved off that disk before PG19 could use it. A 4TB host such as twilight does not need that shuffle: leave the previous major installed and put the new cluster on the same drive. There are six test servers, and keeping their `params` identical by hand is the failure this setup is meant to avoid.

As `postgres`. Home is `/var/lib/postgresql`. The package creates the `19/main` cluster; `pg_createcluster` was also run. Move the data directory only while that cluster is stopped (`sudo systemctl stop postgresql@19-main` as `gsmith`).

```bash
cd ~/19
rsync -av --progress main /sk51/19/
mv main main.old
ln -s /sk51/19/main
pg_lsclusters
```

As `postgres`, update the pgbent checkout before copying config. A new major's `conf/<N>` is not on the server until this pull. Twilight already had `conf/19` only because the checkout had been fast-forwarded to `9959630` at 16:24; do not skip the pull on the next host.

```bash
cd ~/pgbent
git stash && git pull && git stash apply
```

As `gsmith`, deploy that config and the local trust rules, then start:

```bash
cd /etc/postgresql/19/main/conf.d
sudo cp ~postgres/pgbent/conf/19/conf.d/* .
cd /etc/postgresql/19/main
sudo vi pg_hba.conf    # trust block from ~postgres/pgbent/conf/pg-hba.trusted
sudo systemctl start postgresql@19-main
```

As `postgres`, point pgbent at the new port and confirm `util/newgis`:

```bash
cd ~/pgbent
# config: TESTPORT=5437
util/newgis            # creates gis; pg_stat_statements, pg_buffercache, postgis, hstore; pgbent_tune
```

Leave only two clusters online: the results database and the active one (see
**Two majors in parallel** — shrink the results major’s `shared_buffers`). On
siren the results database is still the PostgreSQL 17 cluster (port 5433).
Everything else stays installed and is stopped:

```bash
pg_lsclusters
sudo systemctl stop postgresql@15-main
sudo systemctl stop postgresql@16-main
sudo systemctl stop postgresql@18-main
sudo systemctl stop postgresql@18-nocheck
```

That leaves `17/main` and `19/main` online.

As `postgres`, confirm the running server is PostgreSQL 19 and that the 128GB memory tier from `conf/19/conf.d/osm-mem-128.conf` loaded. On siren `psql -p 5437` reported `19beta4 (Debian 19~beta4-1.pgdg12+1)` and:

```sql
SHOW shared_buffers;          -- 48GB
SHOW work_mem;                -- 1GB
SHOW maintenance_work_mem;    -- 8GB
SHOW fsync;                   -- on after the durable switch; currently off on the leftover fast-sync runs
SHOW wal_level;               -- replica after the durable switch; currently minimal
```

Open one baseline set and start a single OSM load. Every server should use the same one-point planet load: `osm2pgsql-1.11`, 5 clients, scale **75000**, one set. Siren was already on 75000. Twilight's first PG19 load (set 118, test 2593) started at scale 60000 because `params` was stale; that run was left alone. Results on siren stay on the PostgreSQL 17 cluster.

```bash
cd ~/pgbent
./newset "PG19 beta4"
nohup ./runset &
util/progress
tail -f results/siren/2974/results.txt
```

`util/progress` on this run showed the load writing `gis` on port 5437 and storing results with `psql -h localhost -U postgres -p 5433 -d results`. The test number was 2974. It also printed `ERROR: extension "pg_buffercache" already exists` because `wl/osm-import` creates that extension again after `util/newgis`; the load continued (node processing in `results.txt`).

`./latest_set` shows only the active set. Mid-run the test row is there and TPS is still blank. On this run that was set 71, `osm2pgsql-1.11`, scale 75000, version 19, test 2974, 5 clients, with empty `tps`, `avg_latency`, `90%<`, and `max_latency`. After the run finishes, a blank TPS means the run failed. That holds for any test, not only OSM.

Finished OSM loads are read in context from the results database. `reports/osm-speed.sql` returns three summaries: one row per test (hours, overall_kips, score_kips), a phase breakdown (polygon/line/point index kips scaled by node_count, plus node, way, relation, score, and index rates), and the tuned settings (buffers, durability, checkpoint and WAL rates). `score_kips` is the OSM scoreboard number: `node_count / (relation_seconds + polygon + line) / 1000`.

```bash
./latest_set
psql -p 5433 -d results -f reports/osm-speed.sql
```

Siren's first PG19 runs (tests 2974, 2975, 3009) finished in **4.17 / 4.13 / 4.03** hours under **fast-sync** (`fsync=off`, `wal_level=minimal`). PG18 set 70 (`New planet 2026-08-13`, 4.45–4.73 hours on the same 850GB planet) is the **durable** reference. Do not treat those gaps as a version comparison.

Aim for **at least three finished runs** on a given config before judging the result range. Siren and twilight were collecting that third (and following) fast-sync pass with `complete` armed so the loop exits after the current load. `conf/19` in git is already durable (`d33ba0a`); after those loads finish, pull, **copy** into `/etc/postgresql/19/main/conf.d` (do not symlink — systemd permissions reject that), confirm `SHOW fsync` / `SHOW wal_level`, and keep running in the **same** set — durable vs fast-sync rows are distinguished by `test_settings`, not by a new batch (see `pg-release-config`).

`pgbent_tune` was already installed on siren. Still unchecked from the prep list above: the `server` table row, `osm2pgsql --version`, and the planet / flat-nodes paths.

## Workloads

| Workload | How to run | `script` in submission |
|----------|------------|------------------------|
| OSM planet load (loop) | `wl/osm-import`, then `nohup util/repeat-gis &` | `osm2pgsql%` |
| OSM one-shot | `util/newgis` (if needed), then `nohup ./runset &` — not `repeat-gis` + `complete` | `osm2pgsql%` |
| ClickBench | `wl/clickbench`, then `wl/clickbench-pair` (or per-phase `./runset`) | `clickbench-load` / `clickbench` |
| ClickBench faces | after load: `wl/clickbench-faces` (`QUERIES` default Hot 4 = Q19/33/34/35; Hot 8 / CPU 8 / Cold 6 / CB16 via `QUERIES=…`; `all` for Q1–43; `benchwarmer 1` per query into current set) | `cb-1` … `cb-43` (`tests/cb-*.sql` gitignored, generated locally) |
| pgbench SELECT grid | `wl/select-grid && ./runset` | `select` |
| pgbench init (build time) | Recorded automatically by `runset` before each scale when `NEWINIT=1` | `:-i%` |
| Single point | `./benchwarmer <clients>` | as configured |

### Adding a custom `BENCHBIN` workload (ClickBench pattern)

Use this shape when the next external kit is **not** pgbench SQL and should
still land in `tests` + `artifacts` like OSM. First example: **ClickBench**
(court set **32** test **331**, PG **19.0**).

1. **License / tree.** Prefer not vendoring upstream shell or SQL into the
   BSD-3-Clause repo when the upstream license fights that (ClickBench is
   **CC BY-NC-SA 4.0**). Pin a commit; `install` fetches SQL into a farm
   directory; keep a local `NOTICE` + `COMMIT`. Dataset download is separate
   (`fetch`). Attribution in docs/`NOTICE`, not a BSD dual-license claim.
2. **Sources layout (V2).** Farm data lives under `~/sources/<workload>/`
   (e.g. `~/sources/clickbench`, `~/sources/osm`). During cutover, keep
   `~/osm` working via symlink (`sources/osm` → old tree) so `rel-1` and
   current `PLANET_FILE` defaults still work.
3. **`util/<name>` helper** with `install` / `fetch` / phase commands. When
   `benchwarmer` invokes it as `BENCHBIN`, first args look like `-f …` —
   ignore pgbench-shaped flags and pick the phase from `SCRIPT` in params.
   Source `../../../config` + `../../../params` from `results/<server>/<test>/`
   (same as `osm-importer`).
4. **Split load vs query into two tests (NEWINIT pattern).** pgbench already
   records init as its own `:-i` row so metview can show the build; do the
   same for external kits:
   - **`clickbench-load`** — recreates `hits` in the existing `TESTDB`,
     COPY + `VACUUM ANALYZE`. The fresh `dropdb`/`createdb` + `CREATE
     EXTENSION` (package smoke, locale pin) is `util/clickbench initdb`, run
     by `wl/clickbench` / `wl/clickbench-pair` **before** `benchwarmer`:
     collectors connect to `TESTDB` at test start and never reconnect, and
     `benchwarmer` stops with an error if `TESTDB` is missing. Emit
     `Load time:` / `Data size:`. Stresses
     `max_parallel_maintenance_workers` (and indexes if using an indexed face).
   - **`clickbench`** — queries only on existing `hits`; emit 43×
     `[t1, t2, t3],`. Stresses `max_parallel_workers_per_gather`.
   - **`cb-N`** — one query as its own tests row. `tests/cb-N.sql` is
     **gitignored** and written by `util/clickbench scripts` from
     `CLICKBENCH_DIR` (do not commit; regenerating would dirty farm trees).
     BENCHBIN runs line N from `queries.sql`. Default one untimed warmup
     then timed tries — hot face ladder / work_mem grids. Driver:
     `wl/clickbench-faces` (`QUERIES` default Hot 4 = Q19/33/34/35; `all`
     for Q1–43; `benchwarmer 1` per query; runs `scripts` first).
   - CLI `run` still does both for smoke; **studies use the split**.
   - Driver: `wl/clickbench` prepares sources + `newset`; `wl/clickbench-pair`
     runs load then query in the same set (like `NEWINIT=1` then SELECT).
5. **`util/results-parse`** (renamed from `pgbench-init-parse`; old name is a
   shim). Path keyed on `script` prefix (`clickbench*`) → JSON
   (`load_time` / `data_size` and/or `queries` + `query_count` +
   `hot_geomean` / `hot_max` / `cb_c8` / `cb_h4` / `cb_h8` / `cb_c6` /
   `cb16_score`). **`tps`:** load = MB/s
   (`data_size`/`load_time`); query = `round(1000 / hot_geomean)` where hot
   is `min(try2,try3)` per query (full suite). Query **`max_latency`** =
   `hot_max` (worst hot time, seconds). **Subset scores** (fixed query IDs,
   not re-thresholded): **`cb_c8`** = Q1/2/3/4/7/8/20/25 (warm CPU);
   **`cb_h4`/`cb_h8`** = Hot 4/8 Memory mark; **`cb_c6`** = Cold 6
   (Q1/2/3/4/7/8); **`cb16_score`** = `1000/geomean` over C8∪H8.
6. **Incomplete-run gate in `benchwarmer`.** `clickbench-load*` needs
   `Load time:`; other `clickbench*` needs a timing-array line. OSM still
   needs `osm2pgsql took … overall`.
7. **Parallel-worker study (first real use of the split).** One named set;
   ladder pool + ops knobs (`max_parallel_workers`,
   `max_parallel_workers_per_gather`, `max_parallel_maintenance_workers`)
   against the conf snippets that currently hard-code **8** without a study.
   Read **load** cells for maintenance parallel; **query** cells for gather.
   Pair with OSM index/overall on the same GUC steps when the matrix is open.
   Keep Study 3 packing / `maintenance_work_mem` fixed while doing this.
8. **Ship via git, then farm pull.** Commit `util/` + `wl/` + parser +
   `benchwarmer` bits on `main`; on the box
   `git stash && git pull && git stash apply`. Resolve `config`/`params`
   conflicts toward the host; **halt if `config` is not restored** (see
   `AGENTS.md` § Farm git sync). Do not leave scp’d one-off copies as the
   source of truth.
9. **Validate.** Confirm `tests.artifacts` keys per phase. Wipe aborted debug
   cells with `./cleanup_singlevalue <test>` (scripts `TRUNCATE timing` first so
   aborted-run latency rows do not block the FK). Court discarded ClickBench tests **329**/**330**; combined-run
   keeper is **331** (pre-split).

When adding the next kit (same pattern): new `util/` + `wl/` + `results-parse`
branch + incomplete marker + sources dir + load/query split when build vs
runtime stress different knobs; reuse collectors/`art-import`.

### Wiping bad tests

Failed pgbench runs leave a lot of junk (`pgbench_log.*`, huge `timing.csv`);
TPS is usually junk too, so they are easy to find. Suspect init rows
(`script` like `:-i%`) can usually be wiped unless this set is a build-time
study — scale 100 SELECT is not reviewing build time.

```bash
./cleanup_singlevalue <test>
./webreport          # always, so index.htm and charts drop the gone rows
```

`./stop-set cleanup` wipes only the unfinished latest test; still run
`./webreport` after.

`wl/osm-import` writes the standard `params` for this loop, including `RECOVERY=3600`. Run it, then edit those parameters if this host needs a change. `repeat-gis` does not invent that file. `wl/osm-import` also calls `./newset "OSM"`; if this host is already on the right batch (e.g. `PG19 beta4`), run `./newset` again only when that batch boundary is wrong — not for each GUC tweak.

**One-shot vs loop.** For a single OSM (or other) cell, use `./runset`
directly — do not start `repeat-gis` and then try to arm `complete`.
`repeat-gis` clears `complete` at start and is for multi-run collection.
Greg’s usual one-cell path: set GUCs / `params`, `util/newgis` if the DB
needs a fresh `gis`, then `nohup ./runset &` (or `setsid nohup ./runset`).

OSM loop control (`repeat-gis` only):

```bash
watch util/progress   # live dashboard: disk use, DB/WAL size, tail of current results.txt and logs/pgbent.log
# All background work appends to the one checkout log (gitignored), never /tmp — see AGENTS.md § Conventions.
#   mkdir -p logs && nohup ./runset >> logs/pgbent.log 2>&1 &
util/progress f       # same snapshot, then tail -f results.txt (OSM loader)
touch complete        # (in STATEDIR) stop after the current run finishes
./stop-set            # kill the loop / workload / collectors now
./stop-set cleanup    # same, and wipe the unfinished latest test
```

`watch util/progress` follows `repeat-gis` through its transitions: newgis, recovery sleep, and the next `runset`. It always shows the latest set's newest test, so one dashboard can stay open for the whole loop. This was verified on siren. On macOS, `watch` comes from Homebrew (`brew install watch`).

- A planet load takes roughly 3–5 hours on desktop hardware. `wl/osm-import` sets `RECOVERY=3600` as an **informed** hour of cooldown (disk cache **and** thermal: 240mm AIO / room heat dump). On siren’s 9950X that hour is why a crash can be followed by a live `k10temp` look; it is not a guess that the box will stay up.
- `util/newgis` recreates `gis` with extensions and runs `pgbent_tune`. If it fails, `repeat-gis` stops and removes the pid files. A failed `dropdb` means connections are still open — usually **zombie `timed-os-stats` collectors** left from a crashed OSM/`benchwarmer` (they keep a `psql` session on `gis` via `util/metric-query.sql`). Clear them, then retry:

```bash
# as postgres, from ~/pgbent
./stop-set            # loop + osm2pgsql/pgbench + timed-os-stats (+ gis backends)
# ./stop-set cleanup  # also wipe the aborted test row
util/newgis
```

Confirm `pgrep` shows no collectors and `pg_stat_activity` has no `gis` rows before `dropdb`. `pgbent_tune` at the end of `newgis` may sit in `fstrim -av` for a long time on multi-TB hosts; `gis` is already usable once extensions are created. Twilight 2026-10-15 after test 2599: idle metric `psql` from 08:00 blocked `newgis` until collectors were killed.

**Twilight Fury TRIM (open question).** On twilight’s **4TB Fury** NVMe mounts
(`fury0`/`fury1`/`fury2`), `fstrim -av` from `pgbent_tune` routinely takes a
**very** long time (tens of minutes; seen trimming ~1.9 TiB reported on a Fury
volume). Greg has a personal note to dig into **why** (discard behavior, mount
options, firmware, whether weekly fstrim + per-`newgis` trim is redundant, etc.).
**Get to the bottom of that before launching the big PG19 GUC exploration
matrix on twilight** — otherwise every `newgis` between corners burns a long
TRIM tax. Until resolved: expect the wait, do not treat a stuck-looking
`pgbent_tune` as a hung newgis if `gis` already answers, and prefer not to
stack back-to-back newgis cycles when debugging TRIM itself.
- After each `runset`, `repeat-gis` reads the latest test's `tps`. A blank or zero TPS means the run failed, often because the disk filled, and the loop stops instead of starting another load.
- Configured `max_wal_size` is 100GB. That plus the planet database barely fits a 2TB drive, so a 2TB host has to move the previous major's cluster off that disk first. 256GB `max_wal_size` will not fit on 2TB. A 4TB host does not need that disk shuffle.
- A crashed run can leave orphaned OS stats collectors (`timed-os-stats`, iostat, vmstat). Check `ps` before restarting.
- After a datadir move or catalog recreate, a brief live `iostat` check during
  OSM validation: wait for the **Way** phase before judging write volume to
  the database disk. Nodes and planet-file reads will not show that.

## Before starting a test: look for large disk users

Do this on the host before every `./runset`, `./wl/*`, or `./benchwarmer`:

```bash
df -h /                                   # data disk headroom
pg_lsclusters
for p in <RESULTPORT> <TESTPORT>; do
  psql -p $p -d postgres -Atc "SELECT datname, pg_size_pretty(pg_database_size(datname)) FROM pg_database WHERE datname NOT LIKE 'template%' ORDER BY pg_database_size(datname) DESC"
done
```

- **Leftovers from a test you ran earlier** (a finished or failed `cbc`, `clickbench`, `gis` / OSM load, or `pgbench` database) get dropped **before** the next test starts, unless the user says a repeat still needs them. Typical runs are cleaned out before beginning another; only the database the next test will rebuild or reuse stays.
- **Why it matters, and when it doesn't.** Junk on the SSD changes its fill state, which skews performance numbers: a result taken on a full or dirty drive has to be re-run before it is published or ranked. Runs whose purpose is auditing Postgres counters against measured I/O (the court PG18 CBC / ClickBench accounting recheck) don't care: the accounting holds on any drive state, so leftovers there are fine to leave until the user wants them gone. Flag it, don't block on it.
- **Do not drop databases from workload scripts automatically.** CBC databases in particular stay until the user says the repeats are done; ask when unsure whose a database is.
- **Anything but `results` on the results cluster is a misplaced leftover** (that cluster is for `results` only, at 1GB `shared_buffers`). Drop it, after confirming no test is using it.
- **Never drop while a test is running.** Unlinking hundreds of GB lands writeback, metadata, and discard traffic in the test window and spoils the I/O accounting. Drop between tests, then wait for the drive to go idle.
- Also look outside the databases: old `nohup.out` / `logs/`, stale `pgsql_tmp`, and orphaned datadirs of stopped majors.
- **Check the live PG parameters, then the log.** After the disk check, confirm the running servers reflect what the test is meant to measure: `SHOW` the study knobs on `TESTPORT` (`shared_buffers`, `work_mem`, `maintenance_work_mem`, `max_wal_size`, `fsync` / `wal_level`, whatever the study varies) and `SHOW shared_buffers` = `1GB` on `RESULTPORT`. `SHOW jit` must be `off` on every online cluster; `benchwarmer` refuses the test via `util/require-jit-off` if it is not. Every farm run collects Query Log from `farm.conf`: `SHOW logging_collector` = `on`, `SHOW log_destination` includes `jsonlog`, and `pg_current_logfile('jsonlog')` is non-null. `log_min_duration_statement` is the only logging knob that changes by workload: deployed `zz-log-duration.conf` is overwritten per test set (pgbench SELECT `5min`, CBC and ClickBench `0`, OSM `10ms`). `logging_collector` needs a restart. Then check `ls -lh logs/pgbent.log`; over 10GB, do a single previous-run rotation: remove any old `logs/pgbent.log.1` or `logs/pgbent.log.1.gz`, move `pgbent.log` to `pgbent.log.1`, `gzip` it. This is the window to do it: no test is running and the next one is being prepared (a running `nohup` would keep writing to the renamed file). Only one previous log is kept.

## Validate each finished run

```sql
SELECT t.server, t.test, s.set, s.info, t.script, t.server_version, t.end_time - t.start_time AS elapsed
FROM tests t JOIN testset s ON s.server = t.server AND s.set = t.set
WHERE t.server = '<host>' ORDER BY t.test DESC LIMIT 5;
```

```
- [ ] ./latest_set shows a TPS once the run has finished. Blank TPS after the run ends means it failed
- [ ] Run is in the intended study set (info = study description)
- [ ] server_version shows PostgreSQL <N>.x
- [ ] test_settings shows the study variable at the intended value
- [ ] test_metrics_data rows exist (power rows too if SUDODATA=1; `Tctl_temp1_input` on AMD hosts with k10temp)
- [ ] Run appears in submission; OSM studies need non-null max_write_mbps
- [ ] OSM after a disk move / catalog recreate: live `iostat` in the **Way** phase shows writes on the database disk
- [ ] Spot-check graphs: python3 metview.py <server> <test>
```

## Ship results for assembly

On each benchmark machine, whenever it has new results:

```bash
./upload    # data-only pg_dump of the results DB + results/<server>/ → <server>-<timestamp>.tar.gz → rsync to $ARCHIVE:results/
```

On the assembly machine:

```bash
./download  # rsync all archives into archive/, import only those newer than the last download
```

For each new archive, `download` takes the server name from the filename up
to the first `-`. It runs `./wipe_server <server>`, unpacks into `results/`, and loads
`<server>/<server>-results.sql`. Consequences:

- **An upload is a full replacement** of that server's data centrally: tests, testset,
  settings, metrics, and the `server` row. Make corrections (testset `info`, `category`,
  the `server` row) **on the source machine**, then re-upload. Edits made only in the
  central DB are lost on that server's next import.
- **`SERVERNAME` must not contain `-`**, or the import wipes and loads under a truncated name.
- When one server has several new archives, every one is imported and the last one processed wins.
  Upload once per batch of work, or confirm the newest archive was loaded.
- `./submit` is separate. It exports a server's `submission` view as CSV for outside
  sharing and is not part of assembly.
- **No `submission` structure on a test server at upload time.** Greg sometimes
  builds `submission` / `submission_author` / `write_internals` on a node to
  try reports. That is local testing only — drop those objects **before** the
  next `./upload` (`submission`, `submission_author`, and any
  `write_internals` view). Upload/download are not designed to ship submission
  rows from the node; if they are present the dump/import fails. Do **not**
  add a script guard: the failure is the signal to clean the server (it was
  about to export bad data).
- Every successful `./upload` leaves a durable copy: locally under `results/<server>/`
  (including `<server>-results.sql`) and as a timestamped tar.gz on `$ARCHIVE`.
  `./download` also keeps those tar.gz files under `archive/` on the assembly machine.

### Disk history correction (2026-12-20)

The `server_disk` / `db_disks` audit was applied on the analysis DB first, but
an upload replaces that server's data centrally, so every node needs its own
share before its next `./upload` or the next import undoes the fix. Order on
each node, from the checkout root:

1. Farm git sync (stash → `git pull --ff-only` → pop; verify `config` delta).
2. Schema: run only the 2026-12 `prequel.sql` statements
   (`ALTER TABLE test_bgwriter ADD COLUMN IF NOT EXISTS buffers_extend bigint;`
   `ALTER TABLE tests ADD COLUMN IF NOT EXISTS db_disks text;`) via `$RESULTPSQL`.
3. Node-specific metric imports first (twilight only): `./metrics2csv <test> twilight`
   **one test at a time** for the list in `docs/plans/documentation.md`
   (never `recurse`).
4. `regress/db-disks-backfill.sql` — explicit stripes plus the per-set
   busiest-device baseline (one full scan of `test_metrics_data`).
5. Per-host `server_disk` fix, then per-test `db_disks` from mounts:

   | Node | `server_disk` script | `db-disks-from-mounts.py` |
   |------|----------------------|---------------------------|
   | siren | `regress/siren-disk-backfill.sql` | `--server siren` |
   | twilight | `regress/twilight-disk-backfill.sql` | `--server twilight` |
   | abbey, court, super, decade | — (step 4 covers abbey 40/41) | — |
   | rising (offline) | analysis DB after re-import: `rising-cpu-backfill.sql`, `rising-mem-backfill.sql`, `rising-disk-backfill.sql` | `--server rising` |
   | friday (retired) | analysis DB after re-import: `friday-disk-backfill.sql` | — (no mount tables) |

   ```bash
   source ./config
   export RESULTPSQL="psql -h $RESULTHOST -U $RESULTUSER -p $RESULTPORT -d $RESULTDB"
   $RESULTPSQL -f regress/siren-disk-backfill.sql
   python3 regress/db-disks-from-mounts.py --server siren | $RESULTPSQL
   python3 regress/db-disks-from-mounts.py --server siren --check   # 0 to change
   ```
6. Verify against the audited answer before uploading:
   `python3 regress/disk-check.py --server <node>` compares every test's
   `server_disk` / `db_disks` with `regress/disk-expected/<node>.csv` (exported
   from the analysis DB after the audit). It must report 0 mismatches and 0
   missing; tests newer than the manifest are counted but unchecked (benchwarmer
   stamped those; abbey 40/41 come from step 4). Stop and investigate any
   mismatch — don't upload over it.
7. Greg runs `./upload` (agents never run it). From that dump on, the server's
   central data is clean. On the analysis DB, after `./download`: re-apply
   `reports/write_internals.sql`, then rebuild `reports/submission.sql`.

## Migrating the results database across a major upgrade

When the host that holds the **results** database moves to a new PostgreSQL major
(Homebrew single-cluster Macs like abbey, or a dedicated results cluster on Linux),
preserve history **before** the old major goes away:

```
- [ ] On the old major, still running: `./upload`
      Confirms `results/<server>/<server>-results.sql` exists and a fresh
      `<server>-<timestamp>.tar.gz` is on `$ARCHIVE`.
- [ ] Install/start the new major. Create an empty results DB
      (`createdb results && psql -f init/resultdb.sql -d results`, or the host's usual bootstrap).
- [ ] Point `./config` (RESULT* / TEST*) at the new cluster/port.
- [ ] Reload history, pick one:
      - Local: `psql -d results -f results/<server>/<server>-results.sql`
      - Via archive: `./download` on a machine that imports that server's newest tar.gz
        (`wipe_server` + unpack + load, same as assembly).
- [ ] `./newset` with no args — prior sets must list. Errors for objects not in
      `init/resultdb.sql` (e.g. `submission*`) are harmless if core tables loaded.
- [ ] `./newset "…"` for the new major's study, then continue runs as usual.
```

Do not open the new major's study set until the reload check passes. Abbey's
Homebrew PG17→18 move (2026-10-14) is the reference for this path.

## Recording findings

Regressions and crashes found during a study are a deliverable. PG18 testing
found an 18.0 `maintenance_work_mem` crash. When something breaks:

1. Reproduce it on a second run, ideally on a second machine.
2. Record the server, test number, version, and the study variable's value from `test_settings`.
3. A finding may itself open a new study. Flag it with its own `newset`.
4. Work around it in `conf/<N>` with the issue cited in the commit message (`pg-release-config`).

**Bug vs environment.** Separating a real Postgres/osm2pgsql defect from a lab
glitch is hard and expensive. Prefer a second host and a stock-stable config
before treating a crash as upstream news. Hardware ghosts look like software
until they do not — same class as siren’s 9950X hard power-off (2026-10-15
and **again 2026-10-16**) and twilight’s past 14900K instability. Thermal
problems **start by looking like the machine went down**, not like a tidy
package-power cliff. On siren that is a **board trip near 90°C Tctl**
(k10temp now on the trace), not CPU throttle. Document suspected environment factors next to the
finding; do not open a community bug (or publish a “Postgres regression”)
on a single flaky box without that check.

Examples that burned real calendar time / reputation:

- **Overclock** — publicly spent a **month** chasing a “crash bug” that was a
  motherboard overclock of a few percent; survived weeks of light testing,
  lethal under the real load.
- **Early Intel SSD** — device bug set **maximum queue depth to 0**; published
  numbers based on that setup later needed an **official retraction apology**.
- **AIO fan** — failed in public on early pgbent; **TPS moved first**, then the
  hardware story. Same pattern as `super` (2× EPYC 7702): 960-client sockets
  SELECT on a **24.04** kernel (~1.53M TPS) could not be matched on **26.04**
  (big drop), then the server died — suspect slow thermal, not a kernel
  verdict, until a second 2S reproduces. That line of work published as
  [PostgreSQL 13 Benchmark: Memory Speed vs. TPS](https://www.crunchydata.com/blog/postgresql-13-benchmark-memory-speed-vs.-tps)
  (also covers the overclocking/holiday-crash saga: a few percent CPU
  overheat flipping a bit, chased as a once-per-day PG crash).

Storage firmware, queue depth, thermal limits, and “it passed a few weeks of
basic soak” are not proof the platform is innocent.
