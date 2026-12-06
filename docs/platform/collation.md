---
layout: home
title: Database collation pins
permalink: /platform/collation/
parent: Platform guides
nav_order: 4
---

# Database collation pins

ClickBench (and some OSM text work) can spend most of wall time in **locale collation** on `ORDER BY` / `DISTINCT` / text btree — especially on Darwin, where ICU/`en_US.UTF-8` sort is far slower than Linux for the same plan. Abbey Q14-shaped
`COUNT(DISTINCT searchphrase)` dropped from ~**160s** to ~**10.6s** with
`COLLATE "C"` (~**15×**), landing near Linux (~14–16s).

This page is the operator recipe for **faster, UTF-8-capable** database defaults on PG **17+** (builtin provider). Older majors: use libc `"C"` / `C.UTF-8` or ICU as noted.

<!-- clickbench-collation-h8-abbey:begin -->

## How bad was stock Darwin?

Abbey Hot 8 hot times before/after the database collation pin. **Stock** is set **26** (`libc/en_US.UTF-8`); **pin** is set **35** (`builtin/C.UTF-8`). Ratio is stock÷pin (higher = worse stock cliff). Q6/Q13/Q14/Q15 and Q34/Q35 are the sort cliffs; Q19/Q33 barely move.

![Abbey Hot 8 stock Darwin vs builtin collation pin]({{ '/images/clickbench-collation-h8-abbey.png' | relative_url }})

| q | stock | pin | ratio |
| --- | --- | --- | --- |
| Q6 | 177.0 | 8.9 | 20.0× |
| Q13 | 123.9 | 4.7 | 26.3× |
| Q14 | 160.2 | 5.6 | 28.8× |
| Q15 | 124.7 | 5.4 | 23.3× |
| Q19 | 39.7 | 42.8 | 0.9× |
| Q33 | 61.7 | 64.1 | 1.0× |
| Q34 | 135.8 | 15.0 | 9.1× |
| Q35 | 134.6 | 14.8 | 9.1× |

<!-- clickbench-collation-h8-abbey:end -->


## Choose a pin

| Goal | Provider / locale | Encoding | Notes |
|------|-------------------|----------|--------|
| Fastest byte order (SQL_ASCII semantics) | libc / builtin **`C`** | UTF8 DB still ok | Fast; ctype is ASCII-centric — poor for non-English `upper`/`~` |
| **Fast UTF-8, immutable, cross-OS** | builtin **`C.UTF-8`** (`pg_c_utf8`) | UTF8 | **Preferred farm pin** on PG17+. Code-point order + full Unicode ctype; not linguistic |
| Linguistic, cross-OS | ICU e.g. **`und-x-icu`** / `en-x-icu` | UTF8 | Correct language order; slower than builtin `C.UTF-8`, usually still better than Darwin libc `en_US.UTF-8` |
| Stock desktop default | libc **`en_US.UTF-8`** | UTF8 | What many clusters inherit — honest “how users ship,” awful on Mac text cliffs |

Nondeterministic ICU (`deterministic = false`) is for case/accent-insensitive equality — **slower**, and btree cannot deduplicate. Do not use it as a speed pin.

Official refs: [Collation support](https://www.postgresql.org/docs/current/collation.html), [CREATE COLLATION](https://www.postgresql.org/docs/current/sql-createcollation.html), [PG17 builtin provider write-up](https://postgresql.verite.pro/blog/2024/07/01/pg17-utf8-collation.html).

## Recipe A — whole database (ClickBench / OSM create)

Rebuild the DB with the pin as **database default collation**. Encoding stays **UTF8**.

### PG17+ builtin `C.UTF-8` (recommended speed+UTF8 pin)

`util/clickbench load` accepts the same pin via env (or `params`):

```bash
CLICKBENCH_LOCALE_PROVIDER=builtin CLICKBENCH_LOCALE=C.UTF-8 \
  util/clickbench load
# or SCRIPT=clickbench-load with those vars in params / the environment
```

Manual `createdb` (same flags the helper passes):

```bash
# Drop/recreate the workload DB (ClickBench example names).
dropdb -h "$TESTHOST" -p "$TESTPORT" -U "$TESTUSER" clickbench 2>/dev/null || true

createdb -h "$TESTHOST" -p "$TESTPORT" -U "$TESTUSER" \
  --encoding=UTF8 \
  --locale-provider=builtin \
  --locale=C.UTF-8 \
  --template=template0 \
  clickbench
```

OSM (`$TESTDB` from `params`, often `gis` / study name):

```bash
dropdb $TESTCONN "$TESTDB" 2>/dev/null || true
createdb $TESTCONN \
  --encoding=UTF8 \
  --locale-provider=builtin \
  --locale=C.UTF-8 \
  --template=template0 \
  "$TESTDB"
```

Then run the normal loader (`SCRIPT=clickbench-load ./runset`, `util/newgis` / osm import). Full-suite faces stamp the pin automatically: `wl/clickbench-faces all` → `util/clickbench-set-info` → `testset.info` like `ClickBench faces — all 43 hot, …, collation=builtin/C.UTF-8` (board SQL prefix). Manual: `./newset "$(util/clickbench-set-info all)"`.

### libc `"C"` (any PG major; fastest simple pin)

```bash
createdb … --encoding=UTF8 --lc-collate=C --lc-ctype=C --template=template0 …
# or: --locale=C
```

Still UTF8 storage; sort is bytewise. Fine for ClickBench cliffs; weaker Unicode character classification than builtin `C.UTF-8`.

### ICU linguistic (when you need real language order)

```bash
createdb … \
  --encoding=UTF8 \
  --locale-provider=icu \
  --icu-locale=und \
  --locale=en_US.UTF-8 \
  --template=template0 \
  …
```

(`--locale` still supplies libc ctype when required by the create path; ICU drives collation.) Expect slower DISTINCT/sort than builtin `C.UTF-8`, but usually more portable than Darwin libc `en_US.UTF-8`.

## Recipe B — pgbench microbench (no ClickBench download)

`util/collate-bench` builds a small `collate_phrases` table (default **2M** rows of
mixed-case / light Unicode text) and times the same `COUNT(DISTINCT …)` shape as
the Darwin ClickBench cliff. Ordinary pgbench scripts — no `hits.tsv`.

```bash
# Fill (BENCHBIN only for init). Use any existing UTF8 DB (e.g. pgbench).
COLLATE_BENCH_ROWS=2000000 \
  SCRIPT=collate-init BENCHBIN=$PWD/util/collate-bench ./benchwarmer 1

# Pair under stock DB locale vs forced "C"
SCRIPT=collate-distinct   ./benchwarmer 1
SCRIPT=collate-distinct-c ./benchwarmer 1

# Or one-shot ratio (warmup + single timed each):
util/collate-bench compare
```

On Darwin with libc `en_US.UTF-8`, expect **default ≫ COLLATE "C"**. After a
builtin `C.UTF-8` database pin, the two should be close.

## Recipe C — smoke on an existing ClickBench DB

Prove collation cost without rebuild (needs `hits` already loaded):

```sql
SET work_mem = '16GB';

EXPLAIN (ANALYZE, BUFFERS)
SELECT COUNT(DISTINCT searchphrase) FROM hits;

EXPLAIN (ANALYZE, BUFFERS)
SELECT COUNT(DISTINCT searchphrase COLLATE "C") FROM hits;

-- PG17+: same idea with the builtin UTF-8-fast collation
EXPLAIN (ANALYZE, BUFFERS)
SELECT COUNT(DISTINCT searchphrase COLLATE "pg_c_utf8") FROM hits;
```

Or create a named collation and use it in indexes / expressions:

```sql
CREATE COLLATION IF NOT EXISTS c_utf8 (
  provider = builtin,
  locale = 'C.UTF-8'
);

CREATE INDEX … ON hits ((searchphrase COLLATE c_utf8));
```

## Farm practice

- **CPU leaderboard** faces use a **fast pin** (builtin `C.UTF-8`) and `testset.info` from `util/clickbench-set-info` (`collation=builtin/…`). Board SQL (`reports/clickbench_face_sets.sql`) prefers those cells.
- **Stock Darwin cliffs** stay in the results DB for platform validation — tag `info` with `collation=libc/en_US.UTF-8 (stock Darwin)` so they are **ranked out** of the CPU board but still queryable via `reports/clickbench-faces-stock-darwin.sql` (Abbey set **26** is the reference cliff cell). Do not delete them when publishing the pinned Mac face.
- Prefer **builtin `C.UTF-8`** when the workload needs UTF8 text and you want Mac↔Linux comparability without linguistic order.
- Use **`C`** only when you explicitly want byte order and do not care about Unicode ctype.
- OSM: most wall time is load/index/Relations geometry, not text DISTINCT — still pin new GIS DBs if you want indexes on `name` / tags to avoid Darwin ICU tax later.

## Captured on every run

`benchwarmer` writes database default locale into **`test_settings`** (not only GUCs). Locale is a **database** property (`pg_database`); it does not show up usefully in `pg_settings` the way `work_mem` does.

| `test_settings.name` | Meaning |
|----------------------|---------|
| `database_encoding` | e.g. `UTF8` |
| `database_collate` | `datcollate` |
| `database_ctype` | `datctype` |
| `database_locale_provider` | `libc` / `icu` / `builtin` (PG15+) |
| `database_locale` | provider locale (`datlocale` / `daticulocale`) |
| `database_collversion` | provider collation version when present |

`source` is `database` for these rows. Example:

```sql
SELECT name, setting
FROM test_settings
WHERE server = 'abbey' AND test = 302
  AND name LIKE 'database_%'
ORDER BY name;
```

## Initdb (whole cluster)

For a dedicated bench instance on PG17+:

```bash
initdb -D "$PGDATA" --encoding=UTF8 --locale-provider=builtin --locale=C.UTF-8
```

Cluster default then flows into plain `createdb` without extra flags.

On **macOS Homebrew**, the silent libc `en_US.UTF-8` default is a **packager** choice, not something to lobby into core PG. Recommended upstream follow-on (after the brew LaunchAgent I/O-class work): change the formula’s init so new clusters get builtin `C.UTF-8`. See [macOS LaunchAgent I/O class]({{ '/platform/darwin/' | relative_url }}) § Recommended follow-on.
