---
layout: home
title: Platform guides
permalink: /platform/
nav_order: 21
has_children: true
---

# Platform guides

The [Tuning Model]({{ '/model/' | relative_url }}) covers PostgreSQL GUCs that respond predictably to pgbent workloads. **Platform guides** cover the layer underneath: OS I/O class, device read-ahead, NVMe firmware defaults, how the server process is started, and locale/collation pins. Those knobs are easy to leave at desktop or SAN defaults and then blame on Postgres.

Taken together they are becoming a **reviewer’s guide** to testing PostgreSQL performance: what to fix on the host before you trust numbers, which faces to run, and how to read Mac vs Linux vs AMD splits when the platform is honest. The long-term shape is someone checks out pgbent, lets an agent run for a few days, and gets **SELECT / OSM / select-64 / ClickBench / collate-bench** results comparable to the published reference cells — not a pile of one-off shell lore.

Think of vendor NAS runbooks (EMC and friends) that publish database-oriented storage settings — except here the evidence is public, measured on named hosts, with scripts you can re-run. Isolation write-ups that feed this section live under [Studies]({{ '/studies/' | relative_url }}).

## Start here

- [New farm server]({{ '/platform/new-farm-server/' | relative_url }}) — agent SSH, sudo helpers, results DB, `config` delta, first smoke (`super` onboarding)
- [Farm disks]({{ '/platform/disks/' | relative_url }}) — PCIe generation and rated sequential speeds for drives used on the farm
- [Linux standard OS tuning]({{ '/platform/linux/' | relative_url }}) — what `pgbent_tune` applies after every boot, and why
  - [dirty memory]({{ '/platform/linux-dirty-memory/' | relative_url }}) and [pdflush / writeback]({{ '/platform/linux-pdflush/' | relative_url }})
- [NVIDIA DGX Spark]({{ '/platform/dgx-spark/' | relative_url }}) platform review — court: coalescing + mixed-core SELECT grid, power (`spark_hwmon` / spbm), NIC EEE / ASPM
  - [NVMe interrupt coalescing]({{ '/platform/nvme-coalescing/' | relative_url }})
- [macOS LaunchAgent I/O class]({{ '/platform/darwin/' | relative_url }}) — Homebrew `brew services` utility clamp
- [Database collation pins]({{ '/platform/collation/' | relative_url }}) — builtin `C.UTF-8` / `C` / ICU for ClickBench and OSM creates

The full ARM miss isolation case (select-scatter-64, Relations, court vs twilight vs Abbey) is the [ARM random read vs x86]({{ '/studies/arm-random-read-vs-x86/' | relative_url }}) study.
