---
layout: home
title: Linux standard OS tuning
permalink: /platform/linux/
parent: Platform guides
nav_order: 1
has_children: true
---

# Linux standard OS tuning

pgbent’s Linux hosts re-apply a small set of OS settings after every boot via [`util/pgbent_tune`](https://github.com/gregs1104/pgbent/blob/main/util/pgbent_tune), usually from `util/newgis`. None of these persist across reboot on their own (CPU governor and `read_ahead_kb` are runtime; NVMe coalescing is not saved to the drive). That is intentional: the same script is the checklist.

| Setting | What pgbent does | Why |
|---------|------------------|-----|
| CPU frequency governor | `performance` via `cpupower` | Avoid frequency scaling noise in timed runs |
| Block device read-ahead | `blockdev --setra 4096` (→ `read_ahead_kb=2048`) | Buffered Postgres needs OS readahead; zero is a special case that starves miss paths |
| NVMe interrupt coalescing | `nvme set-feature -f 8 -V 0` when `nvme-cli` is present | OEM defaults can hold every low-queue-depth read for 100 µs — see [NVMe coalescing]({{ '/platform/nvme-coalescing/' | relative_url }}) |
| TRIM | `fstrim -av` | Keep SSD free space honest between OSM cycles. Hold time is drive-dependent — see [TRIM](#trim) |

`pgbent_tune info` reports the current state without changing anything: CPU governor, per-device read-ahead, each NVMe drive's negotiated PCIe link (from sysfs), the physical to logical volume mapping (`lsblk`, plus LVM, device mapper and software RAID when present), and last — when permitted — `smartctl -i` drive identity and NVMe interrupt coalescing. Sysfs/`lsblk` need no root, so `util/pgbent_tune info` from a checkout works unprivileged; the script then probes whether it can query a block device and, if not, prints one note and skips the privileged tail. `benchwarmer` still calls the installed `sudo pgbent_tune info` so each test's `pg_settings.txt` gets the full report, but only when `/usr/local/bin/pgbent_tune` carries the `pgbent_tune-supports: info` marker — an older installed copy ignores arguments and would tune instead. After updating the repo copy, install it again on each host the way the script header describes.

Page-cache writeback (`vm.dirty_*`) is separate from this boot script — see [Linux pdflush / writeback]({{ '/platform/linux-pdflush/' | relative_url }}) and the measured [Linux dirty memory]({{ '/platform/linux-dirty-memory/' | relative_url }}) study.

## Read-ahead

Classic Postgres lore ties readahead to **sequential scans**. That case was measured in Greg’s 9.0 PG book; public comparative work has been thin since. pgbent’s standard `setra 4096` has been the lab default since its 2010 start.

CBC `selectr` on **court** (arm64 DGX Spark, set **41**, 400 GB heap) is a clear modern seq-scan example: ascending then descending `read_ahead_kb` both peak at **2048**, with ~20% more peak GB/s than 128 and a fall-off again at 4096/8192.

![NVIDIA P4242 CBC selectr: OS read-ahead ladder (peak and avg NVMe GB/s)]({{ '/images/cbc-readahead-court.png' | relative_url }})

Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR="$PWD/.matplotlib-cache" .venv-graph/bin/python reports/cbc-readahead-court.py`

Newer evidence on a **scattered** index→heap pattern (`select-scatter-64`, the Relations miniature):

- On **court** (NVIDIA DGX Spark), `read_ahead_kb=0` roughly **halved** select-scatter-64 throughput vs 128/2048, both cold and hot, before and after the coalescing fix. 128 vs 2048 was flat. So “some readahead” matters even when the access pattern does not look like a seqscan; **zero** is the dangerous setting.
- On **twilight** (x86), a public `read_ahead_kb` ladder (sets **134–139**) shows the same shape: RA=0 soft (~¾ of 128+); **128 through 16384 flat**. A fixed contiguous-64 contrast (legacy sets **140–145**, formerly `select-range` / briefly `select-contig`) was flat with only a mild RA=0 dip — enough to show readahead still matters on a range walk, but the scaled `select-range` MULTI ladder is the better instrument for that pattern now.

**OSM planet load (twilight, durable)** closes the classic sequential / bulk-write story. Same face as the PG19 durable cell, but with `read_ahead_kb=0` for the whole run (set **146**) vs the lab default **2048** (set **121**):

| cell | hours | OSM score | overall kNodes/s | index kNodes/s | rel/s |
|------|------:|----------:|-----------------:|---------------:|------:|
| RA=2048 (121) | 5.43 | 1040 | 553 | 296 | 3849 |
| RA=0 (146) | 5.84 | 686 | 513 | 187 | 3440 |

Score drops by about a third. Most of the hit is **index build** (296→187); Relations only softens. On a fast NVMe x86 box, leaving RA at zero is not free for buffered Postgres loads.

**Practical rule:** do not leave Postgres volumes at array- or desktop-defaults of RA=0 because NTFS or interactive clients preferred that. Prefer on the order of pgbent’s 2048 KB unless you have measured otherwise. Isolation tables: [ARM random read vs x86]({{ '/studies/arm-random-read-vs-x86/' | relative_url }}).

## CPU governor

Timed benchmark and power comparisons assume the CPUs stay in `performance`. Mixing governors across a grid is a common false regression.

## TRIM

pgbent’s Linux database filesystems are `ext4` mounted without the `discard` option. Deletes, including `dropdb`, free extents and leave TRIM for later. [`util/pgbent_tune`](https://github.com/gregs1104/pgbent/blob/main/util/pgbent_tune) then runs `fstrim -av`, and the weekly `fstrim.timer` does the same walk. CBC starts with that trim so leftover drive state stays out of the CTAS, index, and CLUSTER rates.

The Linux bench hosts share that mount policy:

| Host | Database filesystem | Mount options |
|------|---------------------|---------------|
| **twilight** | `/fury1` `ext4` | `rw,relatime,errors=remount-ro` |
| **court** | `/` `ext4` | `rw,relatime,errors=remount-ro` |
| **siren** | `/sk51` `ext4` | `rw,relatime,errors=remount-ro,stripe=256` |

Twilight and court mount options were read live with `findmnt`. Siren’s options come from the `mount` dump that `benchwarmer` writes into each test’s `pg_settings.txt` (siren tests **3764–3766**).

Hold time follows the drive. Court’s Samsung finishes `pgbent_tune` for about **1.5 TiB** in about a minute. Twilight’s Fury G5 holds the same size for about **6.5–7 minutes**. Weekly twilight `fstrim` of the three Fury mounts has taken **6–29 minutes** on the multi-TiB walks since October. Both drives advertise a **2 TiB** max discard (`/sys/block/nvme*/queue/discard_max_bytes`).

### How the times were measured

These are wall-clock spans from existing farm logs. `fstrim -v` reports the free space it issued discard for; that is usually the filesystem’s current free map, so a later pass can report nearly the same TiB again.

| What | Source | How the span was taken |
|------|--------|------------------------|
| Court CBC prep, **1.5 TiB** in **62 s** | court `logs/pgbent.log` | `pgbent_tune start` `2027-01-01T01:27:34+0000` to `pgbent_tune done` `01:28:36`, with `/: 1.5 TiB … trimmed` on `/dev/nvme0n1p2` |
| Twilight CBC prep, **1.5 TiB** in **6m22s** | twilight `logs/twilight-cbc-19-8-12.log` | `2026-12-13T15:51:59-0500` start to `15:58:21` done; `/fury1: 1.5 TiB` on `/dev/nvme0n1p1` |
| Twilight CBC prep, **1.6 TiB** in **6m57s** | same log, **1h40m** later | `17:38:02` start to `17:44:59` done; `/fury1: 1.6 TiB` |
| Twilight weekly walks, **6–29 min** | `journalctl -u fstrim.service` on twilight, 2026-10-12 through 2026-12-31 | systemd `Starting fstrim.service` to `Finished fstrim.service`. Shortest multi-TiB walk **6m21s** (24 Dec); longest **29m04s** (22 Oct). 7 Dec was a **39 s** leftover pass after the 6 Dec walk |
| Weekly CPU time, a few seconds | same journal, `Consumed … CPU time` | e.g. **7.457 s** CPU on the 31 Dec **6m54s** walk |

`pgbent_tune` also sets the governor, read-ahead, and NVMe coalescing before `fstrim -av`. Those steps take seconds; the minutes sit in `fstrim`. The results database does not store trim duration.

A full page still needs `discard` toggled on twilight versus the rest of the Linux farm, and a filesystem other than `ext4` is a separate experiment. Those wait until the CBC baseline grid is solid.

## How this relates to Direct I/O / AIO

Oracle-oriented storage guides often assume **Direct I/O**, where the database owns prefetch and a dumb array is fine. Stock Postgres is still mostly on the **buffered** path: the OS readahead and completion behavior are part of the database’s miss latency. Until AIO and related work fully own that path on bare metal, these Linux knobs remain first-line checks — not trivia next to block alignment.

## Multi-socket / NUMA (planned)

Single-socket farm boxes never needed a NUMA chapter. **`super`** (2× EPYC 7702) is the first quiet 2S host where locality, interleave, and where pgbench workers sit can be measured instead of cited from unreliable multi-socket TPS write-ups. Early prepared SELECT peaks already trail a tuned desktop despite far more cores — that is the prompt, not the conclusion. Tracked under [Documentation backlog]({{ '/plans/documentation/' | relative_url }}) § Linux NUMA on multi-socket.
