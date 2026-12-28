PostgreSQL configuration file set for pgbent testing.

Intended to be deployed to a PostgreSQL server's configuration
include directory. This avoids making major, difficult to track
edits directly to the postgresql.conf file.  With this approach,
only the port number and locale related data like locale would
be in the main config file. 

Files set to .conf are used.  Unused files are labeled as .off instead.
`logging.conf` is the general logging file. `farm.conf` is the farm-only
Query Log include (`jsonlog`); omit it outside the farm.
`zz-log-duration.conf` loads last and is overwritten per test set
(SELECT 5min, CBC/ClickBench 0, OSM 10ms).

# Install - Debian/Ubuntu - copy
On Debian/Ubuntu, a suitable directory is setup for you already as:

    /etc/postgresql/<version>/main/conf.d

You could check out this pgbent repo into the postgres
user's home directory, then just copy all of these files
into that directory and modify from there.  Example:

    cd /etc/postgresql/17/main/conf.d
    cp ~postgres/pgbent/conf/17/conf.d/* .

## Install - Debian/Ubuntu - sym link
Alternately, for a system that's only running pgbent, you could remove the
conf.d directory and replace it with a sym link to where you have pgbent
cloned at.  Example: 

    cd /etc/postgresql/<version>/main/
    rmdir conf.d
    ln -s ~postgres/pgbent/conf/17/conf.d

# Open Street Map osm2pgsql examples

WAL volume, fsync waits, and full-page writes are **separate** pairs.
Exactly one of each is `.conf`. Default is production: replica + fsync on +
FPW on. Historical bundled `osm-sync-fast` / `osm-sync-durable` are `.off`.

    # thin WAL, keep fsync (and FPW) on
    mv osm-wal-replica.conf osm-wal-replica.off
    mv osm-wal-minimal.off osm-wal-minimal.conf

    # no fsync waits, keep replica WAL
    mv osm-fsync-on.conf osm-fsync-on.off
    mv osm-fsync-off.off osm-fsync-off.conf

    # FPW off only if WAL bytes still need explaining (not the 2×2 default)
    mv osm-fpw-on.conf osm-fpw-on.off
    mv osm-fpw-off.off osm-fpw-off.conf

Memory tiers are `osm-mem-{16,32,64,128,512}` (exactly one `.conf`). These
assume osm2pgsql on the server itself, so `effective_cache_size` is smaller
than a normal dedicated DB. Default active is **128GB**. For a ~512GB host
(`super`):

    mv osm-mem-128.conf osm-mem-128.off
    mv osm-mem-512.off osm-mem-512.conf

High-client SELECT grids: activate `select-clients-1200.off` → `.conf` rather
than editing `network.conf` (stock stays at 150).
