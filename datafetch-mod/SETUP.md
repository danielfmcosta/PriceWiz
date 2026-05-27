# PriceWiz Data-Fetch — Raspberry Pi 3 Setup Guide

Step-by-step guide for deploying the **data-fetch module** onto a Raspberry
Pi 3 (the device under test). It takes you from a bare Raspberry Pi OS
install to a Pi that produces every `~/.pricewiz/*.data` file on a schedule.

> This is the deployment guide. For *what each file contains* see
> `OUTPUT_FILES.md`; for the module's design and CLI see `README.md`.

---

## 0. Assumptions

- **Hardware:** Raspberry Pi 3 (Model B / B+), armv7/aarch64.
- **OS:** Raspberry Pi OS (Bookworm or Bullseye), Debian-based, headless is fine.
- **Network:** the Pi has internet access (OMIE, Open-Meteo, ENTSO-E and
  Electricity Maps are all fetched over HTTPS).
- You can reach the Pi over SSH and know its hostname/IP (`pi@raspberrypi.local`
  is used as a placeholder below).

---

## 1. What has to travel to the Pi

| Item | Why | Ships via git? |
|---|---|---|
| `pricewiz_fetch.py` | the fetcher | yes |
| `config.json` | paths + tuning | yes |
| `Perfil_Consumo_Injeção_E-REDES_2026.xlsx` | source for `profile.data` (~1.8 MB) | yes |
| `systemd/*.service`, `systemd/*.timer` | scheduling units | yes |
| **`api_keys.env`** | **API tokens — `.gitignored`, so it will NOT arrive via `git clone`** | **NO — copy by hand** |

The key file is deliberately git-ignored so secrets never reach the repo.
That means after cloning you must copy `api_keys.env` to the Pi separately
(Step 4).

---

## 2. Prepare the Pi (one-time)

SSH in, then install Python and the runtime dependencies. The fetcher needs
three third-party packages: **requests**, **pandas** (OMIE parsing) and
**openpyxl** (reads the E-REDES workbook for `profile.data`).

On a Pi, prefer the distro packages — they are pre-built ARM binaries, so you
avoid a slow source compile of pandas/numpy:

```bash
sudo apt update
sudo apt install -y python3 python3-pip \
                    python3-requests python3-pandas python3-openpyxl
```

> If you use a virtualenv instead, `pip install requests pandas openpyxl`
> works too, but on the Pi 3 pandas/numpy may compile for several minutes.
> Installing from [piwheels](https://www.piwheels.org/) (default on Raspberry
> Pi OS) gives pre-built wheels and is much faster.

Verify the toolchain:

```bash
python3 --version            # expect 3.8+ (works on 3.8 through current)
python3 -c "import requests, pandas, openpyxl; print('deps OK')"
```

---

## 3. Copy the module to the Pi

From your workstation, inside `PriceWiz/`:

```bash
# Option A — git clone (recommended; keeps history)
ssh pi@raspberrypi.local 'git clone <repo-url> ~/PriceWiz'
# the module then lives at ~/PriceWiz/datafetch-mod

# Option B — copy just this module
scp -r datafetch-mod pi@raspberrypi.local:~/PriceWiz-datafetch
```

The systemd units expect the script at **`~/pricewiz/`** (lowercase, no
`datafetch-mod`). Stage it there:

```bash
ssh pi@raspberrypi.local
mkdir -p ~/pricewiz
cp ~/PriceWiz/datafetch-mod/pricewiz_fetch.py \
   ~/PriceWiz/datafetch-mod/config.json \
   ~/PriceWiz/datafetch-mod/Perfil_Consumo_Injeção_E-REDES_2026.xlsx \
   ~/pricewiz/
```

---

## 4. Install the API keys (do this by hand)

`api_keys.env` is git-ignored, so copy it from your workstation directly:

```bash
# from your workstation, inside PriceWiz/datafetch-mod
scp api_keys.env pi@raspberrypi.local:~/pricewiz/
ssh pi@raspberrypi.local 'chmod 600 ~/pricewiz/api_keys.env'   # keep it private
```

The file holds two tokens the fetcher reads from the environment:

| Variable | Needed for | Get it from |
|---|---|---|
| `ENTSOE_API_KEY` | `future_*.data`, `past_*.data` | https://transparency.entsoe.eu → My Account → Web API Security Token |
| `ELECTRICITYMAPS_API_KEY` | `co2.data` | https://portal.electricitymaps.com → API Tokens |

> OMIE, ERSE, weather and the profile workbook need **no** key. So even with
> no tokens at all you still get `omie.data`, `erse.data`, `comp.data`,
> `weather.data` and `profile.data`.

---

## 5. Set the location

The weather and ENTSO-E fetchers need a Portuguese postal code. Provide one:

```bash
echo "4250-320" > ~/.pricewiz/postalcode.data    # ~/.pricewiz is auto-created on first run
```

(If the GUI module is also deployed, the fetcher falls back to
`../gui-mod/data/user_energy_profile.json`. For a stand-alone data-fetch Pi,
the `postalcode.data` file above is the simplest path.)

---

## 6. First manual run (smoke test)

Source the keys, then run once. This proves connectivity and the tokens
before you hand control to systemd:

```bash
cd ~/pricewiz
source api_keys.env
python3 pricewiz_fetch.py --include-past -v
```

Expected: a run summary ending `results=...=ok` and these files present:

```bash
ls -1 ~/.pricewiz
# erse.data comp.data profile.data omie.data weather.data co2.data
# future_eolic.data future_solar.data
# past_eolic.data past_solar.data past_hydric.data past_gas.data ...
```

Quick sanity check that the generation series are not empty:

```bash
python3 - <<'PY'
import json, pathlib
p = pathlib.Path.home() / ".pricewiz"
for f in ("future_solar", "past_eolic", "past_hydric"):
    d = json.loads((p / f"{f}.data").read_text())
    print(f"{f}: len={len(d)} max={max(d):.0f}")
PY
```

> `past_coal.data` being all-zero is **correct** — Portugal has retired its
> coal plants, so the zone reports no coal generation.

---

## 7. Schedule it with systemd (user timers)

The shipped units cover the two files that change often or matter at boot:

| Unit | Runs | Cadence | Needs a key? |
|---|---|---|---|
| `pricewiz-omie.timer` | `--omie-only` | every 30 min + at boot | no |
| `pricewiz-erse.timer` | `--erse-only` | Mondays 03:00 + at boot | no |

Install them:

```bash
mkdir -p ~/.config/systemd/user
cp ~/PriceWiz/datafetch-mod/systemd/pricewiz-omie.service \
   ~/PriceWiz/datafetch-mod/systemd/pricewiz-omie.timer \
   ~/PriceWiz/datafetch-mod/systemd/pricewiz-erse.service \
   ~/PriceWiz/datafetch-mod/systemd/pricewiz-erse.timer \
   ~/.config/systemd/user/

systemctl --user daemon-reload
systemctl --user enable --now pricewiz-omie.timer pricewiz-erse.timer

# Keep user services running after you log out (required for timers to fire)
sudo loginctl enable-linger "$USER"
```

Inspect:

```bash
systemctl --user list-timers 'pricewiz-*'
journalctl --user -u pricewiz-omie.service -f
```

### 7a. (Optional) Schedule the keyed fetchers too

The shipped timers do **not** schedule the ENTSO-E / CO2 / weather / profile
writers, and those need the tokens in the service environment. systemd's
`EnvironmentFile=` does **not** understand the `export ` prefix used in
`api_keys.env`, so create a plain (no-`export`) copy and point a service at it:

```bash
# strip the "export " prefix into a systemd-friendly env file
sed 's/^export //' ~/pricewiz/api_keys.env > ~/pricewiz/api_keys.systemd.env
chmod 600 ~/pricewiz/api_keys.systemd.env
```

Then add a unit, e.g. `~/.config/systemd/user/pricewiz-entsoe.service`:

```ini
[Unit]
Description=PriceWiz ENTSO-E + weather + CO2 fetch (one-shot)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
EnvironmentFile=%h/pricewiz/api_keys.systemd.env
ExecStart=/usr/bin/env python3 %h/pricewiz/pricewiz_fetch.py --entsoe-future-only
ExecStart=/usr/bin/env python3 %h/pricewiz/pricewiz_fetch.py --weather-only
ExecStart=/usr/bin/env python3 %h/pricewiz/pricewiz_fetch.py --co2-only
WorkingDirectory=%h/pricewiz
Nice=10
```

Pair it with a daily `.timer` (the forecasts refresh once a day). Keep the
heavy `--entsoe-past-only` pull as an occasional manual job — a full year is
~13 monthly requests per source and is not needed on a tight cadence.

---

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ENTSO-E API key not found` | `api_keys.env` not sourced (manual run) or not in `EnvironmentFile=` (systemd). |
| `requests not installed` | `sudo apt install python3-requests`. |
| `pandas not installed` (OMIE skipped) | `sudo apt install python3-pandas`. |
| `co2.data` missing on a default run | `ELECTRICITYMAPS_API_KEY` absent — the CO2 writer is skipped silently by design. |
| Weather/ENTSO-E abort with a postal-code error | no `~/.pricewiz/postalcode.data` and no GUI profile fallback — see Step 5. |
| OMIE `HTTP 404` for a day, `past_coal` all zeros | normal — unpublished day is zero-filled; PT reports no coal. |
| Timers never fire after logout | run `sudo loginctl enable-linger "$USER"`. |
| Clock wrong → ENTSO-E windows off | ensure NTP is on: `timedatectl set-ntp true`. |

---

## 9. Update procedure

When the module changes upstream:

```bash
cd ~/PriceWiz && git pull
cp datafetch-mod/pricewiz_fetch.py datafetch-mod/config.json ~/pricewiz/
systemctl --user daemon-reload     # only if a .service/.timer changed
```

`api_keys.env` and `~/.pricewiz/*.data` are untouched by updates.
