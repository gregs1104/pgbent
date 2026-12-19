---
layout: home
title: macOS LaunchAgent I/O class
permalink: /platform/darwin/
parent: Platform guides
nav_order: 3
---

# macOS LaunchAgent I/O class

Related (text CPU, not I/O class): ClickBench Mac cliffs on `DISTINCT` / sort are largely **collation** — see [Database collation pins]({{ '/platform/collation/' | relative_url }}).

Related (maintenance I/O, not LaunchAgent QoS alone): Abbey CBC **VACUUM** sits around **~1.7 GB/s** even when the same host’s selectr / stripe CTAS·CLUSTER prove the drives can go much faster — treat like the sort cliffs (platform dissect, not “slow SSD”). Queued under Platform / farm ops in the documentation backlog (evidence in `docs/plans/seq-scan-reads.md`).

### Recommended follow-on: brew default locale (not core PG)

Stock Homebrew clusters inherit libc **`en_US.UTF-8`**. Almost nobody needs linguistic ordering for ordinary SQL; the ~1% who do already know to set ICU / a language locale. Everyone else pays Darwin text-sort tax on `DISTINCT` / `ORDER BY` / text btree (ClickBench Q6/Q13/Q14/Q15-class cliffs).

**This is not a core PostgreSQL default fight.** Upstream `initdb` already offers PG17+ builtin **`C.UTF-8`**. The wrong silent default is what **Darwin packagers** choose when the formula initializes `PGDATA` — today Homebrew. After the LaunchAgent **I/O class** work lands (credibility + a packaging win), the follow-up ask is: change the **brew `postgresql@N` recipe** so new clusters default to builtin `C.UTF-8` (or another fast UTF-8 pin), and leave linguistic locales as an explicit opt-in.

That sell should not be scary: encoding stays **UTF8**; you are swapping **libc/OS linguistic UTF-8 collation** for PostgreSQL’s **builtin UTF-8** (`C.UTF-8` / `pg_c_utf8`) — same Unicode-capable storage and ctype story, code-point order instead of language rules. Apps that need `en_US` / ICU still set that on purpose. Operator workaround until brew moves: pin at `createdb` / `util/clickbench` locale env — [collation pins]({{ '/platform/collation/' | relative_url }}).

## Homebrew `brew services` I/O class

Homebrew’s `brew services` installs a LaunchAgent (`sh.brew.postgresql@N`) that starts Postgres under launchd. On Apple Silicon that agent runs with a **QoS clamp of `THREAD_QOS_UTILITY`**, which drops the process to **I/O throttle tier 1 (STANDARD)** instead of tier 0 (IMPORTANT). Disk reads look like background work relative to the desktop.

| How Postgres is started | QoS clamp | I/O tier | `tests.multi` (OSM) | select-64 c=1 | select-64 c=32 | OSM Relations/s |
|-------------------------|-----------|----------|---------------------|---------------|----------------|-----------------|
| `brew services` | `THREAD_QOS_UTILITY` | tier 1 | **1** | 85–115 | 2331–2400 | **~1,360** |
| `pg_ctl` from ssh/login | none | tier 0 | **0** | 86–139 | 3188–3368 | **~1,930** |

For `osm2pgsql%` rows, stash that tier in `tests.multi` via `MULTI` in `params` (`0` / `1`). The old bit-shift meaning of `MULTI=5` is obsolete; leave historical `5` alone unless a run’s startup method is known.

Published cold/hot select-scatter-64 grids (scale 17500, durable face) plus durable OSM Relations on the same I/O classes. Unclamping is about **+20% at c=1 hot**, **+40% at c=32**, and **~1.43×** Relations/s (~10 600 s → ~7 500 s). An earlier ad-hoc restart A/B (`results/logs/darwin-qos-ab/`) saw a similar direction at lower absolute TPS. Intermittent “Darwin looks fine / then doesn’t” OSM behavior matches sometimes using `brew services` and sometimes a manual `pg_ctl`.

### Startup: tier 1 (brew / LaunchAgent)

```bash
brew services start postgresql@18
# LaunchAgent: ~/Library/LaunchAgents/sh.brew.postgresql@18.plist
```

### Startup: tier 0 (pg_ctl / unclamped)

For database work, do not use stock `brew services` as the long-running server:

```bash
brew services stop postgresql@18
export LC_ALL=en_US.UTF-8   # required; bare pg_ctl can fail "multithreaded during startup"
pg_ctl -D /opt/homebrew/var/postgresql@18 -l logfile -w start
```

A custom LaunchDaemon/Agent without the utility clamp is fine; the Homebrew one is not.

### Where the clamp comes from

Homebrew does **not** ship a separate “apply I/O throttle” step in `brew services`. The path is LaunchAgent generation plus launchd’s defaults:

1. **`Homebrew::Service#to_plist`** (`Library/Homebrew/service.rb`) writes a LaunchAgent under `~/Library/LaunchAgents/`. If the formula set `process_type`, that becomes the plist key **`ProcessType`** (`Background` / `Standard` / `Interactive` / `Adaptive`). Homebrew’s own comment there notes that database services can use `ProcessType Interactive` so they are not under resource limits.
2. **`postgresql@N` does not set `process_type`.** Its `service do` block only specifies `run`, `environment_variables`, `keep_alive`, log paths, `stop_timeout`, and `working_dir`. The installed `sh.brew.postgresql@N.plist` therefore has **no `ProcessType` key**.
3. **launchd / XNU apply the utility class.** A user LaunchAgent without `ProcessType` lands in the observed `THREAD_QOS_UTILITY` clamp → I/O throttle **tier 1**. Brew omitted the priority knob; the OS filled in the default.

So the clamp is not an explicit brew throttle flag — it is the absence of `ProcessType` on a LaunchAgent that launchd treats as background work.

### Who actually sets `process_type`?

A sweep of current `homebrew-core` found only **four** formulae that call `process_type` at all:

| Formula | Setting | Notes |
|---------|---------|--------|
| `gitlab-runner` | `:interactive` | Hardcoded in `service do` |
| `mpd` | `:interactive` | Hardcoded (needs realtime-ish audio) |
| `vnstat` | `:background` | Hardcoded (explicit background daemon) |
| `dnscrypt-proxy` | `:background` | Hardcoded |

None of the usual database formulae do — checked `postgresql@N`, `mysql` / `mysql@8.x`, `mariadb` (and versioned variants), `redis`, `valkey`, `neo4j`, `etcd`, `memcached`, `questdb`. They leave `process_type` unset and inherit the same LaunchAgent utility default as Postgres.

Those four also do **not** expose a user knob: there is no `brew services start --process-type=…`, and their app config files (`mpd.conf`, `vnstat.conf`, `dnscrypt-proxy.toml`) do not control LaunchAgent `ProcessType`. The value is baked into the formula’s `service do` block when the plist is generated. Homebrew’s DSL comment that database services *could* use `ProcessType Interactive` is still unused by the DB packages themselves.

A natural brew-shaped fix is an **environment override** when the plist is written — Homebrew already uses `HOMEBREW_SERVICES_*` knobs (e.g. `HOMEBREW_SERVICES_NO_DOMAIN_WARNING`). Something like `HOMEBREW_SERVICES_PROCESS_TYPE=interactive` (applied in `Homebrew::Service#to_plist` / `#process_type`, overriding the formula default or filling in when unset) would unclamp **every** formula that omits `process_type` — Postgres, MySQL/MariaDB, Redis/Valkey, and the rest — without patching each formula or abandoning `brew services`. Formula-level defaults (`process_type :interactive` on DB packages) remain a nice complement; the ENV is the one-knob farm/operator fix.

That is a **core `brew` / services** change, not a quiet formula tweak — high profile enough to need a clear performance brief. The Relations evidence above is the justification: same binary and durable face, stock `brew services` vs `pg_ctl`, ~**1.43×** Relations/s and the select-scatter-64 gains in the summary table. Index wall time is a separate story; this knob is about not putting LaunchAgent database work in the utility I/O class by default.

### What to do about it

| Audience | Action |
|----------|--------|
| **Operators / benchmarks now** | Prefer **`pg_ctl`** (tier 0 recipe above) for Relations-shaped loads, SELECT scatter, and any work you need to compare fairly to Linux. Stamp `MULTI=0` or `1` on OSM runs. Do not treat stock `brew services` Postgres as the same I/O class as a login-shell `pg_ctl`. |
| **DIY LaunchAgent** | Keep using `brew services`-style management only if the plist sets **`ProcessType` to `Interactive`** (or otherwise avoids the utility clamp). A hand-written agent without that clamp is fine; the stock Homebrew one is not. |
| **Right long-term fix** | Upstream Homebrew: a **`HOMEBREW_SERVICES_PROCESS_TYPE`** (or similar) override when generating the LaunchAgent, plus optionally defaulting Postgres/`mysql`/etc. to `:interactive`. Until that exists, `pg_ctl` remains the reliable unclamp. |

### Which tier is running?

`brew services list` only tells you whether Homebrew *thinks* the LaunchAgent is loaded. Confirm on the live postmaster:

```bash
PGDATA=/opt/homebrew/var/postgresql@18
pm=$(head -1 "$PGDATA/postmaster.pid")

brew services list | grep postgres
# tier 1:  postgresql@18 started … ~/Library/LaunchAgents/sh.brew.postgresql@18.plist
# tier 0:  postgresql@18 none   (or stopped) while pg_ctl still has a postmaster

ps -o pid,ppid,command -p "$pm"
# brew:    PPID 1, started by launchd
# pg_ctl:  often still PPID 1 after daemonize — do not trust PPID alone

sudo taskinfo "$pm" | grep -E 'qos clamp|eff iotier|coalition'
```

Decisive lines from `taskinfo` (Abbey, PostgreSQL 18.6 Homebrew):

**brew / tier 1** — coalition is the LaunchAgent; clamp and I/O tier match:

```text
coalition (type 0 RESOURCE) ID: … (sh.brew.postgresql@18)
requested policy
	req qos clamp: THREAD_QOS_UTILITY
effective policy
	eff iotier: THROTTLE_LEVEL_TIER1 (STANDARD)
	eff qos clamp: THREAD_QOS_UTILITY
```

**pg_ctl / tier 0** — no utility clamp; I/O stays IMPORTANT (from the select-scatter-64 A/B log):

```text
eff iotier: THROTTLE_LEVEL_TIER0 (IMPORTANT)
eff qos clamp: THREAD_QOS_UNSPECIFIED
```

Backends inherit the postmaster’s effective policy. Spot-check one with `pgrep -P $pm -f 'postgres: '` and the same `taskinfo` grep.

## Verdict (closed 2026-11-21)

**Unclamping I/O class is not a free win for the whole OSM load.** Keep the operator recipe (prefer `pg_ctl` / tier 0 over stock `brew services`) for Relations-shaped random reads and SELECT scatter. Do **not** expect it to fix planet **index** wall time or board score by itself. No further brew-vs-`pg_ctl` / REINDEX chase.

**Follow-up (open):** a **small tier-0 Mac probe** is enough to see if PG18 can regain PG17-like index builds — lead candidate is the old shape (`maintenance_work_mem=20GB`, **2** maint workers). The I/O-tier discovery reset prior macOS assumptions; Relations need unclamp, indexes still need retuning. Full Linux maint sweeps (Study 5 optional) only if that Mac probe is interesting.

| probe | result |
|-------|--------|
| Cold `select-scatter-64` clamp → unclamp (set **13** vs **20**) | Clear win (set **20**: 86–139 @1 / 3188–3368 @32) |
| Durable OSM unclamp (sets **15** / **16**) | Relations ~**1.43×**; overall still ~**10.4h** — indexes stay slow |
| Clean-disk confirmation (set **21**, ~1.4 Ti free) | Indexes match **15**/**16** (~40k s); overall **10.86h** / score **276** — banked, not a board cell |
| pgbench init btree ladder tier 1 vs 0 (sets **17** / **18**) | Mostly flat — no OSM-index-shaped free lunch |
| Block size 8 KB vs 16 KB | Flat |

**Disk fill is a separate flaw.** When the Data volume is short on free space, Abbey OSM index builds can collapse into **>11 h** runs that are not fair comparisons. Set **11** tests **67** and **68** (~11.1 h, scores 268/270) were that pattern and have been **ejected** from the results DB. Keep headroom before a planet load. Slow indexes on the durable unclamped face (~40k s on **15**/**16**/**21**, including cool-disk and clean-disk retries) are **not** that fill cliff — they are the real cost of this face on Darwin.

### Open: index builds vs Darwin I/O throttle (overcorrection?)

Hypothesis for the flat index story: **brew’s utility clamp** is a steady soft limit (tier 1). **Unclamped** (`pg_ctl` / tier 0) may issue enough sustained maint I/O that Darwin’s throttle engages and **overcorrects**, so CREATE INDEX wall time lands near the clamped case even though resting `taskinfo` says IMPORTANT. Relations (more random-read shaped) still show a clean unclamp win; btree build may be the path that trips the limiter.

Background on how Darwin I/O throttling works and how a corner case was dissected:
[Throttling (Matt Jacobson, 2022)](https://mjacobson.net/blog/2022-02-throttling.html).

#### `fs_usage` probe (index plateau)

1. Run the same OSM face twice: brew clamp (`MULTI=1`) vs `pg_ctl` (`MULTI=0`).
2. When CREATE INDEX / maint workers are busy, capture short windows (whole-run traces drown you):

```bash
PGDATA=/opt/homebrew/var/postgresql@18
pm=$(head -1 "$PGDATA/postmaster.pid")

# Policy during the same window (not only at idle)
sudo taskinfo "$pm" | grep -E 'qos clamp|eff iotier|coalition'

# ~30s filesystem-only slice on postmaster children (needs sudo)
sudo fs_usage -w -f filesys -t 30 $(pgrep -P "$pm" -d ' ' -f 'postgres') \
  > "/tmp/fs_usage-multi${MULTI:-?}-$(date +%Y%m%d-%H%M%S).txt"
```

3. Compare clamped vs unclamped slices for:
   - call mix (`RdData` / `WrData` / `PgIn` / `PgOut` / `FSync` / `IOCTL` vs CPU-ish paths)
   - large gaps / blocked waits on the same ops
   - whether tier 0 shows **more** issued I/O but a **worse** wait structure (overcorrect)
4. Optional parallel: owned 1-second disk metrics (`test_metrics_data`) so `fs_usage` anecdotes line up with the results-DB index cliff.

Filter to Postgres children; desktop Spotlight noise otherwise. Pair each `fs_usage` window with a concurrent `taskinfo` snapshot — tier under load may differ from idle.

## Block size

Rebuilding Postgres with `--with-blocksize=16` to match Apple Silicon’s 16 KB VM pages was A/B’d unclamped against 8 KB Homebrew on the same cold select-scatter-64 protocol: **flat** (~71 vs ~68 at c=1, ~2198 vs ~2160 at c=32). Spindle-era lore that larger pages half the I/O count does not show up here. Prefer fixing the I/O class over a custom page size.

Public durable board cell remains set **16** (score **279**, **10.41h**). Details: [ARM random read vs x86]({{ '/studies/arm-random-read-vs-x86/' | relative_url }}).
