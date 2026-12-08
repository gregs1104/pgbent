---
layout: home
title: Optimizing Seq Scan Reads — Linux
permalink: /plans/seq-scan-reads/
parent: Development plans
nav_order: 8
---

# Optimizing Seq Scan Reads — Linux

Living study plan for mapping **sequential-read peaks** on Linux storage. Documentation backlog entry: [documentation.md](documentation.md) § Tuning studies. Parameter-space method: [documentation.md](documentation.md) § Benchmark parameter space.

## Goal

Find how fast PostgreSQL can drive sequential heap reads on a given host, and which knobs on the batch / locality / worker faces move that peak. Publish a measured Linux write-up once twilight (x86) and court (arm64) are mapped; Darwin comes after Linux is understood.

## Hosts so far

| Host | CPU | Notes |
|------|-----|--------|
| **twilight** | x86 (13600K) | First CBC calibration host; Fury G5 array (expander card; fury1 suspect). Abbreviated Court-transfer set **165** done (same shape; gather 16 overshoots on 14 cores). |
| **court** | arm64 (DGX Spark / GB10) | Second Linux host; popular off-the-shelf box. Reference CBC + read-ahead + worker/gather exploration; peak ~11.3 GB/s (~80% of ~14 theoretical). |
| **siren** | x86 (9600X; 9950X later) | Hands-on review host. CBC 400 GB PG19 **tuned** set **124** (12 workers / gather 16): selectr ~11.7 GB/s, CLUSTER total ~12.5 GB/s. **Next:** version comparison matrix (below). |

## Workload progression

1. **select-pages / select-range** — early probes. Reads can land at good speed, but the **index lookup stage** adds enough overhead that the path is the wrong instrument for a pure seq-scan study.
2. **CBC `selectr` / `t02`–`t03`** — current face. Parallel sequential scans on a heap sized ~2–4× RAM; designed to evade caching. These are the **big-number** stages (peak GB/s). Other CBC stages (CTAS, VACUUM FREEZE, CREATE INDEX, CLUSTER, indexed select) stay in the reference run for context; read-ahead and worker grids cut on the scan stages only.

CBC replaces select-pages for this role: one workload that both validates storage throughput and tours which PostgreSQL paths use parallel workers.

## Grid cuts (this study)

Hold durability and size fixed for a slice; cut one face at **medium spacing**; densify **hotspots**; **expand the edge** when the interesting cell is at the end of the range.

| Face                        | Axis                                                           | How recorded                                                    | Status                                                                                                                                                                                                                                                      |
| --------------------------- | -------------------------------------------------------------- | --------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Reference                   | full CBC pipeline @ ~4× RAM                                    | set name + `test_settings`                                      | twilight 163 untuned / 164 tuned; court CBC 400 done                                                                                                                                                                                                        |
| Batch / operation size | Linux `read_ahead_kb` on `selectr` (`t03`) | `tests.multi` = KB; set name for OS tune note | court sweep done; hotspot at 2048 KB |
| Bitmap heap (opportunistic) | same `t02` SQL **after** index/CLUSTER | same `multi`; plan is bitmap index + heap scan | collected cheaply with the read-ahead sweep; **not a calibrated mark** — regression coverage only ([cbc.md]({{ '/workloads/cbc/' | relative_url }}) § stages) |
| Workers / I/O path | `io_workers`, combine, parallel caps, `io_method` on `selectr` | `test_settings`; `tests.multi` = `io_workers` on the Court grid | Court set 42: peak jumps 3→6 then plateaus ~11 GB/s; **sweet spot 8–16**. Gather revisited after iow raised (sets 46/48–50): matters once pool is off the floor; plateau ~11.1–11.4 with noise; **(20,20) overshoots**. `io_method`: **worker** edges io_uring. Clients=2 no gain. Possible OSM wait story: I/O worker capacity, not only disk. |
| Clients | mostly 1 on scan stages | `tests.clients` | t06 is the only stage where the client ladder matters; Court selectr clients=2 matched peak, worse avg |

### `io_workers` sizing

Provisional map for `io_method=worker`. **omit** = do not emit (leave the stock default). Court/twilight-class **128 GB** boxes are **XL**.

| Class  | PG18 `io_workers`   | PG19 `io_max_workers` | PG19 `io_min_workers` |
| ------ | ------------------- | --------------------- | --------------------- |
| nano   | omit (stock 3)      | 4                     | omit (stock 2)        |
| tiny   | **omit**            | 4                     | omit                  |
| small  | **4**               | **4**                 | omit                  |
| medium | **8**               | omit (stock 8)        | **4**                 |
| large  | **8**               | omit                  | **4**                 |
| xl     | **8**               | omit                  | **4**                 |
| xxl    | **max(16, cpus/2)** | **16+** (same rule)   | **half of that**      |

On **nano/tiny**, PG18 leaves stock `io_workers=3`; PG19 only bumps **max to 4** and leaves min at stock. From **small** upward the map sets an explicit size — and **small stops at 4**, not the generic PG max of 8. Court CPU busy climbed hard as workers went 6→16; that is fine on XL, not something to gift every small box. Stock PG defaults are sensible generic advice without a machine-class input; tuning models can do a little better because they know nano…xxl. On XL/XXL hosts stock PG18 `3` was still the hidden throttle behind the old ~10 GB/s wall.

**PG18 vs PG17:** this is a strong candidate for the missing piece that kept PG18 from cleanly outscoring PG17 in earlier tuning work — the AIO worker pool stayed at the tiny default while everything else was pushed. **PG19** splits the knob into `io_min_workers` / `io_max_workers`: where PG18 would set a value, that becomes the max (or is omitted when stock max is already that number); min is half the sized max when above the stock floor (medium–xl → min 4, omit max).

**Timing:** this worker-face mapping is what the normal PG18 release workflow should have covered. It slipped because a bug hunt pulled focus off the usual tuning path; catching up now on Court/twilight.

**Knobs are not independent.** A major move on one face can reset which other knobs matter. Parallel gather looked dead when swept in isolation earlier; it needed to be revisited **after** `io_workers` was off the stock floor — the I/O pool was the hidden prerequisite. Re-check previously “flat” faces when a real cliff moves. Same reason the grid order here is read-ahead → `io_workers` → magnet negatives (EIC, combine) → gather → `io_method`.

**PG18 default 8:** the conservative XL pick from the Court chart (`io_workers=8`) lands on the same number PG18 already uses as the default max-workers class of setting. That is convenient, not proof the defaults were aimed at this seq-scan mark — but it means the sized XL value is not fighting a 2-vs-32 mismatch the way stock `io_workers=3` was.

### Magnet knobs

Some GUCs / OS settings are **magnet knobs**: the name and docs sound like the main I/O dial, so people rush there, while the setting only matters in a narrow subset of situations and is rarely the first thing that was wrong. `effective_io_concurrency` **(EIC)** is the textbook Postgres example — it looks like “how hard to hit the disk,” but on these CBC seq-scan faces the real cliff was `io_workers` (and OS read-ahead), not EIC. Map EIC anyway so the negative result is on record; do not densify it unless a face actually moves.

Same pattern on Linux from day one: **I/O scheduler knobs** were magnets. That is part of why the [Dirty Memory]({{ '/platform/linux-dirty-memory/' | relative_url }}) write-up exists — to pull attention toward the knobs that actually move writeback behavior (`vm.dirty_*`), not the scheduler dial people reach for first.

Court set 43 (`io_workers=10`, EIC 16–512): **default 16 wins**. Raising EIC cut avg GB/s (9.8 → ~6–7) and peak; classic magnet-knob outcome. Leave EIC at 16 for later faces.

Court set 45 (`io_combine_limit` 16–128 at 8kB units, max raised to 1MB): **default 16 (128kB) wins**. Larger combine sizes cut peak/avg and collapsed aqu; another “sounds like throughput” dial that hurts this seq-scan face. Leave combine at stock for later faces.

Rare OS settings (governor, trim, coalescing) stay in the **set name** — not worth DB capture. `pgbent_tune info` lands the live disk/CPU snapshot in `pg_settings.txt` via `benchwarmer`.

## Twilight abbreviated sweep

Court-transfer confirmation on x86/Fury — **done** (set **165**). Same cliff/plateau as Court; best `io_max_workers≈12`; gather **16** overshoots (14 cores). Mapping peaks ~10.5 GB/s; warm repeats softer. XL default **8** still fine as the conservative pick.

## Siren version comparison (next)

Build a **major-version map** of CBC on one PCIe 5.0 box (9600X for now; 9950X later). Full CBC pipeline @ **400 GB**, same OS face (RA **2048**, `pgbent_tune`, coalescing off, trim). Score the usual stage peaks (especially `selectr` and `CLUSTER` total).

**This matrix is one durability face:** high durability + **`replica`** (as in set 124). The hypercube shows up again if you take it seriously — each version×worker cell *should* also be crossed with the **four OSM durability faces** (and CBC is only the seq-scan/mark half of that diligence). Do not expand the immediate grid into that full product; finish this replica/high-durability version map first, then decide which OSM faces are worth repeating per major.

| Cell | Version | Workers / gather | Status |
|------|---------|------------------|--------|
| A | **PG19 tuned** | `io_max_workers=12`, `io_min_workers=6` (or lab equivalent), `max_parallel_workers_per_gather=16`, `max_parallel_workers` high enough | **Done** — set **124** |
| B | **PG19 stock workers** | leave `io_max_workers` / `io_min_workers` at package defaults; gather at stock **8** | todo |
| C | **PG18 tuned** | backport of the PG19 worker sizing onto PG18’s `io_workers` (+ gather **16**) | todo — needed for CBC-per-version graph |
| D | **PG18 stock workers** | `io_workers=3` (package default), gather stock **8** | todo — needed for CBC-per-version graph |
| E | **PG17** | no AIO worker pool — stock parallel GUCs only | todo (pre-AIO baseline) |

**Why this matrix:** A vs B isolates “did we need to size the PG19 pool?”; C/D finish the **CBC-per-version graph** (stock **3** vs backported tune on PG18) — run them on siren, then stop digging PG18. PG18’s single `io_workers` vs PG19’s min/max split is an oddball; **prune further PG18 plans** (no more Court-style faces on 18). Future knob sweeps target **PG19 only**. E is the pre-AIO baseline. Hold this durability face fixed so the version/worker cut stays clean.

Hands-on on **siren** (review host). Do not densify; one clean CBC set per cell is enough unless a pair looks like noise.

### After the version map: champion host → filesystem face

Follow version×worker (and hardware upgrades) until the **highest-throughput Linux system** is identified — likely **siren + SK51 + 9950X** until a larger pending server lands. That champion is the right edge for **filesystem** diligence (not fio): people otherwise pick FS from simple tests.

Minimum FS comparison on that host — **three scores** per filesystem:

1. **CBC** (seq-scan / mixed-stage mark — full pipeline or the calibrated big-number stages)
2. **OSM most durability overhead** (strictest sync face)
3. **OSM least durability overhead** (fastest write face)

That is a deliberate thin cut of the durability axis (two OSM faces, not all four) layered on the already-tuned version/worker/hardware point — another face of the hypercube, not a new infinite grid. Expand to the other OSM faces only if two filesystems tie or disagree on the thin cut.

## Method notes

- **Size margin:** 2× RAM already evades caching for these scans; 3–4× is usual overkill at the top of the range. Do not restart a run to hit an exact GB target.
- **Priming:** after CLUSTER (or any rewrite with data checksums on), the first heap-touching scan may set hint bits and write; keep that cell out of the comparison grid. Prefer priming with `selectr`, not post-index `t02` (bitmap path).
- **Stopping a face:** the medium grid is mapped and the hotspot plateaus under denser spacing, or the edge expansion confirms the boundary. No absolute GB/s target.

## Related code / docs

- Workload: `wl/cbc`, `tests/cbc/cbc-t02-select-max.sql`, `tests/cbc/cbc-t03-selectr.sql`
- Reports: `reports/cbc-best-pg18.sql` and `reports/cbc-best-pg19.sql`
- OS helpers: `util/pgbent_tune` (`info` + tune/trim), `util/pgbent_setra`
- Workload docs: [cbc.md]({{ '/workloads/cbc/' | relative_url }})
