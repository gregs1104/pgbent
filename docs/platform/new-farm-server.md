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

**Do not** run `apt` in the same breath as first login on a fresh Ubuntu image. `unattended-upgrades` / update-notifier usually holds the dpkg lock for a long stretch; `apt-get install` then fails or blocks forever. Get **remote control** working first (§1 / stage 1 of `bootstrap-farm-host`), then install packages when the lock is free:

```bash
# wait until this is quiet
ps aux | egrep 'apt|dpkg|unattended' | grep -v egrep

sudo ./util/bootstrap-farm-host packages
# or by hand:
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
| Passwordless sudo for `gsmith` | **blocked** — `sudo /tmp/bootstrap-farm-host` (stage 1 only) |
| `python3-dateutil` | missing — stage `packages` when apt idle |
| `ipmitool` / `rasdaemon` | not installed (`/dev/ipmi0` exists) |
| `/usr/local/bin/pgbent_*` | later — after farm-sync; May checkout predates helpers |
| `results` database | **missing** — after current checkout + `sudo … pgbent` |
| `pgbent` checkout | present but **May 2026** — farm-sync pull before helpers |
| `DISKLIST` / `SUDODATA` | still stock until edited |
| Stability | Ubuntu 26.04; silent power-offs under heavy pgbench; low-noise cooling; see [pgbench-select plan]({{ '/plans/pgbench-select/' | relative_url }}) |

Once §1 is done, continue from §2 on `super` and keep this table updated.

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
