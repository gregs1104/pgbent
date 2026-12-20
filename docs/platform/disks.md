---
layout: home
title: Farm disks
permalink: /platform/disks/
parent: Platform guides
nav_order: 0
---

# Farm disks

![OSM peak disk R/W with rated sequential ceiling]({{ '/images/osm-disk-history-rated.png' | relative_url }})

One-time history summary (not kept current): OSM peak disk R/W by x86 CPU across PostgreSQL majors, with the dashed line showing the manufacturer-rated sequential read of the drive that owned each major’s **published** cycle. PG17 pins to Crucial T705; Fury G5 arrived late and belongs with SK51 on 18–19. The live [leaderboard disk chart]({{ '/leaderboards/' | relative_url }}) stays retrospective — best peaks even after release write-ups. Built once via `reports/osm-disk-history.py --rated-ceiling`.

That Gen5 handoff was messy. The [PG17 write-up](https://www.crunchydata.com/blog/loading-the-world-openstreetmap-import-in-under-4-hours)’s ~11 GB/s spike was the **i9-14900K** on T705 — then the chip’s voltage failure hit just as PCIe 5.0 drives arrived, when those clocks mattered most. The 14900K left the farm mid-evaluation and is omitted from the x86 series. The nearby PG17 peak still drawn here is the **i5-13600K** just under 11 GB/s: close for shape, not the same run, and a weaker host for pushing Gen5.

## Live on the farm

Manual snapshot of what each active host boots / benchmarks on today (not derived from `server_disk` history). Spares and pending kits are called out so salvage plans stay visible.

| Host | CPU / class | Boot disk | Bench disk(s) | Notes |
|------|-------------|-----------|---------------|-------|
| **siren** | R9 9950X · Linux x86 | **INTEL SSDPEKNW020T8** 2 TB (`/data` for PG17 results) | **SK51 2TB** | Bench is the SK51. PG17 results DB on boot **`/data`**.|
| **twilight** | i5-13600K · Linux x86 | **Inland Performance 2TB** (Phison **EGFM11.0**) | **Fury G5 4TB** ×3 (`/fury0`, `/fury1`, `/fury2`) | Boot is the old rising workhorse — no clean `smartctl` model string; identify by EGFM11.0 firmware. `/fury0` and `/fury1` are the Gen5 bench pair; **`/fury2` is the same SKU linked at PCIe 4.0** (slot/link limit — not a Gen5 path). |
| **court** | DGX Spark (Grace) · Linux arm64 | single drive | **Samsung MZALC4T0HBL1** 3.7 TB | OEM Spark NVMe; interrupt-coalescing story — see [NVMe coalescing]({{ '/platform/nvme-coalescing/' | relative_url }}). |
| **abbey** | M4 Max Studio · Darwin | **Apple AP2048Z** 2 TB (internal) — **platform CBC disk** | *(stripe kit retired 2026-12-15)* was dual **UGREEN TB5** + **SK41** RAID 0 | Stripe probe closed: internal fine for scans; set **41** CTAS/CLUSTER beat fabric writes → soft **VACUUM ~1.7 GB/s** is Darwin-platform (like slow sorting). Kit can stay unplugged. |
| **decade** | M1 Pro · Darwin | single drive | **Apple AP1024R** 1 TB (internal) | Lab laptop. UGREEN+SK41 used to park here at **USB4 / 40 Gb/s**; that kit is now Abbey’s dual-TB5 stripe. |

**Offline / retired (disk stamps still in results):** **rising** (offline — disk history backfilled from set names, then audited against per-test mounts and device I/O on 2026-12-20). Rising’s named eras included both **Rocket** and **Inland**; Inland became **twilight’s boot** (EGFM11.0). The **Sabrent Rocket 4 Plus 2TB** left rising after set **67** (`2022-07-20`; sets **75–78**, titled “Rocket 2TB 22.04”, actually ran on the Inland at 3–4.4 GB/s vs the Rocket’s 6.1–6.65 GB/s), then ran in **twilight** March–May 2023 (`/rocket` flat-nodes in sets **1–50**, main DB in **51–52**) before leaving the box ahead of set **53**. **friday** (M4 Max MBP, retired — was **AP2048Z**; ran the UGREEN+SK41 OSM peer).

**Spares pile (on hand, not mounted as a live host disk):** **Crucial T705 2TB** (PCIe **5.0**); **FireCuda 530 4TB** (PCIe **4.0**); Seagate **“Lightsaber” 530 2TB** (PCIe **4.0** — likely a **boot** disk for a pending host). Same families as the catalog rows below — available for swap / A/B without buying new. These are also the expected **first disks** for pending farm bring-ups (known history, not mystery retail blades). (**SK41** pair is no longer spare — both blades are in Abbey’s TB5 enclosures.)

**Recycle first.** Current SSD pricing is a reason to stretch inventory bought **before** the boom, not restock every new chassis. The **Fury G5** blades and the twilight **RAM** bump were loaded in **July 2025**; pending hosts should draw from that stock, the T705 / FireCuda spares, and salvages before any new unlabeled retail SSD.

**Pending hosts (disk populate from spares / moves):** **Asus ProArt X870E Creator WiFi** is the board on deck for the **9950X** (Siren stays on the **9600X** until that box is up). That Creator build is the “larger pending server” for Gen5 NVMe headroom (including a proper home for the Fury array / expander path twilight’s Aero G could not fully bifurb). Additional boards in the shuffle (Prime Z790-V, Prime X670-P, etc.) get farm-known drives from this pile and from salvages — not a fresh unlabeled SSD purchase for each chassis.

## Catalog

NVMe (and one RAID) devices that appear in `tests.server_disk` / set names on the pgbent farm. **Rated** speeds are manufacturer sequential claims for the capacity used here — marketing ceilings, not Postgres throughput. Labels in the results DB are short report names; `dmirow` sometimes stamps a longer string that gets trimmed.

`server_disk` is copied from the `server` row at run time (or set intentionally for remote client/server studies). Rising’s blank history was backfilled from set names in `regress/rising-disk-backfill.sql`.

**First / last** are `min` / `max` of `tests.start_time` for that label (aliases folded — e.g. Remote SK41 with SK41, all T705 stamps together).

## Published disk chapters

Predecessor — **PG13 / Inland Gen4** ([Crunchy, Sep 2020](https://www.crunchydata.com/blog/postgresql-13-upgrade-and-performance-check-on-ubuntu)): first farm results on the Inland Performance 2TB (rising, 3950X), ~1.6 GB/s random reads and the drive’s 5 GB/s sequential claim. Also notes a mild PG13-vs-12 SELECT dip above 32 clients as typical noise — often the Linux scheduler fighting `pgbench`, not a core regression to chase.

Later — **PG17 / T705 Gen5** ([Crunchy, Nov 2024](https://www.crunchydata.com/blog/loading-the-world-openstreetmap-import-in-under-4-hours)): OSM under four hours and the first published Gen5 disk chapter on the farm.

## Lab NVMe (chronological)

| Farm label | Product | PCIe | Rated seq. read / write | First | Last | Notes |
|------------|---------|------|-------------------------|-------|------|-------|
| **Intel 750p** | Intel SSD 750 Series **AIC** 1.2 TB | **3.0** ×4 | **2,500 / 1,200** MB/s | 2020-08-25 | 2021-03-08 | Early rising card (HHHL AIC, not U.2). Every “Intel” / “Intel 750” set is this drive. |
| **Inland Performance 2TB** | Inland Performance / “Inland 4.0” (Phison E16 + DRAM; dmirow `EGFM11.0`) | **4.0** ×4 | **5,000 / 4,300** MB/s ([Hardware Corner](https://www.hardware-corner.net/ssd-database/Inland-Performance/)) | 2020-09-05 | 2023-06-08 | Rising workhorse; first PCIe **4.0** on the farm (“Inland 4.0” in set names). First published results: [PG13 on Ubuntu](https://www.crunchydata.com/blog/postgresql-13-upgrade-and-performance-check-on-ubuntu). Not the retail **Inland Platinum** Gen3 QLC SKU. Now **twilight boot** (identify via EGFM11.0 when `smartctl` model is blank). |
| **Sabrent Rocket 4 Plus 2TB** | Sabrent Rocket 4 Plus 2 TB | **4.0** ×4 | **7,100 / 6,600** MB/s | 2022-02-24 | 2023-05-17 | Rising bench drive (2022-02 to 2022-07, sets **59–67**), then **twilight** `/rocket` (2023-03 to 05: OSM flat-nodes alongside FireCuda in sets **5–50**, main DB+nodes in **51–52**; backfilled in `regress/twilight-disk-backfill.sql`). Set names say Rocket / Rocket Plus / Rocket 4 Plus / Rocket 2TB — all this drive, except rising sets **75–78** (“Rocket 2TB 22.04”), which ran on the Inland (`regress/rising-disk-backfill.sql`). **Whereabouts:** pulled from twilight before 2023-06-05; not in current live/spares list. |
| **SK41 2TB** | SK hynix Platinum **P41** 2 TB | **4.0** ×4 | **7,000 / 6,500** MB/s | 2022-10-30 | 2025-06-07 | Former siren/twilight bench; **pair now on Abbey** in dual **UGREEN 80 Gbps TB5** (APFS RAID 0). friday set **2** was one blade over TB5 (~6–6.5 GB/s single-link class: the maximum from the Blackmagic Disk Speed Test that validated the link before the set; its iostat was not captured, so `db_disks` is `none` there). Abbey dual-link Blackmagic (2026-12-14): **W 11036 / R 8439 MB/s**. |
| **FireCuda 530 4TB** | Seagate FireCuda 530 4 TB | **4.0** ×4 | **~7,300** MB/s read (farm note) | 2023-01-22 | 2025-06-25 | Debuted on **siren** sets **4–7** (`/fire4tb`, 2023-01-22 to 02-14), spent its main active era in **twilight** sets **1–50** (`/fire4tb`, 2023-03-02 to 05-14; 285 tests), then returned to **siren** in 2025 for a cross-check (**49** WAL-only one-off; **55–57** main DB) before retiring to the **spares pile**. Early siren/twilight sets were stamped SK41 until `regress/siren-disk-backfill.sql` and `regress/twilight-disk-backfill.sql` (2026-12-20). |
| **Crucial T705 2TB** | Crucial T705 2 TB | **5.0** ×4 | **14,500 / 12,700** MB/s | 2024-05-01 | 2025-10-09 | First Gen5: arrived in **twilight** set **76** (`2024-05-01`, `/crucial` through **98**, then **105** and **107–111**; stamped SK41 until `regress/twilight-disk-backfill.sql`), **siren** set **34**, and published PG17 disk story ([Crunchy](https://www.crunchydata.com/blog/loading-the-world-openstreetmap-import-in-under-4-hours)). See chart note above. Now in the **spares pile**. |
| **Lightsaber 530 2TB** | Seagate FireCuda / “Lightsaber” **530** 2 TB | **4.0** ×4 | same 530 family | — | — | Spares pile; expected **boot** disk for a pending bring-up (not a current `server_disk` stamp). |
| **SK51 2TB** | SK hynix Platinum **P51** 2 TB | **5.0** ×4 | **14,700 / 13,400** MB/s | 2025-06-28 | 2026-11-18 | Current siren disk. |
| **Fury G5 4TB** | Kingston FURY Renegade **G5** 4 TB | **5.0** ×4 (twilight `/fury0`/`/fury1`); **`/fury2` linked at 4.0** | **14,800 / 14,000** MB/s (Gen5 rating) | 2025-10-15 | 2026-11-19 | Twilight has **three**: Gen5 bench pair plus `/fury2` (same SKU, PCIe **4.0** slot/link — often planet / bulk scratch). |

## Other farm storage

| Farm label | What it was | PCIe | Rated / note | First | Last |
|------------|-------------|------|--------------|-------|------|
| **INTEL SSDPEKNW020T8** | Intel **660p** 2 TB (siren OS / boot) | **3.0** ×4 | boot only — not a `server_disk` bench stamp | — | — |
| **IronWolf 510x4** | 4× ~512 GB Seagate IronWolf **510** on a PCIe passthrough RAID controller (**2 TB** total). Single 480 GB IronWolf 510: up to **~2,650 / 600** MB/s; aggregate depends on the RAID card. | **3.0** ×4 per drive | short rising window | 2021-05-13 | 2021-05-17 |
| **Apple AP1024R** | decade internal Apple SSD (dmirow sometimes `APPLE SSD … - AppleAPFSMedia`) | Apple fabric | not a PCIe-generation story in the Linux sense | 2021-10-29 | 2025-12-02 |
| **Apple AP2048Z** | abbey / friday (and occasional remote stamps) | Apple fabric | same | 2025-01-23 | 2026-11-20 |
| **Samsung MZALC4T0HBL1-00B07** | Court / DGX Spark OEM 3.7 TB NVMe — see [NVMe interrupt coalescing]({{ '/platform/nvme-coalescing/' | relative_url }}) | **5.0** ×4 | **14,500 / 12,600** MB/s; firmware default coalescing was the Relations story | 2026-04-12 | 2026-11-22 |

## Label aliases

| Results / set text | Canonical row above |
|--------------------|---------------------|
| Intel, Intel 750 | Intel 750p |
| Inland, Inland Perf, Inland 4.0, Inland 2TB, `PCIe SSD - EGFM11.0` | Inland Performance 2TB |
| Rocket, Rocket Plus, Rocket 4 Plus, Rocket 2TB | Sabrent Rocket 4 Plus 2TB |
| SK41, Remote SK41 2TB | SK41 2TB (P41) |
| SK51 | SK51 2TB (P51) |
| T705, Crucial T705, T705 2TB | Crucial T705 2TB |
| FireCuda 530 4TB | FireCuda 530 4TB |
| Fury G5 4TB | Fury G5 4TB |

Remote client/server studies can stamp another host’s disk on the results row on purpose (e.g. friday↔siren connection work, rising set 86 two-server guest left blank).
