---
layout: home
title: pgbench SELECT leaderboard cells
permalink: /plans/pgbench-select/
parent: Development plans
nav_order: 6
---

# pgbench SELECT leaderboard cells

Near-term study so `/leaderboards/` can show Phoronix-comparable SELECT **plus package power**. Not a live dashboard; refresh the static page when cells land. Do not treat this as an open submission program.

## Goal

Match [OpenBenchmarking.org pts/pgbench](https://openbenchmarking.org/test/pts/pgbench) closely enough to **claim comparability** and **link them** for TPS outside this lab. What this farm adds is **package power** and **transactions per joule** on the same row — energy efficiency as the virtuous side of better performance. Postgres developers care whether a code change moves those up or down. This lab is the public instrumentation; hyperscalers who host PG surely have their own.

Public ranking: [Leaderboards]({{ '/leaderboards/' | relative_url }}). The Phoronix-shaped cell is **localhost TCP prepared**. Keep running **all four faces** (sockets vs localhost TCP, simple vs prepared): that is the PG18 connection study, swept for code exercise so a method change cannot hide. Sockets-versus-TCP is not a third ranking forever, but it stays on the graph. Phoronix switched to `-M prepared` a few years ago (PTS pgbench 1.13) and kind of reset that public history; numbers went up, few noticed.

## Phoronix-shaped cell

| Knob | Value | Notes |
|------|--------|--------|
| Workload | `wl/select-faces` / `SCRIPT=select` | Four faces in one driver. `wl/select-grid` still writes a single-face params file. |
| Protocol | `PREPARED=1` (`-M prepared`) | PTS since pgbench 1.13; that switch reset public history. Still sweep simple too. |
| Runtime | `RUNTIME=90` | PTS `-T` 90 |
| Scale | 100 | Their advertised default; ~1.6GB |
| Repeats | `SETTIMES=2` | These CPU runs are tight; a third only if the two diverge. |
| Clients | **1** and full `SETCLIENTS` | Old single-core / multi-core pair |
| Power | `SUDODATA=1`, working `pgbent_powermon` | **Sockets cells only** for the watts ranking — one package, clients+server on the same box, complete accounting. Do not try to sum client and server RAPL across machines (enterprise metering; out of scope). |

Siren 2026-10-18: one batch **`pgbench SELECT`**, both sockets and IP in that set. `tests.conn_method` is saved on every row (`sockets prepared` / `host prepared` with `PREPARED=1`); reports split on `conn`, not on a second `newset`. Flip `SOCKETS` between `runset` passes. Localhost TCP is the on-box mapping study, not a remote DC client.

## Two board faces

**Sockets** — `SOCKETS=1` (no `-h`). Unix domain, clients on the server. Siren **9950X** max is **32 clients**: **2,011,141** then **2,016,484 TPS** (PG18, 90s) once the rear ST120 was in — the missing vent had been leaving that performance on the table. That is still the internals/on-box cell, not how Phoronix’s multi-million DC numbers are made. **TPS vs watts lives here** because one `powermon` sees the whole load.

**Networked** — remote (or LAN) TCP client, server not running pgbench. **The millions on OpenBenchmarking come from this face** once the link is in the DC class (**above ~10Gb/s**): a dedicated client can push the server harder than co-located sockets, because the server is not also burning cores on pgbench workers.

PTS `clients` options are **1, 50, 100, 250, 500, 800, 1000, 5000**. The OpenBenchmarking default widget is often scale 100 / **800** clients / read-only (they chart latency there). The multi-million TPS placeholders in `PGQuickTest-Prepared.csv` are **not** that 800/1000 cell — they are **16–128 clients** (about core count on those SKUs) and `Jobs=4`.

**Sockets ceiling on this lab’s 2S (`super`, 2× EPYC 7702), from logs — not a Phoronix row:**

```text
pgbench -S -T 10 -c 960 -j 128 -M prepared pgbench
# PG 17.9, scale 100, unix/on-box
# Ubuntu **24.04** kernel (this is the number to quote)
# 14.7M xacts in 10s → tps = 1,533,003 (without initial connection time)
# initial connection time = 538 ms
```

At **960 clients / 128 jobs**, sockets looked **capped below what the hardware should do**. That is the on-box client tax (pgbench workers on the server), which is why a dedicated networked client on a >10Gb link is the interesting next step. 10s probe, not the 90s board cell.

**`super` platform / silent power-off (open).** Supermicro **H12DSI-N6**, 2× EPYC 7702 / 256 threads / ~504 GB, **low-noise** cooling (not a typical dense rack airflow story). Personal notes (`~/personal/notes/Supermicro 256 Thread Server.md`): as delivered it **seemed** stable on the pre-26.04 OS, but those early 960c probes were **scale 100** (~1.5 GB) — too small to stress a 504 GB / 256-thread box. After **Ubuntu 26.04** the same client shape used **scale 1000** and looked slower (**~1.06M** vs **~1.53M** TPS) then hit silent hard power-offs (last journaled boot **2026-05-14…16**). Confirmed 2026-12-11: same-day **scale 100** re-probe on 26.04 hit **~1.48M** TPS, then **~1.49M** after `pgbent_tune` (960c/128j prepared) — call the old **~1.53M** ceiling restored. The jump to **scale 1000** was intentional (keep scale ≳ clients so row locks are not the bottleneck at 960c). **Do not treat “broke after OS upgrade” as a kernel/TPS story.**

**Cooling root cause (closed 2026-12-12):** BMC was already **Full Speed**; FAN4/FAN6 Critical at ~280/420 RPM were **loose Arctic splitter/adapter seats** (intermittent with rack on/off moves, including a no-boot short). Reseat restored FAN4/FAN6 to the ~2.1–2.4k band with FAN2/3/5. Under peak `constant` load IPMI shows CPU temps **~43 / 39 °C** — not the ~80 °C squeal class. Fan modes live in the **IPMI web UI**, not AMI BIOS ([MNL-2363](https://www.supermicro.com/manuals/motherboard/EPYC7000/MNL-2363.pdf)); dedicated IPMI LAN for the web console. Method write-up: [PostgreSQL 13 Benchmark: Memory Speed vs. TPS](https://www.crunchydata.com/blog/postgresql-13-benchmark-memory-speed-vs.-tps).

**Back on the farm:** Ubuntu **26.04**, agent SSH, `SUDODATA=1`, `nofile` **65536** (pgbench >1000 clients). Active NIC **tg3** `eno2` (`eno1` flaky).

**Prepared SELECT sockets sweep (2026-12-12, scale 100, desktop probe — not a leaderboard cell):** `pgbench -n -S -T 10 -c … -j … -M prepared pgbench`. Early ridge ~**1.45M** @ 1024c (`MAX_WORKERS=64`). Formal four-face set **2** (**2026-12-13**, `SKIPLATENCY=1`, `SETTIMES=1`, pgsysinfo clients through **1024**, scale 100, 90s): peaks all at **1024** clients — **sockets prepared 1,666,417** (new host best), host prepared **1,474,730**, sockets simple **1,299,251**, host simple **1,129,367**. Still trails siren’s ~2.1M desktop prepared peak. **IPMI fan collector** parked while fans stay boring under Full Speed.

### NUMA SELECT probe (2026-12-13) — first signal

Topology: **2 nodes**, 64c/128t each, ~258 GiB/node, distance 10/32. Desktop-trained ridge params: sockets prepared, **`-j 64`**, scale 100.

Same-day **T=60** sockets prepared (not a results-DB set; log `logs/super-numa-select-probe.log`):

| bind | 256c | 512c |
|------|-----:|-----:|
| unbound (systemd) | **1,331,162** | **1,539,900** |
| node0 `cpunodebind=0` + `membind=0` (PG via `pg_ctl` + pgbench) | **1,540,354** | **1,590,633** |

Node lock helped most at **256** (~**+16%**); at **512** only ~**+3%** — already near the unbound plateau. Node0@256 ≈ unbound@512. CPU mask was node0-only (`0-63,128-191`); `Mems_allowed_list` still showed `0-1` after `pg_ctl` (numastat ~99% node0 private) — next pass should exec the postmaster under `numactl` directly if tightening membind. Optional later: 1024c on one node, node1 repeat. Not blocking ClickBench.

**Interleave of `shared_buffers` is a different question — and scale 100 / 8GB is a bad cell for it.** Working set ~1.5GB fits easily in the pool and in one node’s DRAM; after restart only ~0.5GB was faulted and almost all on node 0. The node0 win above is **CPU co-location**, not buffer-pool policy. A real interleave probe needs large `shared_buffers` (tens of GB), a scale that fills most of it, and backends free on **both** sockets — compare start under `numactl --interleave=all` vs first-touch vs node-bind. Do not conflate that with the one-node pin.

### Next on `super` (queued — do not start yet)

Four-face SELECT set **2** and ClickBench set **3** are in. **OSM dropped for now** — boot ~1 TB; planet needs spare disk first.

**Extreme `shared_buffers` (wanted).** ~504 GB RAM is the first farm box large enough to **observe** pool sizes that cloud/desktop instances never provisioned for this lab. Queued study (not started): ladder **very large** `shared_buffers` (beyond the current **192 GB** `osm-mem-512` face — toward hundreds of GB / most of DRAM) on SELECT and/or ClickBench Hot faces; watch startup fault-in, NUMA first-touch vs interleave, TPS vs `Busy%`/package watts, and whether the working set ever escapes the pool the way smaller boxes force. This is **why `super` exists** for the memory story — not a densify of the 8 GB SELECT cell. Pair with the interleave note above when the pool is big enough that placement can matter.

Unthrottled networked cells on the leaderboard for **TPS**, not for a combined power score. Localhost TCP is **not** a substitute for a remote client or for the Mbps sweep.

## Today: on-box UNIX vs TCP (overhead only)

Siren `pgbench SELECT`: **unix sockets vs localhost TCP**, same box, same grid, no other change. That is the protocol overhead, not a network client. Flip `SOCKETS` between `runset` passes; `conn_method` splits the rows. Halt each face after **two** `SETTIMES` passes — do not grind a third unless they split.

**Siren set 106 sockets prepared (scale 100, 90s), 2026-10-19.** Peak still **32 clients**. PG18: **2,011,141** / **2,016,484**. An early mixed `latest_set` also had 19beta4 **host prepared** **1,501,101** / **1,500,302** (~25% down) — test-method error, not debug assertions. Not worth chasing; cover the whole connection grid once the RC is ready. Fair version-only: 19rc1 sockets prepared **2.06M** vs 18 **2.01M**; 19rc1 host prepared **1.52M** vs 19beta4 **1.50M**. Scale 100 is ~1.6GB in RAM; a disk swap between pins does not matter. See [Comparing versions]({{ '/workloads/select/#comparing-versions' | relative_url }}). **2026-10-20 — 19rc1 validated** (took the top leaderboard spots, tiny delta over 18; easier than tracking medians) across three Linux platforms and a Mac. Siren OSM import on 19rc1 is done. The siren `pgbench SELECT` set is the **starter leaderboard** (`conn_method` faces).

## Siren 9950X retirement (full data)

Retire **9950X + SK51** with a complete pack before the chip comes out. Twilight already **leads relations/s** (4590 vs 4529); this OSM is the 9950X archive and a second rc1 pass, not a bid for the relations crown. Court is the slow `OSMRELPROF` peer after SELECT set 6 finishes — do not start another Spark planet load while that grid is in flight.

Hands-on on siren (no agent SSH):

1. Put **PG19 rc1** back on **SK51** if it is not already there (catalog **20261006**, `debug_assertions` off).
2. **Empty `;`** (`wl/empty-grid`, `SCRIPT=nothing`) on the existing scale-100 database (`SKIPINIT=1`). Same cell as SELECT: 90s, `SETTIMES=2`, clients `1 2 4 8 16 32 64`. **Sockets simple and prepared finished** (set 107): 1 client **281,019** / **280,201**; peak **4.05M** simple / **3.81M** prepared at 32 (re-run 3254 / 3251 after the 31GB fill). 64-client prepared **3252** is 3.65M TPS, avg 7 μs, P90 0 (OFFSET died), max **1.45 s** — real repeating stalls on the per-row plot, not a test artifact. That's why every `pgbench -l` row is copied. Sockets `constant` both faces: simple 1-client **179,635** (5.6 μs), peak **2.48M** at 32, 1.79M at 64; prepared 1-client **212,745** (4.7 μs), peak **2.96M** at 32, 2.24M at 64. Execute `SELECT 1` +1.1 μs, plan it +0.9 μs, lookup +2.9 μs. Then the TCP faces if the box is staying up. Then OSM.
3. **OSM 19rc1 durable 4.49h** (same as beta4). Low-durability pass in flight (aim ~4h). Then power down.
4. Swap to **9600X**.

Keep `nothing` off the SELECT ranking graph. Breaking latency into components (`;` / `SELECT 1` / lookup / planning / TCP) is a long-term goal; collect all of it now that the ingest fits. Accurate power on all platforms was the blocker — the question was how many watts `nothing` burns. The 1-client split lives on [1-client latency pieces]({{ '/workloads/select/#1-client-latency-pieces' | relative_url }}).

## Later: true remote TCP on the new 2S

This is what the **new 2-socket system** is for. A dedicated client should drive a **128-client** load as high as the network will allow (server not running pgbench workers). Separate test — do not fold it into today's on-box pair. The old `super` 960-client sockets ceiling vs >10Gb networked story stays parked until that iron (or this new 2S) is actually the client/server pair.

## Rate sweep (not a ranking)

Same pair and labels as [OSM Network]({{ '/results-summary/pg18/osm-network/' | relative_url }}): **9950X client → 13600K server** (siren → twilight). `conn` in `{100, 1000, 2500, 5000, 10000}` vs host-local.

Cable the pair once. Control rates with **`tc`** (TBF/HTB/CAKE) on the path packets take—not `ethtool` autoneg, not switch port swaps. Record the qdisc in `testset.info`. 9950X is the louder client; 13600K is the quieter server. Do not reverse without a footnote.

## Machines

| Box | Role |
|-----|------|
| twilight (13600K) | Fast looper; SELECT grid; 13600K end of the network pair |
| siren (9950X) | Greg-only / no agent SSH (fragile chassis, hands-on recovery). Rear ST120 is in; OSM probe **finished 4.07h** (2026-10-18; replacement for the wiped cell). Set **106** sockets prepared: PG18 max at **32 clients** **2,011,141** / **2,016,484**. Early 19beta4 **1.50M** cells in that `latest_set` were **host prepared** (method error, not asserts). **19rc1** covered the whole connection grid; sockets prepared **2.06M**. Halt after two; **`SETTIMES=2`**. **19rc1 is the validated pin** (took the top leaderboard spots, tiny delta over 18). Siren OSM import finished 2026-10-20. The SELECT set is the starter leaderboard (`conn_method` faces). **Retirement pack before 9600X:** empty `;` + `constant` + nothing 32/64 re-run (latency + watts, both configs) + one 4h OSM with `OSMRELPROF=1` (also re-tests rc1). Twilight already leads relations/s. Rear ST120 works hard by the end of each 90s and harder still importing `pgbench -l` latency at this TPS. Prepared, 90s, scale 100, 1-client + full clients, package power; `PREPARED=1` in params, `SUDODATA=1` already in `config`. True remote TCP at 128 clients waits on the **new 2S**. OSM comparison charts are waiting on **9600X** to fill the gap between high-power x86 and ARM; OSM barely moved 9600X→9950X. Greg is looking for the chip. Also 9950X client for the `tc` sweep; data via `download`. |
| abbey | M-series watts; Greg workstation, not public Mac QA. **No PG19 during RC** (brew after GA). Four-face SELECT + `nothing`/`constant` on **PG18**. Collector Python is `.venv` (`./util/setup-python`), not brew `python3`. Wait out Spotlight/`mds*` and end-of-recovery after reboot. |
| court (Spark) | Slowest ARM / Spark appliance. OSM PG19 set 5 is enough; do not start another planet load. Set 7 four-face SELECT is in (tests 33–88). **Set 8 done** (tests 89–144): sockets `;` / `SELECT 1`, 1-client **100,843** / **94,911** nothing and **70,185** / **83,630** constant. |
| rising (5950X) | Will not start (2026-10-22). SSD after a long power-down vs BIOS; Greg has not sorted which. Do not mix 2022 TPS into the siren 19rc1 table. |

Do **not** wait on `super` / 2× EPYC 7702 (down) or the planned 14900KS chassis to ship the desktop sockets/networked board and the siren→twilight `tc` sweep. `super` is the box for the **960-client sockets ceiling vs >10Gb networked** follow-up; keep that cell parked until it powers on. Archive `PGQuickTest-Prepared.csv` Phoronix Multi-only rows are **placeholders** (`Jobs=4`, `Single=0`); new cells must not look measured the same way unless they are.

## Public trail (pgbench → OSM)

The switch of gears is already public on [Greg Smith’s Crunchy blog index](https://www.crunchydata.com/blog/author/greg-smith): pgbench grids until they could **saturate SSD** ([PG13, 1.6GB/s random reads](https://www.crunchydata.com/blog/postgresql-13-upgrade-and-performance-check-on-ubuntu-debian)), memory-speed vs TPS and the overclocking saga ([same series](https://www.crunchydata.com/blog/postgresql-13-benchmark-memory-speed-vs.-tps)), then [CBC]({{ '/workloads/cbc/' | relative_url }}) on that same class of iron (5950X storage proof), then OSM as the bulk-write / checkpoint stress ([Loading the World](https://www.crunchydata.com/blog/loading-the-world-openstreetmap-import-in-under-4-hours)). SELECT on this leaderboard is the Phoronix-shaped remnant of that first era, with watts; OSM is what you run when pgbench cannot fill the drive.

## Publication

- **Starter board:** siren PG19 rc1 `pgbench SELECT` set — TPS and txn/J graphs plus the 1/32 table of `conn_method` faces on `/leaderboards/select-performance-power/` (`reports/select-leaderboard.py --from-db`). Cross-major sockets-prepared trend stays on `/leaderboards/`. Later: more machines.
- Study batch can be one `newset` (siren: `pgbench SELECT`); faces are `conn_method`, not separate batches.
- Scatter like OSM power: TPS vs max package W on **sockets** cells, two markers per CPU (1 client / full).
- `/leaderboards/` SELECT section + versioned snapshot tables. Streamlit stays a local grid, not the hosted site.

## Out of scope

- Cloning ClickBench UI or a Phoronix Test Suite profile.
- Open dump intake on the leaderboards page.
- Campaign names for talks (keep those off this repo).
