---
layout: home
title: OSM Workload
permalink: /workloads/osm
nav_order: 10
parent: Workloads
---

## osm2pgsql Workload

The osm2pgsql loading program populates the entire Open Street Map planet data set.  Based on the options you can get a svelte version suitable for production, or one with fully decoded metadata build options at about 750GB.  Until about 2020 there were multiple heavy CPU bound problems running this loader.  Major improvements in the Open Street Map distribution, loading workflow, and the underlying PostgreSQL on Linux platform turned the loading into a capable SSD challenger.  Particularly useful were its chain of CTAS single core work speeding up and CREATE INDEX becoming multi-process.  

 The main downside of this test is that you can't reach the high speeds unless you have a client available capable of caching the entire `nodes` data file, which is growing steadily toward where the popular 96GB threshold can barely host it.  That size has only recently become feasible on Apple Silicon Mac hardware, and that's limited the practicality this workload to measure OS X fairly so far.  Correspondingly that's made it hard for this one workload to be a fully general PostgreSQL testing platform.

This load does not benefit very much from larger core or socket counts. Relation building is the hard CPU phase and it does not fill a second CCD or a second socket; extra cores mostly add package watts. The 9600X→9950X swap barely moved OSM score. Where ARM still trails, it has been desktop platform I/O path issues rather than the chips themselves — see [ARM random read vs x86]({{ '/studies/arm-random-read-vs-x86/' | relative_url }}).

On Darwin, `tests.multi` for `osm2pgsql%` scripts is the **I/O throttle tier**, not the old index bit-shift: **0** = unclamped (`pg_ctl` / tier 0), **1** = Homebrew `brew services` clamp (tier 1). Set `MULTI` in `params` to match how Postgres was started. Linux hosts leave `MULTI=0`. See [macOS LaunchAgent I/O class]({{ '/platform/darwin/' | relative_url }}).

![osm2pgsql workload](/images/twilight-1494-read-write.png)

pgbench grids ran out of work that could saturate modern SSD ([PG13 random-read check](https://www.crunchydata.com/blog/postgresql-13-upgrade-and-performance-check-on-ubuntu-debian)); the planet load is the write/checkpoint gear change. The series is on [Greg Smith’s Crunchy author page](https://www.crunchydata.com/blog/author/greg-smith). Recent OSM results: [Loading the World](https://www.crunchydata.com/blog/loading-the-world-openstreetmap-import-in-under-4-hours), [talk](https://www.youtube.com/watch?v=BCMnu7xay2Y), [social](https://x.com/postgresperf/status/1858905975446556876). That runs via pgbent's arbitrary workload interface. Classic shell scripting; no pgbench.

