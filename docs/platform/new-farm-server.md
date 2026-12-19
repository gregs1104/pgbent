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

## Hostnames

Farm `SERVERNAME` values are short hostnames that do double duty: a cue for the **hardware**, and a pointer to a **song or album** title. Pick the name when the chassis is real enough to nickname; it sticks in every results row, so do not rename later.

Examples:

| Host | Hardware cue | Music / place |
|------|--------------|----------------|
| **siren** | AMD AM5 7700X lab box that carried early CBC | “Siren Song” (Alan Parsons, *Try Anything Once*) — see the [CBC dedication]({{ '/workloads/cbc/#dedication' | relative_url }}) |
| **super** | First Supermicro board back in the farm in a long time; >100 cores (2× EPYC 7702) | XTC, “That’s Really Super, Supergirl” |
| **court** | NVIDIA DGX Spark | Joni Mitchell, *Court and Spark* |
| **abbey** | Mac Studio (Greg’s workstation) | Abbey Road Studios — visited in person |
| **twilight** | End of the Intel-in-the-lead era (13600K calibration host) | ELO, “Twilight” |
| **rising** | Then-new AMD Ryzen host (now offline) | Rainbow, *Rising* |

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

## Local farm names (`/etc/hosts`)

Stock Ubuntu has no DNS for lab nicknames. Archive upload uses `ARCHIVE=gsmith@pony` from tracked `config`, so every DUT needs **`pony`** on the LAN:

```bash
# as root on the DUT — pony is the farm archive host
grep -q '[[:space:]]pony$' /etc/hosts || echo '192.168.50.190 pony' | sudo tee -a /etc/hosts
getent hosts pony   # expect 192.168.50.190
```

Add other farm peers the same way only when a study needs them by name (SSH/`TESTHOST`); `pony` is the one every box needs for `./upload`.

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

`config.local` is for **secrets only** (Slack webhook), not for farm knobs. See § Slack notify below.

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
| `SKIPLATENCY` | `1` on big multi-client faces | Skip `pgbench -l` + timing COPY/buckets/plots; TPS + OS metrics still land. Default `0` |
| `ARCHIVE` | upload target | Often overridden in `config.local` |

Spot-check after every pull: `git diff config` still shows the farm delta.

### Slack notify (`config.local`)

`util/notify-done` posts sweep-finished messages (`wl/select-faces`, `runset`, CBC wrappers). Empty URL = silent no-op. **Do not** put the webhook in tracked `config`.

On each DUT, as postgres, gitignored `config.local` next to `config` (same Incoming Webhook as decade / other farm boxes — copy from an existing host’s `config.local`, never from git):

```bash
# /var/lib/postgresql/pgbent/config.local  (mode 600, owner postgres)
SLACK_WEBHOOK_URL='https://hooks.slack.com/services/…'
```

`config` already sources `config.local` after the tracked knobs. Smoke when **idle**: `util/notify-done done "smoke test"`. Human recipe: [Setup]({{ '/setup/' | relative_url }}) § Finish notifications.

**Do not create or edit `config` / `config.local` / `params` while a `runset` / `select-faces` / CBC cell is live.** Scripts re-source those files mid-grid; a concurrent edit has caused missing knobs and weird face failures. Wait for the sweep to finish (or `stop-set`), then drop the file in.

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

## 8. Raise open-file limit (pgbench >1000 clients)

Stock Ubuntu soft `nofile` is **1024**. pgbench opens about one FD per client (plus a few), so high-client sockets cells die before they start:

```text
pgbench: error: need at least 1027 open files, but system limit is 1024
```

That is an **RLIMIT_NOFILE** problem on the **pgbench process** (and, under load, soft limits on the postmaster), not `fs.file-max`. Farm boxes that push past ~1000 clients (e.g. **`super`** 256-thread SELECT) need both:

1. **`/etc/security/limits.d/`** — so `sudo -u postgres` / SSH sessions get a higher soft+hard limit (`pam_limits` is already in `sudo` / `sshd` on Ubuntu).
2. **systemd drop-in for `postgresql@.service`** — Ubuntu’s default soft `LimitNOFILE` for services is still 1024 even when hard is large; raise soft+hard so backends can hold the connections.

```bash
# as root (bootstrap-farm-host packages also writes these)
sudo tee /etc/security/limits.d/99-pgbent-nofile.conf >/dev/null <<'EOF'
# pgbench ~1 FD/client; stock soft nofile=1024 fails above ~1000 clients
gsmith soft nofile 65536
gsmith hard nofile 65536
postgres soft nofile 65536
postgres hard nofile 65536
EOF

sudo mkdir -p /etc/systemd/system/postgresql@.service.d
sudo tee /etc/systemd/system/postgresql@.service.d/nofile.conf >/dev/null <<'EOF'
[Service]
LimitNOFILE=65536
EOF
sudo systemctl daemon-reload
# restart each online cluster so postmasters pick up LimitNOFILE
sudo systemctl restart postgresql@<N>-main
```

**Re-login (or open a new SSH session) after writing `limits.d`.** `pam_limits` applies at session start; an existing shell stays at soft **1024** even though the files are correct. Confirm in a **new** login:

```bash
ulimit -n                              # expect 65536 after re-login
sudo -u postgres bash -lc 'ulimit -n'  # expect 65536
# postmaster after restart:
pid=$(pgrep -u postgres -n postgres | head -1)
grep 'open files' /proc/$pid/limits
```

Also keep `max_connections` above the client grid (on **`super`**, `1200` is enough for a 1100-client probe). Raising `nofile` does not raise `max_connections`.

## 9. First smoke (before a study)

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

## 10. Platform / stability notes (fill per host)

Record anything that can impersonate a software regression:

- Cooling class (rack vs low-noise), BMC / IPMI present?
- Silent hard power-off under load (siren / **super** class) → prefer IPMI SEL + live `k10temp` before blaming the kernel
- NIC power management (court: EEE + ASPM — [DGX Spark]({{ '/platform/dgx-spark/' | relative_url }}))
- Which major holds **results** vs **test** clusters
- Optional later: second-grain **IPMI fan RPM** collector (`ipmitool`) — park until a DUT has working IPMI *and* boring Full-Speed fans stop being enough (first candidate: **super**)

### `super` (2026-12-11) — in progress

| Item | Status |
|------|--------|
| Agent SSH (`gsmith`, `id_ed25519_super`) | done |
| `/etc/hosts` → `pony` `192.168.50.190` | done |
| Passwordless sudo for `gsmith` | done (stage 1) |
| Packages (`dateutil`, `ipmitool`, …) | done — cleared unattended-upgrades/PackageKit squatters first |
| `/usr/local/bin/pgbent_*` + postgres sudoers | done |
| `results` + `metrics_info` | done (`metrics_map.csv` loaded) |
| `server` row (`./dmirow`) | done — H12DSI-N6 / EPYC 7702×256t / 503 GiB DDR4-2667 / Sabrent Rocket 5 1TB |
| Next studies | SELECT set **2** + ClickBench set **3** done. **OSM deferred** (disk). NUMA parked. **Queued:** extreme **`shared_buffers`** ladder on ~504 GB (first box large enough to observe) — see [pgbench-select.md]({{ '/plans/pgbench-select/' | relative_url }}) § Next on `super`. |
| PG `conf.d` | **done** (2026-12-13) — bottom `postgresql.conf` overrides removed; `conf/17/conf.d` copied. Active: **`osm-mem-512`** (192GB `shared_buffers`), **`select-clients-1200`**, stock `network` / `osm-sync-fast` / logging / general. Do not edit stock files — flip `.off`/`.conf` |
| `pgbent` checkout | farm-synced to GitHub `main` (`cf9a78a`); local bootstrap commits may still need push/pull |
| `DISKLIST` / `SUDODATA` | `nvme0n1` / `1` (tracked `config` delta) |
| Slack `config.local` | **done** (2026-12-13) — farm webhook in gitignored `config.local`; smoke `util/notify-done` OK |
| `MAX_WORKERS` | **`64`** (not auto/`nproc`) — half physical cores; desktop-trained auto is too worker-heavy here |
| `nofile` / pgbench >1000c | done — `limits.d` + `postgresql@.service.d` → soft/hard **65536** (§8) |
| Stability | FAN4/FAN6 Critical fixed by **reseating Arctic splitter/adapters**; under peak prepared SELECT fans ~2.1–2.8k RPM, CPU temps **~43/39 °C**. Set **2** ridge **1,666,417** TPS @ 1024c sockets prepared (`MAX_WORKERS=64`). See [pgbench-select plan]({{ '/plans/pgbench-select/' | relative_url }}) |
| Front-panel power / BMC | Intermittent “dead” power switch (2026-12-13): after a full **AC pull** the chassis button worked again — revised theory is a **wedged BMC**, not a loose header. Same class as the web-UI hang that took the console offline. Prefer `ipmitool` over the Java/Chrome KVM; AC cycle when even the BMC IP stops pinging. |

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

### Populate `server` (dmidecode)

After stage 3 and a sane `DISKLIST` in tracked `config`, fill the results `server` row from DMI / smartctl:

```bash
# as gsmith from the farm checkout — one sudo for probes, then postgres peer psql
cd /var/lib/postgresql/pgbent
./dmirow
```

`dmirow` does **not** run `psql` as root. It dumps `dmidecode` / `smartctl` once under `sudo` into a temp dir, parses as the login user, then inserts via `RESULTPSQL` or `sudo -u postgres psql` when the farm login has no DB role.
