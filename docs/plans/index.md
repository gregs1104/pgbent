---
layout: home
title: Development plans
permalink: /plans/
nav_order: 30
has_children: true
---

# Development plans

Living roadmaps for in-progress work. Aimed at maintainers and coding agents; not part of the public [getbent.io](https://getbent.io) tutorial flow.

## Plans

| Plan | Summary |
|------|---------|
| [documentation.md](documentation.md) | Backlog of pgbent areas worth documenting |
| [goals.md](goals.md) | Multi-year project direction (not active by default) |
| [plotting.md](plotting.md) | gnuplot → Python migration (project-wide) |
| [metview.md](metview.md) | Per-run metrics grapher |
| [results-snapshot.md](results-snapshot.md) | Export Streamlit studies to static docs snapshots (PG18, …) |
| [pgbench-select.md](pgbench-select.md) | Phoronix-comparable SELECT cells + package power |
| [clickbench.md](clickbench.md) | ClickBench faces; AMD cell + Darwin Q14 profile next |
| [seq-scan-reads.md](seq-scan-reads.md) | Optimizing Seq Scan Reads — Linux (twilight x86, court arm64) |
| [query-log.md](query-log.md) | Collect `jsonlog` events into `test_log_data` for pgtune's Query Log panel |

## Plan types

| Type | File | Purpose |
|------|------|---------|
| Documentation | [documentation.md](documentation.md) | Topics to write for the docs site when time allows |
| Long-term goals | [goals.md](goals.md) | Directional ambitions; not active work by default |
| Implementation | [plotting.md](plotting.md), [metview.md](metview.md), [results-snapshot.md](results-snapshot.md), [pgbench-select.md](pgbench-select.md), [clickbench.md](clickbench.md), [seq-scan-reads.md](seq-scan-reads.md), [query-log.md](query-log.md) | Code to build or migrate |

Agent entry point: [AGENTS.md](../../AGENTS.md) at the repository root.
