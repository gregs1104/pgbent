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

Until this lands, agent SSH can inventory and edit world-readable files, but cannot `sudo -u postgres`, pull/clone as postgres, create `results`, install `/usr/local/bin/pgbent_*`, or read IPMI SEL. Stage 1 of `bootstrap-farm-host` does **only** this NOPASSWD step — no apt, no assumption that a pgbent tree exists (many new DUTs have none, or a checkout from before `util/pgbent_*`).

## 2. Packages (second stage — after apt is idle)

**Do not** run `apt` in the same breath as first login on a fresh Ubuntu image. `unattended-upgrades`, `apt.systemd.daily`, and often **PackageKit / update-notifier** squat on the dpkg lock and may **never** finish on their own during onboard. Get **remote control** working first (§1), then **stop the squatters** and install — stage `packages` of `bootstrap-farm-host` does that (disable/mask unattended-upgrades + apt-daily, stop PackageKit, `dpkg --configure -a`, then apt):

```bash
sudo ./util/bootstrap-farm-host packages
# or by hand after clearing locks:
sudo systemctl disable --now unattended-upgrades
sudo systemctl mask apt-daily.service apt-daily-upgrade.service
sudo systemctl stop packagekit; sudo systemctl disable packagekit
sudo dpkg --configure -a
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  python3-dateutil sysstat lm-sensors ipmitool \
  linux-tools-common linux-tools-generic \
  nvme-cli smartmontools gnuplot rasdaemon
```

Smoke: `python3 -c 'import dateutil; print(dateutil.__version__)'` and `sensors`. Re-enable unattended-upgrades later if you want them on a farm DUT.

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

## 4–5. Helpers + results DB (after a **current** checkout)

Only after §1 (agent can `sudo -u postgres`) and §3 (checkout is pulled/cloned to a revision that actually contains `util/pgbent_*` and `init/resultdb.sql`):

```bash
sudo ./util/bootstrap-farm-host pgbent
```

That copies helpers into `/usr/local/bin`, writes the narrow postgres NOPASSWD rules, and creates/initializes `results` + `pgbench`. Or do the same steps by hand — headers in each `util/pgbent_*` script document the idiom.

`benchwarmer` only calls `pgbent_tune info` when the installed copy carries the `pgbent_tune-supports: info` marker — reinstall after pulling tune changes. See [Linux standard OS tuning]({{ '/platform/linux/' | relative_url }}). Keep `results` off the bleeding-edge major when that major is still RC. Confirm `SERVERNAME` labels rows correctly (`hostname` by default).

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

Agents and `newset`/`benchwarmer` often use `-h localhost` (TCP). Stock Ubuntu `pg_hba.conf` is `scram-sha-256` for `127.0.0.1` / `::1`, which blocks passwordless scripts. On an isolated lab LAN, match the rest of the farm: **trust** for local + LAN, keep peer for unix sockets:

```bash
# typical farm fragment — adjust LAN CIDR
local   all  postgres  peer
local   all  all       peer
host    all  all  127.0.0.1/32     trust
host    all  all  ::1/128          trust
host    all  all  192.168.50.0/24  trust
sudo pg_ctlcluster <N> main reload
```

Create a role only if you want peer as `gsmith`; many DUTs just use `sudo -u postgres psql`.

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
| Passwordless sudo for `gsmith` | done (stage 1) |
| Packages (`dateutil`, `ipmitool`, …) | done — cleared unattended-upgrades/PackageKit squatters first |
| `/usr/local/bin/pgbent_*` + postgres sudoers | done |
| `results` + `metrics_info` | done (`metrics_map.csv` loaded) |
| `pgbent` checkout | farm-synced to GitHub `main` (`cf9a78a`); local bootstrap commits may still need push/pull |
| `DISKLIST` / `SUDODATA` | `nvme0n1` / `1` (tracked `config` delta) |
| Stability | Off after stress squeal at ~**80 °C+** with **FAN4/FAN6 not ramping** — suspect BIOS/fan-curve (prior owner) and/or rack power cable; see [pgbench-select plan]({{ '/plans/pgbench-select/' | relative_url }}) |

## Bootstrap (after SSH works)

**Must be run with `sudo`** from the farm login (`gsmith`) — uses `SUDO_USER` for the NOPASSWD rule. Stages are separate on purpose:

```bash
# stage 1 — remote control only (no apt, no pgbent tree required)
sudo ./util/bootstrap-farm-host
# on super during onboard:
sudo /tmp/bootstrap-farm-host

# stage 2 — after unattended-upgrades releases the apt lock
sudo ./util/bootstrap-farm-host packages

# stage 3 — after postgres has a *current* pgbent checkout
sudo ./util/bootstrap-farm-host pgbent
```

Stage 1 is enough for the agent to `sudo -n` and farm-sync/clone as postgres. Do **not** expect helpers or `results` until stage 3 — new boxes often have no checkout, and old checkouts predate `util/pgbent_*`. If the apt lock is busy, stage 2 exits with a retry hint instead of hanging.
