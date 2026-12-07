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
| **twilight** | x86 (13600K) | First CBC calibration host; Fury G5 array (expander card; fury1 suspect). Enough data for now. |
| **court** | arm64 (DGX Spark / GB10) | Second Linux host; popular off-the-shelf box. Reference CBC + read-ahead + worker exploration. |

## Workload progression

1. **select-pages / select-range** — early probes. Reads can land at good speed, but the **index lookup stage** adds enough overhead that the path is the wrong instrument for a pure seq-scan study.
2. **CBC `selectr` / `t02`–`t03`** — current face. Parallel sequential scans on a heap sized ~2–4× RAM; designed to evade caching. These are the **big-number** stages (peak GB/s). Other CBC stages (CTAS, VACUUM FREEZE, CREATE INDEX, CLUSTER, indexed select) stay in the reference run for context; read-ahead and worker grids cut on the scan stages only.

CBC replaces select-pages for this role: one workload that both validates storage throughput and tours which PostgreSQL paths use parallel workers.

## Grid cuts (this study)

Hold durability and size fixed for a slice; cut one face at **medium spacing**; densify **hotspots**; **expand the edge** when the interesting cell is at the end of the range.

| Face | Axis | How recorded | Status |
|------|------|--------------|--------|
| Reference | full CBC pipeline @ ~4× RAM | set name + `test_settings` | twilight 163 untuned / 164 tuned; court CBC 400 done |
| Batch / operation size | Linux `read_ahead_kb` on **`selectr` (`t03`)** | `tests.multi` = KB; set name for OS tune note | court sweep in flight |
| Bitmap heap (opportunistic) | same `t02` SQL **after** index/CLUSTER | same `multi`; plan is bitmap index + heap scan | collected cheaply with the read-ahead sweep; **not a calibrated mark** — regression coverage only ([cbc.md]({{ '/workloads/cbc/' | relative_url }}) § stages) |
| Workers / I/O path | `io_workers`, combine, parallel caps, `io_method` on `selectr` | `test_settings` | after read-ahead; interactive pause on the prepared `cbc` table |
| Clients | mostly 1 on scan stages | `tests.clients` | t06 is the only stage where the client ladder matters |

Rare OS settings (governor, trim, coalescing) stay in the **set name** — not worth DB capture. `pgbent_tune info` lands the live disk/CPU snapshot in `pg_settings.txt` via `benchwarmer`.

## Method notes

- **Size margin:** 2× RAM already evades caching for these scans; 3–4× is usual overkill at the top of the range. Do not restart a run to hit an exact GB target.
- **Priming:** after CLUSTER (or any rewrite with data checksums on), the first heap-touching scan may set hint bits and write; keep that cell out of the comparison grid. Prefer priming with `selectr`, not post-index `t02` (bitmap path).
- **Stopping a face:** the medium grid is mapped and the hotspot plateaus under denser spacing, or the edge expansion confirms the boundary. No absolute GB/s target.

## Related code / docs

- Workload: `wl/cbc`, `tests/cbc/cbc-t02-select-max.sql`, `tests/cbc/cbc-t03-selectr.sql`
- Reports: `reports/cbc-best.sql`
- OS helpers: `util/pgbent_tune` (`info` + tune/trim), `util/pgbent_setra`
- Workload docs: [cbc.md]({{ '/workloads/cbc/' | relative_url }})
