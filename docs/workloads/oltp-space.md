---
layout: home
title: OLTP Space
permalink: /workloads/oltp-space/
nav_order: 1
parent: Workloads
---

# OLTP Space

pgbent treats each test as a point in **OLTP Space**: the range of database work that storage, memory, and the server actually have to carry. A **test set** holds configuration constant while one part of that space is explored. What people call parameter tuning is cutting that space and looking for edges.

The original grid was **scale × clients**. Later studies added durability, parallel workers, checkpoint spread, and read/write mix. Five axes is too many to spin as one object, so the drawing is **2 + 3**: two axes stay the outer board, and the other three sit on an **iso cube** inside each cell. The cube is an isometric projection with a hex silhouette. Each pair of those inner axes is a **face**.

![CBC iso cube (starter) — high scale × low concurrency]({{ '/images/cbc-iso-cube-starter.png' | relative_url }})

This starter cube is the [CBC]({{ '/workloads/cbc/' | relative_url }}) cell: high scale × low concurrency held fixed. The three inner axes are write mix, durability, and the parallel Ver/W/G ladder. The three faces are write% × durability, write% × parallel, and durability × parallel. Later heat maps on this page flatten those faces into grids.

After enough of the space had been mapped, the database view and the storage view landed on the same model. CBC is the proof: one pipeline walks several storage axes while the database knobs stay the OLTP Space faces.

## Database view

The dominant faces spell **ACIDS**: **Atomicity, Consistency, Isolation, Durability, Size**. That is the ACID ranges plus **size**, spoken as workload behavior:

<style>
img { max-width: 100%; height: auto; }
.oltp-board { display: table; border-collapse: collapse; margin: 1rem 0 1.5rem; width: auto; max-width: 100%; }
.oltp-board th, .oltp-board td {
  border: 1px solid #6e7781;
  padding: 0.7rem 0.75rem;
  text-align: center;
  min-width: 6.2rem;
  height: 3.4rem;
  vertical-align: middle;
  white-space: nowrap;
}
.oltp-board th { background: #f6f8fa; font-weight: 600; }
.oltp-board td.axis, .oltp-board th.axis {
  text-align: right;
  font-weight: 600;
  background: #f6f8fa;
  min-width: 7.2rem;
  white-space: normal;
}
.oltp-board th.axis {
  text-align: center;
}
.oltp-board th.scale {
  text-align: center;
  height: auto;
  padding-top: 0.45rem;
  padding-bottom: 0.45rem;
}
.oltp-board td.space {
  font-weight: 600;
  white-space: normal;
  line-height: 1.25;
}
.oltp-grid { display: table; border-collapse: collapse; margin: 1rem 0 1.5rem; width: 100%; }
.oltp-grid th, .oltp-grid td {
  border: 1px solid #6e7781;
  padding: 0.5rem 0.55rem;
  vertical-align: middle;
  text-align: left;
  white-space: normal;
}
.oltp-grid th { background: #f6f8fa; font-weight: 600; text-align: center; }
.oltp-grid td.num { text-align: right; white-space: nowrap; }
.oltp-grid th.num { text-align: right; }
.oltp-grid td.stage { font-weight: 600; }
</style>

<table class="oltp-grid">
  <thead>
    <tr>
      <th>Face</th>
      <th>What it measures</th>
      <th>Typical knobs</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="stage">Atomicity: Batch</td>
      <td>How much work is issued before the system must settle</td>
      <td>Transaction or scatter batch, <code>work_mem</code>, <code>checkpoint_timeout</code>, <code>max_wal_size</code>, read-ahead / <code>MULTI</code></td>
    </tr>
    <tr>
      <td class="stage">Consistency</td>
      <td>Whether keys and indexes stay true while writers change the data</td>
      <td>Index count, primary keys, fillfactor / HOT, foreign keys. pgbench <code>INSERT</code> has no indexes; <code>UPDATE</code> has one</td>
    </tr>
    <tr>
      <td class="stage">Isolation: Concurrency</td>
      <td>How many independent actors hit the system, and how parallel workers coordinate</td>
      <td><code>tests.clients</code>, queue depth, workers, gather, ClickBench parallel depth</td>
    </tr>
    <tr>
      <td class="stage">Durability</td>
      <td>What must be on disk before the next step trusts the result</td>
      <td><code>wal_level</code>, <code>fsync</code>, <code>synchronous_commit</code></td>
    </tr>
    <tr>
      <td class="stage">Size: Scale</td>
      <td>Working-set size against memory</td>
      <td><code>tests.scale</code>, database size. ClickBench is low scale because the dataset fits in RAM on the standard XL hardware of the farm; on smaller memory systems it's instead high scale</td>
    </tr>
  </tbody>
</table>

pgbench `INSERT` appends to `pgbench_history`, which has no indexes, so that grid has no Consistency work to keep true. pgbench `UPDATE` changes `pgbench_accounts` through `aid`, the table's one primary-key index; low and high client counts both have to leave that index consistent with the heap. I/O tier and `OSMNODECACHE` stay test shape cuts, like CBC write% and SELECT latency.

Analytics sit in other spaces when the question is query shape alone. ClickBench still belongs on this board because storage sees a real working set, a real mix, and a real duration. Platform quirks such as ClickBench collation stay off the big board.

The founding method is older than the five names. Map a workload grid, run each cell three to five times, and graph means. The first axes were scale × clients: size × concurrency. Anything captured to a text file and imported can become an axis or a plotted metric later. Power sampling normalized across hardware is the modern example.

## Storage Model

The same space can be read from the drive. Storage sees five workload characteristics:

1. **Workload size versus memory available** — whether the working set fits, spills, or streams
2. **Client concurrency** — how many independent request streams arrive
3. **Read versus write mix** — sequential read, mixed rewrite, or pure write
4. **Short transactions versus long analytic queries** — a point lookup versus a scan, sort, or table rewrite that occupies the device for minutes
5. **Data locality spread** — sequential heap order, random index-to-heap fetches, or a hot cached range

Size versus memory is **scale**. Client count is **concurrency**. Those two axes are shared, which is why the outer board is still scale × concurrency.

The other three storage axes are how the remaining OLTP Space faces show up on disk:

<table class="oltp-grid">
  <thead>
    <tr>
      <th>Storage axis</th>
      <th>Lands on</th>
      <th>Why</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="stage">Read versus write mix</td>
      <td>Regression test face, often with <strong>durability</strong></td>
      <td>Mix changes what the device is asked to do. Durability changes how much WAL and flush ride along with those writes</td>
    </tr>
    <tr>
      <td class="stage">Short transactions versus long queries</td>
      <td><strong>Batch</strong>, and the test shape itself</td>
      <td>A short SELECT is a latency stack. A CBC <code>CLUSTER</code> or an OSM load is a long batch that fills checkpoints</td>
    </tr>
    <tr>
      <td class="stage">Data locality spread</td>
      <td>Test shape <strong>parallelism</strong>, cache, and I/O class</td>
      <td>Sequential scans want workers and read-ahead. Random fetches want coalescing and queue depth. A clustered index range wants neither once the pages are hot</td>
    </tr>
  </tbody>
</table>

That is the join. Mapping OLTP Space from the database side and mapping what storage sees are two routes through one model.

## Named corners

Five regression tests already occupy distinct spots. Each is a bite-size unit of the same space. The outer board is scale × concurrency. High scale × high concurrency is **Analytics Space →**: a different space to map. Other empty cells stay empty until something else lands there.

<table class="oltp-board">
  <thead>
    <tr>
      <th class="axis" rowspan="2">concurrency<br>↓</th>
      <th class="scale" colspan="3">← scale →</th>
    </tr>
    <tr>
      <th>low</th>
      <th>medium</th>
      <th>high</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="axis">low</td>
      <td>ClickBench</td>
      <td><a href="{{ '/studies/arm-random-read-vs-x86/' | relative_url }}">select-64</a></td>
      <td><a href="{{ '/workloads/cbc/' | relative_url }}">CBC</a></td>
    </tr>
    <tr>
      <td class="axis">medium</td>
      <td>&nbsp;</td>
      <td>&nbsp;</td>
      <td><a href="{{ '/workloads/osm' | relative_url }}">OSM</a></td>
    </tr>
    <tr>
      <td class="axis">high</td>
      <td><a href="{{ '/workloads/select/' | relative_url }}">SELECT</a></td>
      <td>&nbsp;</td>
      <td class="space">Analytics Space →</td>
    </tr>
  </tbody>
</table>

<table class="oltp-grid">
  <thead>
    <tr>
      <th>Outer cell (scale × concurrency)</th>
      <th>Regression Test</th>
      <th>What storage sees</th>
      <th>Inner faces</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="stage">Low × low</td>
      <td>ClickBench</td>
      <td>In-memory analytic queries, low client count, long sorts and aggregates</td>
      <td>batch (<code>work_mem</code>) · durability · parallelism</td>
    </tr>
    <tr>
      <td class="stage">Low × high</td>
      <td><a href="{{ '/workloads/select/' | relative_url }}">pgbench SELECT</a></td>
      <td>Small working set, many short lookups, cache-local after warmup</td>
      <td>batch · latency · cache</td>
    </tr>
    <tr>
      <td class="stage">Medium × low</td>
      <td><a href="{{ '/studies/arm-random-read-vs-x86/' | relative_url }}">select-64</a></td>
      <td>One client, random index-to-heap spread, short batches</td>
      <td>batch · latency · I/O class</td>
    </tr>
    <tr>
      <td class="stage">High × low</td>
      <td><a href="{{ '/workloads/cbc/' | relative_url }}">CBC</a></td>
      <td>Heap larger than RAM, one client, mix walked stage by stage</td>
      <td>write% · durability · parallelism</td>
    </tr>
    <tr>
      <td class="stage">High × medium</td>
      <td><a href="{{ '/workloads/osm' | relative_url }}">OSM</a></td>
      <td>Planet-class load, mixed read/write, checkpoint-shaped writes</td>
      <td>batch (checkpoints) · durability · parallelism</td>
    </tr>
    <tr>
      <td class="stage">High × high</td>
      <td>Analytics Space</td>
      <td>Data Warehouses and Lakes, and extremely high concurrency examples that must use caching</td>
      <td>cache</td>
    </tr>
  </tbody>
</table>

Scale here is working-set pressure against RAM. A ClickBench database can be many gigabytes and still sit on the low-scale edge when it fits in memory on the standard XL hardware of the farm; on smaller memory systems it's instead high scale. CBC at 400 GB on a host with about 128 GB RAM is high scale because every stage either writes fresh files or rereads pages the previous stage pushed out.

## How a study cuts the space

A **study** in pgbent is a published campaign of [test sets]({{ '/introduction/' | relative_url }}) that maps one question through this space. Most of the configuration stays pinned; the knobs under comparison move; each cell is run a few times and reported as a mean. Release snapshots such as [PostgreSQL 18]({{ '/results-summary/pg18/' | relative_url }}) keep those cuts as study tables. A study maps only a chunk of the space for the storage under test.

Slice a 2D face at medium spacing, and often vary a third parameter slowly across faces. Review the grid for hotspots, then turn up detail only there. When the interesting cells sit on the edge of the grid, expand that edge rather than densifying the whole face. That is the process that found the NVIDIA CPU peak and the select-pages / select-range peak.

![pgbench SELECT - top sockets/prepared by platform]({{ '/images/select-leaderboard-faces.png' | relative_url }})

The SELECT client ladder is the founding concurrency cut. The NVIDIA P4242 dense fill around `nproc` is the edge that a power-of-two-only grid would have missed: climb through 19, spike at 20, then collapse. See the [SELECT performance notes]({{ '/leaderboards/select-performance-power/' | relative_url }}).

Crosstabs remain the working artifact. A heat map is the same grid with color, for readers who do not light up peaks on a number scan. Every study maps a chunk of the space for the storage under test.

CBC cuts the inner faces of the high-scale × low-concurrency corner: write% × parallel, write% × durability, and durability × parallel. Scores are peak GB/s. The charts below are drawn from the local results database (`reports/cbc-iso-faces.sql`); a dash is a tick that is not in this copy yet.

![CBC iso faces — NVIDIA P4242 (court)]({{ '/images/cbc-iso-faces-court.png' | relative_url }})

The NVIDIA P4242 copy holds the durable Ver/W/G ladder **16/-/8**, **18/3/8**, **18/12/16**, plus the **18/3/8** `minimal`/`fsync=off` cell. `selectr` stays near the read ceiling. `VACUUM` and `CTAS` move when durability drops.

![CBC iso faces — R5 9600X (siren)]({{ '/images/cbc-iso-faces-siren.png' | relative_url }})

The R5 9600X copy holds **17/-/8**, **18/3/8**, and **19/8/8**. Gather-**16** cells are gone from this copy: those sets labeled gather **16** while `max_parallel_workers` stayed **8**, so they never ran a 16-wide scan. The durability tax is again clearest on the write stages.

![CBC iso faces — i5-13600K (twilight)]({{ '/images/cbc-iso-faces-twilight.png' | relative_url }})

The i5-13600K copy holds the full Ver/W/G ladder on both durability faces: **17/-/8**, **18/3/8**, **18/8/8**, **18/8/12**, **18/12/8**, **19/8/12**, **19/12/8**, **19/12/12**, and **19/12/16**. `selectr` peaks at **13.2** GB/s on **17/-/8**; the other cells sit mostly in the 10–11 GB/s band.

This host re-proves the OSM result: durability barely moves the score. PG19 OSM is **4.78 h** fast and **5.03 h** durable. On the CBC grid, `replica`/`fsync=on` `VACUUM` leads `minimal`/`fsync=off` on every Ver/W/G tick, and `CLUSTER` leads on six of nine. Tick-to-tick spread on those stages is larger than the `fsync`+WAL gap. `selectr` stays within **0.2** GB/s across the two durability faces. The Fury G5 bench drives keep this write work in the same band either way.

Regenerate: `MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-iso-faces.py`

## CBC as the demonstration

CBC holds the outer cell at **high scale × low concurrency**: scale 400, about 400 GB of heap, one client, database larger than RAM. Inside that cell the stages walk the storage axes while durability and parallelism stay the tunable faces.

Write mix is measured as disk write share after WAL is removed (`reports/rw-ratio.sql`). Durable host-chart runs on three platforms agree:

<table class="oltp-grid">
  <thead>
    <tr>
      <th>Stage</th>
      <th>What the drive sees</th>
      <th class="num">NVIDIA P4242 set 55</th>
      <th class="num">i5-13600K set 166</th>
      <th class="num">R5 9600X set 130</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="stage"><code>selectr</code></td>
      <td>Cold sequential read</td>
      <td class="num">0.1% write</td>
      <td class="num">0.0%</td>
      <td class="num">0.0%</td>
    </tr>
    <tr>
      <td class="stage"><code>CREATE INDEX</code></td>
      <td>Scan, then index write</td>
      <td class="num">21.1%</td>
      <td class="num">21.4%</td>
      <td class="num">22.4%</td>
    </tr>
    <tr>
      <td class="stage"><code>CLUSTER</code></td>
      <td>Read old heap and index, write both again</td>
      <td class="num">42.2%</td>
      <td class="num">42.1%</td>
      <td class="num">42.3%</td>
    </tr>
    <tr>
      <td class="stage"><code>VACUUM (FREEZE)</code></td>
      <td>Read the heap, rewrite every page</td>
      <td class="num">49.7%</td>
      <td class="num">49.3%</td>
      <td class="num">51.4%</td>
    </tr>
    <tr>
      <td class="stage"><code>CREATE TABLE AS</code></td>
      <td>Fresh write of a new table</td>
      <td class="num">100%</td>
      <td class="num">100%</td>
      <td class="num">100%</td>
    </tr>
  </tbody>
</table>

`CREATE INDEX` sits between the scan and `CLUSTER`. It stays off the highlight faces because it ranks platforms the same way `CLUSTER` does, and because its peak hides the 21%: the read scan and the index write arrive in separate phases. The four published mix ticks are `selectr` 0%, `CLUSTER` 45%, `VACUUM` 50%, `CTAS` 100%.

The same NVIDIA P4242 set 55 run shows the other storage axes on that one pipeline. The NVIDIA P4242 system has 119 GB RAM. Peaks below are the best second on the database disk.

<table class="oltp-grid">
  <thead>
    <tr>
      <th>Stage</th>
      <th class="num">Mix</th>
      <th class="num">Disk read</th>
      <th class="num">Wall time</th>
      <th class="num">Peak</th>
      <th>Locality</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td class="stage"><code>selectr</code></td>
      <td class="num">0.1% write</td>
      <td class="num">1,436 GB</td>
      <td class="num">152 s</td>
      <td class="num">10.9 GB/s read</td>
      <td>Cold sequential heap, larger than RAM</td>
    </tr>
    <tr>
      <td class="stage"><code>CREATE INDEX</code></td>
      <td class="num">21% write</td>
      <td class="num">552 GB</td>
      <td class="num">362 s</td>
      <td class="num">10.4 GB/s</td>
      <td>Full scan, then a written index</td>
    </tr>
    <tr>
      <td class="stage"><code>CLUSTER</code></td>
      <td class="num">42% write</td>
      <td class="num">1,508 GB</td>
      <td class="num">3,262 s</td>
      <td class="num">11.2 GB/s</td>
      <td>Long rewrite; new file nodes kill the old cache</td>
    </tr>
    <tr>
      <td class="stage"><code>VACUUM (FREEZE)</code></td>
      <td class="num">50% write</td>
      <td class="num">480 GB</td>
      <td class="num">2,327 s</td>
      <td class="num">4.0 GB/s write</td>
      <td>Whole-heap read and rewrite</td>
    </tr>
    <tr>
      <td class="stage"><code>CTAS</code></td>
      <td class="num">100% write</td>
      <td class="num">0</td>
      <td class="num">1,691 s</td>
      <td class="num">5.6 GB/s write</td>
      <td>Fresh pages, one generating process</td>
    </tr>
    <tr>
      <td class="stage">indexed <code>max()</code></td>
      <td class="num">cached</td>
      <td class="num">2 GB</td>
      <td class="num">120 s</td>
      <td class="num">1.2 GB/s</td>
      <td>After <code>CLUSTER</code> the matching rows are one range; repeats stay in cache</td>
    </tr>
  </tbody>
</table>

Read down that table as the Storage Model:

- **Size versus memory.** 400 GB of heap on 119 GB RAM. `selectr` moves 1.4 TB from disk. The indexed lookup moves 2 GB.
- **Concurrency.** One client. Concurrent scans of one large table share reads and the worker pool, so a client sweep of that scan is a different measurement.
- **Read versus write mix.** 0% → 42% → 50% → 100%. Peak rate follows the mix. The cold scan and `CLUSTER` sit near the drive ceiling. Pure `CTAS` write is lower because one process generates the rows.
- **Short versus long.** `selectr` finishes in about two and a half minutes. `CLUSTER` occupies the device for 54 minutes. Those are different storage jobs even though both are “CBC.”
- **Locality.** `selectr` is a cold sequential walk. The indexed `max()` is a tight range that fits in cache after the first seconds.

The database view of the same run is the other half of the join. NVIDIA P4242 set 55 is durable (`wal_level=replica`, `fsync=on`) with PG18 `io_workers=12` and gather 16: **durability** and **parallelism** held, mix walked. The NVIDIA P4242 iso faces then free those two knobs. `selectr` stays near the read ceiling across the worker ladder. `CTAS` and `VACUUM` move when durability drops from `replica`/`fsync=on` to `minimal`/`fsync=off`. Mix is what storage sees. Durability and parallelism are what the database view uses to explain why the same mix scores differently.

That is why CBC is the demonstration. A SELECT grid maps size × concurrency. An OSM load maps checkpoint batch and durability. CBC, in one ordered pipeline, shows that the storage characteristics and the OLTP Space faces are the same model.
