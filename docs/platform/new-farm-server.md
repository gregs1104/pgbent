---
layout: home
title: New farm server
permalink: /platform/new-farm-server/
parent: Platform guides
nav_order: 0
---

# Bringing a new farm server online

Checklist for adding a DUT to the pgbent farm so an agent can SSH in, collect second-grain metrics, and run studies. Written while onboarding **`super`** (Supermicro H12DSI-N6, 2× EPYC 7702 / 256 threads, low-noise cooling) — previously only a `pgbent` git checkout under postgres, no results database.

Human-oriented “install pgbent on one box” steps also live in [Setup]({{ '/setup/' | relative_url }}). This page is the **farm** path: agent access, sudo helpers, results DB, `config` deltas, first smoke.

## 0. Agent SSH (decade → host)

Per-host ed25519 key under `~/personal/ssh/`, empty passphrase, comment `cursor-pgbent-<host>`.

```bash
# on decade
ssh-keygen -t ed25519 -f ~/personal/ssh/id_ed25519_<host> -N '' -C "cursor-pgbent-<host>"
```

Add the same `Host` block to `~/.ssh/config` **and** `~/personal/ssh/config`:

```text
Host <host>
  User gsmith
  IdentityFile /Users/gsmith/personal/ssh/id_ed25519_<host>
  IdentitiesOnly yes
```

Install the pubkey once on the server (password login or console), then verify:

```bash
# on <host>
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo '<contents of id_ed25519_<host>.pub>' >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys

# on decade
ssh -o BatchMode=yes <host> hostname
```

Generate the key **before** pasting the pubkey — otherwise BatchMode fails with `Permission denied (publickey,password)`.

## 1. Passwordless sudo (blocks almost everything else)

Agents and collectors need root without a TTY. Farm pattern (twilight / court):

```bash
# as gsmith with a password once
echo 'gsmith ALL=(ALL) NOPASSWD:ALL' | sudo tee /etc/sudoers.d/gsmith
sudo chmod 440 /etc/sudoers.d/gsmith
sudo -n true && echo ok
```

Postgres then gets **narrow** NOPASSWD rules for the installed helpers (see §4), not full root.

Until this lands, agent SSH can inventory and edit world-readable files, but cannot `sudo -u postgres`, create `results`, install `/usr/local/bin/pgbent_*`, or read IPMI SEL.

## 2. Packages

Linux DUT minimum for collectors and tune:

```bash
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  python3-dateutil sysstat lm-sensors ipmitool \
  linux-tools-common linux-tools-generic \
  nvme-cli smartmontools gnuplot
# optional but useful on server boards:
sudo apt-get install -y rasdaemon
sudo systemctl enable --now rasdaemon
```

Smoke: `python3 -c 'import dateutil; print(dateutil.__version__)'` and `sensors`.

macOS uses `./util/setup-python` instead of distro dateutil — see [Setup]({{ '/setup/#python-for-collectors' | relative_url }}).

## 3. pgbent checkout (postgres home)

Canonical Linux path: `/var/lib/postgresql/pgbent` owned by `postgres`.

```bash
sudo -u postgres bash -lc '
  cd /var/lib/postgresql/pgbent || git clone <repo-url> /var/lib/postgresql/pgbent
  cd /var/lib/postgresql/pgbent
  git stash push -u -m farm-sync   # if dirty config/params
  git pull --ff-only
  git stash pop || true
'
```

**Farm git sync hard rule** ([AGENTS.md](https://github.com/gregs1104/pgbent/blob/main/AGENTS.md)): never `git checkout -- config`. DUT checkouts keep intentional local deltas in tracked `config` / `params` (`SUDODATA`, `DISKLIST`, ports, …). Stash → pull → stash pop; stop if `config` is not restored.

`config.local` is for **secrets only** (Slack webhook), not for farm knobs.

## 4. Install `pgbent_*` helpers + postgres sudoers

From a current checkout (headers in each script document the same idiom):

```bash
cd /var/lib/postgresql/pgbent
for s in pgbent_tune pgbent_setra pgbent_drop_caches pgbent_powermon pgbent_perf; do
  sudo cp util/$s /usr/local/bin/$s
  sudo chmod 755 /usr/local/bin/$s
done
sudo tee /etc/sudoers.d/postgres >/dev/null <<'EOF'
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_tune
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_setra
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_drop_caches
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_powermon
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_perf
EOF
sudo chmod 440 /etc/sudoers.d/postgres
sudo -u postgres sudo -n /usr/local/bin/pgbent_tune info | head
```

`benchwarmer` only calls `pgbent_tune info` when the installed copy carries the `pgbent_tune-supports: info` marker — reinstall after pulling tune changes. See [Linux standard OS tuning]({{ '/platform/linux/' | relative_url }}).

## 5. Results database

Recommended: separate `results` DB (same cluster is fine for a new box; keep it off the bleeding-edge major when that major is still RC). Defaults in `config`: `RESULTDB=results`, same host/port as the test cluster unless overridden.

```bash
sudo -u postgres bash -lc '
  cd /var/lib/postgresql/pgbent
  createdb results
  psql -f init/resultdb.sql -d results
  psql -d results -c "SELECT count(*) FROM metrics_info;"
'
```

Confirm `SERVERNAME` will label rows correctly (`hostname` by default).

## 6. `config` farm delta (tracked)

Edit `config` on the DUT (then leave the diff as the farm fingerprint):

| Knob | Typical farm value | Notes |
|------|--------------------|-------|
| `SUDODATA` | `1` | Package power / privileged collectors |
| `DISKLIST` | e.g. `"nvme0n1"` | Required or `iostat.csv` stays empty |
| `SOCKETS` | `1` for on-box unix SELECT | Flip per face; do not hide in `config.local` |
| `TESTPORT` | cluster under test | e.g. 5432 / 5436 / 5437 |
| `OSDATA` | `1` | Second-grain OS metrics |
| `ARCHIVE` | upload target | Often overridden in `config.local` |

Spot-check after every pull: `git diff config` still shows the farm delta.

## 7. PostgreSQL access for the farm user

Agents often need `psql` as postgres without an interactive password. Match peer/trust to the rest of the farm (`pg_hba.conf` local + `127.0.0.1/32` trust is common on isolated lab LANs). Create a role only if you want peer as `gsmith`; many DUTs just use `sudo -u postgres psql`.

## 8. First smoke (before a study)

```bash
sudo -u postgres bash -lc '
  cd /var/lib/postgresql/pgbent
  ./pgsysinfo
  createdb pgbench 2>/dev/null || true
  pgbench -i -s 100 pgbench
  pgbench -S -T 10 -c 1 -j 1 pgbench
  ./newset "smoke — <host> online"
'
```

Then a short sockets SELECT or whatever the host’s first study is. Do **not** open a release matrix until `upload` / archive path and Slack notify (optional) are known good.

Finish notifications: [Setup § Finish notifications]({{ '/setup/#finish-notifications-optional-slack' | relative_url }}).

## 9. Platform / stability notes (fill per host)

Record anything that can impersonate a software regression:

- Cooling class (rack vs low-noise), BMC / IPMI present?
- Silent hard power-off under load (siren / **super** class) → prefer IPMI SEL + live `k10temp` before blaming the kernel
- NIC power management (court: EEE + ASPM — [DGX Spark]({{ '/platform/dgx-spark/' | relative_url }}))
- Which major holds **results** vs **test** clusters

### `super` (2026-12-11) — in progress

| Item | Status |
|------|--------|
| Agent SSH (`gsmith`, `id_ed25519_super`) | done |
| Passwordless sudo for `gsmith` | **blocked** — needs one interactive install |
| `python3-dateutil` | missing |
| `ipmitool` / `rasdaemon` | not installed (`/dev/ipmi0` exists) |
| `/usr/local/bin/pgbent_*` | only partial sudoers (`pgbent_tune` rule); tune binary state unknown |
| `results` database | **missing** |
| `pgbent` checkout | present, May 2026 vintage — needs farm-sync pull |
| `DISKLIST` / `SUDODATA` | still stock until edited |
| Stability | Ubuntu 26.04; silent power-offs under heavy pgbench; low-noise cooling; see [pgbench-select plan]({{ '/plans/pgbench-select/' | relative_url }}) |

Once §1 is done, continue from §2 on `super` and keep this table updated.

## One-shot bootstrap (after SSH works)

Paste on the new host as `gsmith` (will prompt for sudo password once):

```bash
# passwordless sudo for the agent account
echo 'gsmith ALL=(ALL) NOPASSWD:ALL' | sudo tee /etc/sudoers.d/gsmith
sudo chmod 440 /etc/sudoers.d/gsmith

sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  python3-dateutil sysstat lm-sensors ipmitool \
  linux-tools-common linux-tools-generic \
  nvme-cli smartmontools gnuplot rasdaemon
sudo systemctl enable --now rasdaemon || true

cd /var/lib/postgresql/pgbent   # or clone first
sudo cp util/pgbent_tune util/pgbent_setra util/pgbent_drop_caches \
        util/pgbent_powermon util/pgbent_perf /usr/local/bin/
sudo chmod 755 /usr/local/bin/pgbent_*
sudo tee /etc/sudoers.d/postgres >/dev/null <<'EOF'
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_tune
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_setra
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_drop_caches
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_powermon
postgres ALL = (ALL) NOPASSWD: /usr/local/bin/pgbent_perf
EOF
sudo chmod 440 /etc/sudoers.d/postgres

sudo -u postgres bash -lc '
  cd /var/lib/postgresql/pgbent
  createdb results 2>/dev/null || true
  psql -f init/resultdb.sql -d results
  createdb pgbench 2>/dev/null || true
'

# farm config delta — edit for the host, do not hide in config.local
sudo -u postgres bash -lc '
  cd /var/lib/postgresql/pgbent
  grep -E "^(SUDODATA|DISKLIST|SOCKETS|TESTPORT)=" config || true
'
```

Then tell the agent `sudo -n` works; it can farm-sync, set `DISKLIST`/`SUDODATA`, dump IPMI SEL, and run the first smoke/`newset`.
