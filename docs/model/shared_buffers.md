---
layout: home
title: shared_buffers
permalink: /model/shared_buffers
parent: Tuning Model
nav_order: 21
---

# shared_buffers

Postgres nails down a dedicated chunk of shared memory at startup time to hold its `shared_buffers` page cache.  Standard tuning practice makes this 1/4 of total memory in mid sized (4GB - 128GB of RAM) servers.

New pages are created in the buffer cache then written.  Reads of pages already there are counted as Hits.  Misses go to the OS page cache, which will either return the page from its memory--PG cache miss, OS cache hit--or send a read to storage, when neither cache has a copy.

Databases need a robust Cache Replacement Policy deep in their core.  The current one in PG, a [Clock Sweep](https://en.wikipedia.org/wiki/Cache_replacement_policies#Clock_with_adaptive_replacement_(CAR)) method, was never built to be the *best* solution.  It came out of a [triage commit](https://www.postgresql.org/message-id/9533.1105991326%40sss.pgh.pa.us) to remove a better but patent encumbered one, followed by single development cycle rework in the [next version](https://www.postgresql.org/docs/9.3/release-8-1.html), to avoid the foundational patents limiting what the PG community could do.

PG servers work best when their working set all fits in RAM.  That means servers running in the optimal zone will not be reading that much from actual storage.  They'll be doing a lots of page transfers from the OS Cache to Postgres, then writing changes.  Modern processors usually have hardware acceleration for memory moves, which make that style of read and write path performant.

## 1/4 RAM size recommendation

There are two main scalability limits to large amount of `shared_buffers`.  The database doesn't get faster and faster just because it's given more memory to work with.  PG advice has long recommended the idea of using 1/4 of RAM for `shared_buffers`, with 40% as the usual recommended ceiling.  On my 128GB OSM test server results, 25%/32GB gives good caching with low overhead.

![OSM load vs shared_buffers]({{ '/images/shared-buffers-osm.png' | relative_url }})

Twilight set **98** (PostgreSQL **16.3**, i5-13600K, ~128 GB RAM): durable OSM loads at `shared_buffers` **1 / 32 / 48 GB**. Median throughput steps up from the 1 GB false valley through the ¼-RAM **32 GB** cell; **48 GB** (~38% of RAM) is still faster. The lab standardized on 48 GB after this study; later majors did not re-sweep the knob. Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR="$PWD/.matplotlib-cache" .venv-graph/bin/python reports/shared-buffers.py`.

Increase it to 38%/48GB and it gets faster.  But the CPU overhead of running the buffer cache makes that and higher values less efficient.   Eviction from the cache with the simple Clock Sweep method requires multiple passes over the entire pool before something gets removed.  Obtaining locks on the buffer cache structures, with full database sementics, that adds overhead too.

Larger values ultimately take too much from the OS read cache as well.  There is some worst case pathological behavior possible with both PG and Linux's cache designs.  The diversity to page evication logic of combining both PG's reference counting and the OS's LRU approach triages some of those.

## Buffer cache internals

End-of-run `pg_buffercache` snapshots roll up into a few numbers that are easy to watch: **average usagecount** (how hard the clock-sweep pins are held), **% dirty**, and **% unused** (empty slots — evidence `shared_buffers` is oversized). Relation-level detail is there when you need it; the submission/summary views keep the two cache-content signals next to throughput.

![Buffer cache usage count vs working-set size]({{ '/images/shared-buffers-usage.png' | relative_url }})

Rising set **65** (Ryzen 5950X, ~48 GB `shared_buffers`, pgbench SELECT at 128 clients): database size stepped from ~1.5 GB through 1 TB. While the hot index fits in cache, `pgbench_accounts_pkey` usagecount sits at the clock maximum (**5**). As the working set outgrows `shared_buffers`, both whole-cache and index usage fall in step with hit rate. Regenerate: `MPLBACKEND=Agg MPLCONFIGDIR="$PWD/.matplotlib-cache" .venv-graph/bin/python reports/shared-buffers-usage.py`.

The size of the buffer cache doesn't have a single simple feedback tuning loop.  Useful, effective `shared_buffers` values are normally above an average usage count of **2.5**.  When you see that, the database might improve further with an increment more `shared_buffers`.  When the buffer cache isn't effective anymore, average usage count drops below **1** — there you might lower `shared_buffers` and let the OS handle more of the work.  Sometimes though a very low usage count is a clue `shared_buffers` is extremely undersized, and a large increase would help.  Reviewing cache size relative to the most-used indexes sorts out which case you're in.

Scanning `pg_buffercache` is not free on a large pool.  Treat these internals as a **weekly or longer** health check, not a per-minute metric.

## Buffer hit overhead

The nailed down reads in `shared_buffers` look like the high performance path.  A buffer hit means no slow read to storage.

Reality is complicated.  `shared_buffers` is itself a bottleneck sometimes.  When the database has a page in memory anyway, it's subject to cleanup like vacuum.  Another process can have the page exclusively locked for changes.  On high performance host OSes like Linux, if any of that sort of concurrent activity is happening,  it could have been faster to just read the page from the OS page cache.  Heavily used pages are usually in there--that's the point of having everything in RAM.

# Deployment platform advancement limits

Postgres then is not faster and more efficient at caching large read sets than Linux.  That distribution of work is not optimal, but it's been acceptable.  Work to improve an direct AIO path is ongoing and challenging.  Trying to access the underlying APIs in an OS neutral way has been a struggle since the first commit of POSIX `fadvise` support.  It hasn't been a higher priority because the current system works well enough to keep up with most hardware.

Also, Postgres is aiming at the broadest possible user base.  That platform approach means everything only advances in time with the oldest systems in mass deployment.  Traditional DBMS deployment approaches might lock support to a short list of known good kernels; that isn’t practical for PG.  Development has only been able to evolve incorporating more advanced filesystem semantics once they're solid across a huge installed base.

# Write benefits

If `shared_buffers` isn't always the fastest read path, what is it good for then?  The main OLTP job `shared_buffers` handles is absorbing writes to commonly used pages.  Everything from catalog changes to popular table index and data, they are assumed to be there already in the most common cases.  You can write a short note to WAL describing the change, amortize that write to the sequential WAL stream, and your transaction avoided a long random write to the backing page heap.

We know that large `shared_buffers` values (>48GB) struggle to deliver read gains.  But if you have a write workload that dirties, say, 64GB per batch, you may still want to increase `shared_buffers` anyway.  You may pay some read overhead compared to Linux.  Absorbing those writes so they only happen once per checkpoint is the more important job.

A larger cache is not a free win.  The dirty set it can hold has to fit the checkpoint spread: a longer `checkpoint_timeout`, enough `max_wal_size` that the timeout is what fires, and `checkpoint_completion_target` left high so that write is smeared across the interval.  Raise `shared_buffers` alone and the next checkpoint dumps a bigger pile in a shorter window.  Same class of junk result as measuring AIO before the worker pool and gather are sized — the partner knob was still at the old scale.
