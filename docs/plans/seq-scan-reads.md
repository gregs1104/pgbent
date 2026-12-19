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

Find how fast PostgreSQL can drive sequential heap reads on a given host, and which knobs on the batch / locality / worker faces move that peak. Publish a measured Linux write-up once twilight (x86) and court (arm64) are mapped. **After Linux calibration:** CBC on the Mac (Darwin) — last attempt was a nightmare; the Linux I/O-tier and sorting map should make it coherent this time. Abbey M4 Max **2 TB** internal SSD sequential ceiling to expect is about **6738 MB/s** (~6.6 GB/s) — see Darwin note below.

**PCIe 5.0 curve — chapter closed (2026-12-14).** Confirming Postgres cleared **>14 GB/s** for a cycle wraps up pgbent **following the PCIe 5.0 sequential curve** (drive limit on synthetic seq scan, then the measured AIO trade-offs on CLUSTER/VACUUM). That was the storage-generation arc. **`super`** (2× EPYC 7702) is the contrast: last-gasp prior-gen **cores and watts** thrown at the same jobs — a clean reference point for the **power story**, not another Gen5 GB/s chase. Remaining seq-scan work is publish/write-up and host faces (FS, Darwin fairness), not “can we touch the SSD rating again.”

## Hosts so far

| Host | CPU | Notes |
|------|-----|--------|
| **twilight** | x86 (13600K) | First CBC calibration host; Fury G5 array. PG18 story filled: stock **168** (3/8) selectr **9.8** / CLUSTER **10.5**; XL **170** (8/8) selectr **10.9** / CLUSTER **11.4**. PG19 host-tune revisit **172**: selectr **10.9**, CLUSTER **9.2** (prefer over soft **166**). PG17 pre-AIO **167**: selectr **12.8**, CLUSTER **9.3**. |
| **court** | arm64 (DGX Spark / GB10) | Second Linux host; popular off-the-shelf box. Tuned PG18 set **55** (`io_workers=12`, gather 16): selectr **10.9**, CLUSTER **11.2**. PG16 pre-AIO set **56** (gather 8 / maint 2): selectr **10.9**, CLUSTER **8.7**. Stock set **40** was 10.5 / 10.9. |
| **siren** | x86 (9600X; 9950X later) | Hands-on review host. PG19 tuned set **124**: selectr ~11.9 GB/s, CLUSTER **12.5**. Replica version map is done, including PG17 set **130**: selectr **13.8**, CLUSTER **8.4**. **Next:** filesystem face on the champion host. |

## Workload progression

1. **select-pages / select-range** — early probes. Reads can land at good speed, but the **index lookup stage** adds enough overhead that the path is the wrong instrument for a pure seq-scan study.
2. **CBC `selectr` / `t02`–`t03`** — current face. Parallel sequential scans on a heap sized ~2–4× RAM; designed to evade caching. These are the **big-number** stages (peak GB/s). Other CBC stages (CTAS, VACUUM FREEZE, CREATE INDEX, CLUSTER, indexed select) stay in the reference run for context; read-ahead and worker grids cut on the scan stages only.

CBC replaces select-pages for this role: one workload that both validates storage throughput and tours which PostgreSQL paths use parallel workers. **The CBC protocol itself is finished** (order, sizing, durable chart face, single-client iselect proof). Remaining work here is host/version/tier cells on that fixed pipeline — not more redesign of the check.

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

The class row is a **generic** size for any box in that RAM/CPU band. It is not the reference-host setup. Court, twilight, and siren each have a worker/gather pair tuned to **that machine's core count**, which is finer than XL can say (XL's PG19 row is "leave max at stock 8"). Host-chart re-runs and published peaks for those three use the per-host tune. New machines start from the class map until a sweep earns a tighter pair.

**PG18 vs PG17:** earlier tuning hoped a sized AIO pool was the missing piece that kept PG18 from outscoring PG17 on this scan. Siren set **130** says otherwise for the seq-scan mark: PG17 with no worker pool posts selectr **13.8**, above PG18 stock **11.4** and PG18 tuned **9.5**. The pool's measured win on this box is CLUSTER (PG17 **8.4** vs PG19 tuned **12.5**), not the heap scan. **PG19** splits the knob into `io_min_workers` / `io_max_workers`: where PG18 would set a value, that becomes the max (or is omitted when stock max is already that number); min is half the sized max when above the stock floor (medium–xl → min 4, omit max).

**Scoring whether AIO worked / what to graph:** Ver/W/G charts from `submission` (`reports/cbc-vwg.py`) are the finished **I/O-worker trade-off map** on court / siren / twilight. They show the lab hitting the **drive upper limit** on synthetic seq scan (pre-AIO selectr near **14 GB/s** — siren **13.8**, twilight **13.1** — then dropping under the AIO worker path). Changes since then are **positive on the more important workloads** (VACUUM / CLUSTER and the write / R+W faces), even though they detune that synthetic scan case where the whole server is allowed to push a PCIe 5.0 SSD. There are far more hard, slow VACUUM and CLUSTER cases in the wild than ones that touch SSD read max — so the scan cliff is measured and stated, not the thing to optimize for. Use a **high-score** presentation: representative peak cells only; leave out low scores that look unrepresentative or cross-disk noise (e.g. siren **18/12/16** — dropped from the published Ver/W/G cut). **Give each version×pin enough tries for one clean fast cell** — distractions (TRIM state, thermal, leftover load, collector noise) make slow runs; they cannot fake a faster one. Soft repeats are expected; keep the good one. Mid-band cells (~**5 GB/s** class on write stages) are often **real**, not noise — park them to revisit; for **AIO / core-dev** right now the interesting cut is the **peak** numbers. Do not publish an AIO “win” from CLUSTER or OSM alone, and do not call the scan drop a mystery after CBC already measured it. **Siren PG18 fill-in (hands-on):** revisit **8/8** and **8/12** (and more runs as needed) to land a clean durable PG18 cell that can sit where that bad **12/16** point was excluded — not densifying the whole worker ladder again.

**Linux worker-face map: done.** OSM with AIO is still ahead (no runs yet). select-64 stays flat when `io_method` flips from `sync` to `worker` (scattered index→heap is not an AIO win). An AIO on/off taken before worker and gather are tuned is still junk; that order was right even though other write-ups landed sooner.

**Timing:** this worker-face mapping is what the normal PG18 release workflow should have covered. It slipped because a bug hunt pulled focus off the usual tuning path; Court/twilight catch-up is complete.

**Knobs are not independent.** A major move on one face can reset which other knobs matter. Parallel gather looked dead when swept in isolation earlier; it needed to be revisited **after** `io_workers` was off the stock floor — the I/O pool was the hidden prerequisite. Same shape on the write side: a high `shared_buffers` has to come with a matching checkpoint spread (timeout, `max_wal_size`, completion target). See [shared_buffers]({{ '/model/shared_buffers/' | relative_url }}). Re-check previously “flat” faces when a real cliff moves. Same reason the grid order here is read-ahead → `io_workers` → magnet negatives (EIC, combine) → gather → `io_method`.

**PG18 default 8:** the conservative XL pick from the Court chart (`io_workers=8`) lands on the same number PG18 already uses as the default max-workers class of setting. That is convenient, not proof the defaults were aimed at this seq-scan mark — but it means the sized XL value is not fighting a 2-vs-32 mismatch the way stock `io_workers=3` was.

### Magnet knobs

Some GUCs / OS settings are **magnet knobs**: the name and docs sound like the main I/O dial, so people rush there, while the setting only matters in a narrow subset of situations and is rarely the first thing that was wrong. `effective_io_concurrency` **(EIC)** is the textbook Postgres example — it looks like “how hard to hit the disk,” but on these CBC seq-scan faces the real cliff was `io_workers` (and OS read-ahead), not EIC. Map EIC anyway so the negative result is on record; do not densify it unless a face actually moves.

Same pattern on Linux from day one: **I/O scheduler knobs** were magnets. That is part of why the [Dirty Memory]({{ '/platform/linux-dirty-memory/' | relative_url }}) write-up exists — to pull attention toward the knobs that actually move writeback behavior (`vm.dirty_*`), not the scheduler dial people reach for first.

Court set 43 (`io_workers=10`, EIC 16–512): **default 16 wins**. Raising EIC cut avg GB/s (9.8 → ~6–7) and peak; classic magnet-knob outcome. Leave EIC at 16 for later faces.

Court set 45 (`io_combine_limit` 16–128 at 8kB units, max raised to 1MB): **default 16 (128kB) wins**. Larger combine sizes cut peak/avg and collapsed aqu; another “sounds like throughput” dial that hurts this seq-scan face. Leave combine at stock for later faces.

Rare OS settings (governor, trim, coalescing) stay in the **set name** — not worth DB capture. `pgbent_tune info` lands the live disk/CPU snapshot in `pg_settings.txt` via `benchwarmer`.

## Twilight abbreviated sweep

Court-transfer confirmation on x86/Fury — **done** (set **165**). Same cliff/plateau as Court; best `io_max_workers≈12`; gather **16** overshoots (14 cores). Mapping peaks ~10.5 GB/s; warm repeats softer. XL default **8** still fine as the conservative pick. Scale **256**, `selectr` only — no CLUSTER, so it cannot sit on the host chart below.

## Host chart follow-ups

A fair SELECT + CLUSTER chart needs the full CBC pipeline at scale **400**, durability **`replica` / `fsync=on`**, and the **per-host** worker/gather pair (core-count tune), not the generic XL class row. Siren already has this (set **124**: max 12 / gather 16). Two re-runs close the other hosts:

| Host | Set | Tune | selectr | CLUSTER |
|------|-----|------|---------|---------|
| **siren** | **124** | PG19 iomax 12 / gather 16 | **11.9** | **12.5** |
| **court** | **55** | PG18 iow 12 / gather 16 | **10.9** | **11.2** |
| **twilight** | **172** | PG19 iomax 12 / iomin 6 / gather 8 | **10.9** | **9.2** |

All three are full CBC @ **400**, `replica` / `fsync=on`, per-host worker/gather. Twilight uses post-rest **172** (not soft **166**); its CLUSTER **9.2** still sits under PG18 XL **170** — see revisit note below.

## Siren version comparison

Build a **major-version map** of CBC on one PCIe 5.0 box (9600X for now; 9950X later). Full CBC pipeline @ **400 GB**, same OS face (RA **2048**, `pgbent_tune`, coalescing off, trim). Score the usual stage peaks (especially `selectr` and `CLUSTER` total).

**This matrix is one durability face:** high durability + **`replica`** (as in set 124). The hypercube shows up again if you take it seriously — each version×worker cell *should* also be crossed with the **four OSM durability faces** (and CBC is only the seq-scan/mark half of that diligence). Do not expand the immediate grid into that full product. The replica version map is done; decide which OSM faces are worth repeating per major.

| Cell | Version | Workers / gather | Status |
|------|---------|------------------|--------|
| A | **PG19 tuned** | `io_max_workers=12`, `io_min_workers=2` (as run), gather **16** | **Done** — set **124**. selectr ~11.9, CLUSTER total **12.5** |
| B | **PG19 stock workers** | package `io_min=2` / `io_max=8`, gather **8** | **Done** — set **125**. selectr ~11.8; CLUSTER **10.6** |
| C | **PG18 tuned** | `io_workers=12`, gather **16** | **Done** — set **128** (`replica`/`fsync=on`). select-max ~11.0; CLUSTER **11.4**. selectr did not crack the top 20 |
| D | **PG18 stock workers** | `io_workers=3`, gather **8** | **Done** — set **129** (`replica`/`fsync=on`). selectr **11.4**, select-max ~11.2, CLUSTER **10.2** |
| E | **PG17** | no AIO worker pool — gather **8**, maintenance workers **2** (as run) | **Done** — set **130** (`replica`/`fsync=on`). selectr **13.8**, CLUSTER **8.4**. No second gather bump. |

Fast-durability extras (not matrix cells): set **126** PG18 stock 3 / gather 8, `minimal`/`fsync=off` — select-max **12.0**, CLUSTER **11.4**; set **127** PG18 `io_workers=12` / gather 16, same fast face — select-max **11.6**, CLUSTER **10.9**. Writes look huge there because durability is off.

**Why this matrix:** A vs B isolates “did we need to size the PG19 pool?” — on selectr, no (both ~11.8–11.9); CLUSTER wants the tuned gather (**12.5** vs **10.6**). C vs D is the same shape on PG18: stock **3** already posts selectr **11.4**; sizing to **12** plus gather 16 lifts CLUSTER (**10.2** → **11.4**) and does not help the scan peaks. E is the pre-AIO baseline, and it splits the two stages: selectr **13.8** is the highest durable scan in the matrix (PG19 tuned is 11.9; PG17 was less CPU-busy, 67%, with a deeper queue, aqu 69), while CLUSTER **8.4** is the lowest (PG19 tuned **12.5** still tops that stage). Replica version map is complete.

**Majors going forward:** **PG17** stays as an active lab reference — it is the proof that Postgres can push a PCIe 5.0 drive to the seq-scan limit on this iron (set **130** selectr **13.8**). That path is deprecated and the release will go unsupported, but the cell is the ceiling marker. New knob sweeps and release work still target **PG19** (CLUSTER is the stage they have to move). **PG18** is not a regular farm densify track, but the published story needs a few clean durable cells: **siren** **8/8** and **8/12** (plus repeats) to replace the excluded **18/12/16** hole; **twilight** documents **18/3/8**, **18/8/8**, and maybe **18/8/12** so the Ver/W/G cut shows stock → XL-default → mild gather bump on the first calibration host.

Hands-on on **siren** (review host). Do not densify; one clean CBC set per cell is enough unless a pair looks like noise.

**Court pre-AIO check:** set **56** done — PG16, gather **8** / maint **2**, `replica`/`fsync=on`: selectr **10.9**, CLUSTER **8.7**. Vs set **55** (PG18 tuned): scan tied at **10.9**; CLUSTER is the stage the worker pool lifts (**8.7** → **11.2**). No siren/twilight-style **>13 GB/s** pre-AIO scan cliff on this arm64 box.

**Twilight pre-AIO check:** set **167** done — PG17, gather **8** / maint **2**, `replica`/`fsync=on`, scale **400**, **/fury0**: selectr **13.1**, CLUSTER **9.8**. Vs **166** on **/fury1** (selectr **10.8** / CLUSTER **10.0**): scan shape matches siren; writes neutral across the drive split. **Enough** — no fury1 relocate. `cbc` DBs dropped; `TESTPORT` back on **5437**.

**Twilight PG18 documentation — enough.** Full CBC @ **400**, `replica` / `fsync=on`. Stock → XL-default already fills the Ver/W/G cut; do not treat these as soft/suspicious:

| Cell | Ver/W/G | Intent | Status |
|------|---------|--------|--------|
| T1 | **18/3/8** | stock `io_workers` + stock gather | **done** — set **168**. selectr **9.8**, VACUUM **10.1**, CLUSTER **10.5** |
| T2 | **18/8/8** | XL / PG18-default worker size, gather held | **done** — set **170**. selectr **10.9**, VACUUM **10.4**, CLUSTER **11.4** (wMB) — clean step up from stock |
| T3 | **18/8/12** | XL workers + mild gather bump | **done** — set **171** (+ min **185**, CLUSTER **11.0**). Dur-face / later cells keep peaking here; conservative vs denser `12/*`. **Do not densify more PG18** — keep the sets. |

Do not chase twilight **12/16** or denser PG18 ladders here — that is what siren’s hole-fill is for on the review host. **`19/8/12` done** — durable **187** + minimal **188**; twilight iso faces redrawn (`cbc-iso-faces-twilight.png`).

**Twilight PG19 revisit (done):** set **172** (same host tune as **166**: iomax **12** / iomin **6** / gather **8** / mpm **8**). selectr **10.9**, VACUUM **10.6**, CLUSTER **9.2**. Writes recovered vs soft **166** (VACUUM **8.4**→**10.6**, CTAS **7.7**→**10.9**); CLUSTER did **not** — still below PG18 **170** (**11.4**) and even below soft **166** (**10.0**). Frag was real on the write-heavy build stages; the CLUSTER gap vs PG18 is not explained away by that day alone. Prefer **172** over **166** for the host chart / Ver/W/G cut. **PG18 cells stay.**

**Twilight PG19 CLUSTER hunt:** **12/12** set **173** and **12/16** set **174** (durable).

**Twilight CBC dur-face fill — PG17 gate:** set **175** first pass was soft on writes; **redo set 176** (same `minimal`/`fsync=off`): selectr **13.2** (held), CTAS **11.0** (best; +1.2 vs durable **167**), VACUUM **10.4** (recovered from **9.6**; −0.3 vs **167**), CLUSTER **9.9** (best; +0.4 vs **167**). Writes improved enough vs **175** that the cell is usable; selectr never the problem. **Skip `18/3/8` minimal/off** (stock peer not useful for the grid). **`18/8/8` minimal/off** set **177** finishing (peer **170**). Chained next: **`18/12/8`** then PG19 **`12/8`** / **`12/16`** minimal/off (peers **172** / **174**). Run logs live under checkout `logs/` (not `/tmp`) — see AGENTS.md § Conventions.

### Next after Linux calibration: Darwin / Mac CBC (Abbey)

Immediate follow-on once the Linux submission graphs are settled. Prior Mac CBC was opaque; with the I/O-tier map and sorting trivia in hand it should be readable. Metrics differ too (`disk0_MB/s` combined, no `aqu-sz`). Dedicated `cbc` DB + `cbc_data` should help cleanup the same way as Linux.

**Drive ceiling (Abbey M4 Max 2 TB):** lab Blackmagic on Abbey lands around **6738 MB/s** sequential — the figure to expect for this SKU (not ~7 GB/s, not the ~14 GB/s Linux PCIe 5.0 story). The MacRumors “Mac SSD Performance” heatmap agrees on the Pro/Max **2 TB** band: SEQ1M QD8 reads sit ~**6.6 GB/s** across M1–M3 Pro/Max (e.g. 6592 / 6691 / 6682); the M4 Pro/Max 2 TB cell is blank in that grid, so Abbey’s Blackmagic number fills it. Same charts show **writes outrunning reads** on the big internals (SEQ QD8 write often **7.5–8+ GB/s** where read is ~6.6), which is normal for **SLC-reserve** designs. Cache size for this model is often quoted around **~48 MiB SLC** — weak sourcing; order-of-magnitude only. That tiny, unobservable pool is why long marches soften and why trim/cooldown matter (see method notes). Source thread: [Mac Studio M4 Max and SSD Drive Speed](https://forums.macrumors.com/threads/mac-studio-m4-max-and-ssd-drive-speed.2453068/page-2).

![Mac SSD performance heatmaps (seq/random, QD1/QD8) by capacity and Apple Silicon class]({{ '/images/m4-ssd-performance-macrumors.png' | relative_url }})

**Thunderbolt 5 external does not raise that ceiling (one link).** Spec storage path is still PCIe Gen4 ×4 (~64 Gbps → ~6–7 GB/s after overhead); published Mac TB5 enclosure runs (Acasis / Satechi / UGREEN + Gen4–Gen5 blades) cluster in the same **~6.0–6.5 GB/s** Blackmagic band, with rare Amorphous/ATTO spikes near **7 GB/s** — not the ~10 GB/s link marketing number, and not a Linux PCIe 5.0 internal story. Lab confirmation: **friday** (M4 Max MBP, retired from the farm) + **UGREEN 80 Gbps Thunderbolt 5** enclosure (vendor **7000 MB/s** claim / **~6600 MB/s** expected) + lab **SK41 2TB** (rated **7,000 / 6,500** on PCIe 4 hosts) never reached that full SK41 Blackmagic class over TB5; OSM set **2** (`OSM SK41`, tests **32**/**33**, 2025-06) vs set **3** internal **AP2048Z** (test **34**, same week) landed in the same multi-hour neighborhood (SK41 ~5.8 h class, internal ~5.6 h) — useful for capacity / SLC sustainability, not for beating the Mac fabric sequential mark. Same UGREEN+SK41 kit is on-hand now on an **M1 Pro** (enumerates as “Thunderbolt 5 M.2 SSD” but link is **USB4 / 40 Gb/s** — not Abbey’s TB5 path).

**Due diligence on Abbey: dual-TB5 RAID 0 (CBC, not OSM).** Hypothesis: internal ~6.6 GB/s fabric was an unfair ceiling vs Linux multi‑GB/s faces, so a dual rear-TB5 AppleRAID 0 (two UGREEN + SK41, PCI Express ports only) that clears ~10 GB/s Blackmagic might unlock Postgres. RAID 0 is scratch/fragile — throughput probe only.

**Verdict (2026-12-15) — set 41 clean stripe rerun reframes set 40.** Blackmagic on the stripe was real (**W ~11.0 / R ~8.4 GB/s**). Broken set **40** and early reads still said selectr does **not** beat fabric (**41** selectr **~5.6** vs internal **39** **~6.2**) — Postgres stays on the Darwin seq-scan ceiling for heap scans; dual-link headroom does not show up there. **CTAS and CLUSTER do clear the internal drive:** **41** CTAS **~6.5 GB/s** vs **39** **~3.6**, CLUSTER **~7.6** vs **~5.4** (stripe-leg sum). That establishes the SK41 RAID can feed well past the AP2048Z write peak for those stages — so the **soft VACUUM** numbers (**41** **~1.6** vs **39** **~1.7**, walls **726** vs **1022**) are **not** “the external disk is slow.” Platform CBC disk for scan-facing host charts can stay the **internal AP2048Z** (sets **38**/**39**); stripe is the write-headroom / negative-scan document.

**Platform point to explore — Darwin VACUUM ~1.7 GB/s ceiling (tag like slow sorting).** Abbey host-chart VACUUM sits around **1.4–1.7 GB/s** (brew **38** **1.40**, `pg_ctl` **39** **1.74**, stripe **41** **~1.6**) while the same box pushes selectr **~6 GB/s** and stripe CTAS/CLUSTER **past** fabric writes. If Darwin Postgres cannot sustain more than ~**1.7 GB/s** on VACUUM with drive headroom already proven, that is a **platform concern** to document and dissect the same way ClickBench text-sort cliffs became the [collation]({{ '/platform/collation/' | relative_url }}) / brew-locale story — not a CBC knob miss and not “buy a faster SSD.” Queue: isolate single-backend vs parallel VACUUM, `pg_ctl` vs brew, heap-only vs indexed, and whether XNU/per-process I/O scheduling caps maintenance the way utility QoS capped Relations. Write-up home when opened: `docs/platform/` (Darwin sibling) + pointer from this plan.

**Stripe kit — done (2026-12-15).** Weird-hardware window closed: Apple internal was fine for the scan story; stripe only needed to prove write headroom / VACUUM-not-disk. **No brew peer, overnight redo, or whole-cluster-on-stripe** — not worth more kit time. `cbc` + `stripe_18` dropped; dual TB5 SK41 RAID can come off Abbey. (Tablespace runs left WAL on vroot anyway — never a fair full-disk swap.)

**Kit (historical):** `/Volumes/stripe/{17,18,19}`; `stripe_18` on PG **18.6**. Darwin `iostat` needed both legs (`disk5`+`disk7`); single-leg `dd` was half the aggregate.

**pgbent Darwin iostat (fixed for next runs).** Was: `iostat -d -C` without `-n` truncated to three disks (**dropped `disk7`**); parser only labeled two devices; orphan `MB/s` = one SK41 leg; `DISKLIST` ignored on Darwin (`metrics2csv` omitted `--disks`). Now: `DISKLIST` BSD names (Abbey `disk5,disk7`) are passed into `iostat -n …`, header walk labels every `disk*`, Darwin parse does not require Linux-style device tokens on sample rows. Set **40** disk peaks stay historically wrong — use `rel_blks_read`/wall for scans. `cbc-best.sql` still scores busiest **single** device (does not sum RAID legs).

**Abbey (M4 Max, 128 GB) PG18 plan** — Court-shaped selectr sweeps first, then a host-chart CBC peer:

1. **Knob / tier map @ 256** (~2× RAM), durable face (`replica` / `fsync=on`), `CBC_DB=cbc`. Not a full Ver/W/G matrix.
2. On each Darwin I/O tier (**tier 0** `pg_ctl` / **tier 1** `brew services`): build CTAS+VACUUM once, march **`io_workers`** (`MULTI`=workers, gather held at 8), then march **gather** at the worker-phase winner (`MULTI`=gather). Driver: `wl/cbc-selectr-sweep`. Stamp tier in the set name / `SET_NOTE`, not in `MULTI`.
3. Worker ladder default `3 6 8 10 12 16 24 32`; gather ladder `2 4 8 12 16` (Court 42/46 shape). No `pgbent_tune` on Darwin (`SKIP_TUNE=1`).
4. **Host-chart CBC @ 400** after the sweeps — full pipeline (same shape as court/siren/twilight cells), durable face, worker/gather from the winning tier-0 map. Scale **400** so Abbey sits on the same SELECT + CLUSTER chart as the Linux systems. Mac already dominated some memory tests; this cell is where the platform’s **I/O tax** shows.

Tier **0** done (Abbey set **36**, `pg_ctl`): worker ladder climbed through **32** to selectr **~6.3 GB/s** (~**94%** of the **6738 MB/s** Blackmagic-class ceiling); gather at iow=32 was flat (~6.28–6.31). M4 Max here is **12P + 4E = 16** cores — Darwin also tends not to give any single process too much I/O time, so saturating may want on the order of **~2 I/O workers (and gatherers) per core**, which matches why 32 still won. Tier **1** **done** — set **37** (`brew services`): same shape or slightly better, peak **~6.4 GB/s** at iow **32** / gather flat (~6.38–6.41) — brew does **not** soft-cap the selectr peak the way the Relations clamp story suggested. Host-chart CBC @ **400** **done** under **brew** (set **38**, `iow32` / gather **8**, `SKIP_TUNE=1`): selectr **6.32**, select-max **6.11**, INDEX **6.28**, CLUSTER **5.06**, VACUUM **1.40**, CTAS **4.81**. **Tier-0 peer done** (set **39**, `pg_ctl`): selectr **6.20**, select-max **6.19**, INDEX **6.44**, CLUSTER **5.39**, VACUUM **1.74**, CTAS **3.59**. VACUUM is the clearest unclamp lift (**1.40→1.74**); scan stays near the ceiling either way; CTAS softer on tier 0 this pass. Fits the broader Darwin pattern: **single clients doing heavy I/O struggle** (backend write tax / per-process I/O scheduling) even when multi-worker selectr can sit on the ~6.6 GB/s fabric ceiling. Log `/tmp/abbey-cbc-400-pgctl.log`.

### After the version map: champion host → filesystem face

Follow version×worker (and hardware upgrades) until the **highest-throughput Linux system** is identified — likely **siren + SK51 + 9950X** until the **ProArt X870E Creator** box (9950X + farm-known spares such as T705 / FireCuda) lands — see [Farm disks]({{ '/platform/disks/' | relative_url }}) § Live on the farm. That champion is the right edge for **filesystem** diligence (not fio): people otherwise pick FS from simple tests. Mac CBC can run in parallel with waiting on that champion; it does not block the FS face.

Minimum FS comparison on that host — **three scores** per filesystem:

1. **CBC** (seq-scan / mixed-stage mark — full pipeline or the calibrated big-number stages)
2. **OSM most durability overhead** (strictest sync face)
3. **OSM least durability overhead** (fastest write face)

That is a deliberate thin cut of the durability axis (two OSM faces, not all four) layered on the already-tuned version/worker/hardware point — another face of the hypercube, not a new infinite grid. Expand to the other OSM faces only if two filesystems tie or disagree on the thin cut.

## Method notes

- **Backend vs disk peaks:** on these lab boxes a Postgres backend itself rarely sustains much over **~2 GB/s** process I/O in `htop` (tops around **~2.05 GB/s**) — same ceiling for **VACUUM** and **CLUSTER**. Twilight CBC `CLUSTER` “fast seconds” look like ~**0.7 GB/s read + ~0.7 GB/s write ≈ 1.4 GB/s** on the `CLUSTER` PID. Stage peaks well above that (multi‑GB/s `*_wMB/s`) are mostly **cached writes flushing in bulk** (checkpointer / walwriter / kernel writeback), not the backend streaming that rate. Same idea already in [cbc.md]({{ '/workloads/cbc/' | relative_url }}) (“peak seconds are not stage rates” / CTAS write bursts). Read `test_metrics` disk peaks as drive+cache behavior; do not equate them to single-backend throughput.
- **Size margin:** 2× RAM already evades caching for these scans; 3–4× is usual overkill at the top of the range. Do not restart a run to hit an exact GB target.
- **Priming:** after CLUSTER (or any rewrite with data checksums on), the first heap-touching scan may set hint bits and write; keep that cell out of the comparison grid. Prefer priming with `selectr`, not post-index `t02` (bitmap path).
- **Stopping a face:** the medium grid is mapped and the hotspot plateaus under denser spacing, or the edge expansion confirms the boundary. No absolute GB/s target.
- **iselect:** `t06` is **one client, `RUNTIME` seconds** (default 120) — proves the index works. Not a client ladder and not a `SETTIMES` multi-pass.
- **Unobservable SSD write cache (SLC / unused pSLC pool):** from userspace there is no meter for how much of the drive’s fast write cache is left. After a long march, cells soften and look like software regressions; trim helps but does not fully reset that internal state, and nothing in `iostat` names it. OSM already waits between loads (`RECOVERY` / cooldown in `util/repeat-gis`, `wl/osm-durability-faces`) for that reason. **CBC skips cooldown for now** — the documentation series needs to move fast; per-cell `pgbent_tune` trim is the only reset. **Later:** CBC repeats (and any long multi-cell day) should grow a similar cooldown between full pipelines so the second pass is not racing a drained write cache. Twilight **166** is the teaching sample.

## Related code / docs

- Workload: `wl/cbc`, `tests/cbc/cbc-t02-select-max.sql`, `tests/cbc/cbc-t03-selectr.sql`
- Reports: `reports/cbc-best.sql`; Ver/W/G matrix + charts from `submission`: `reports/cbc-vwg.sql`, `reports/cbc-vwg.py` → `docs/images/cbc-vwg.png` plus per-stage `cbc-vwg-{selectr,cluster,vacuum}.png`
- OS helpers: `util/pgbent_tune` (`info` + tune/trim), `util/pgbent_setra`
- Workload docs: [cbc.md]({{ '/workloads/cbc/' | relative_url }})
