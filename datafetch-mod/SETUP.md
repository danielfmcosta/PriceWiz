# PriceWiz Data-Fetch — Raspberry Pi 3 Setup Guide

End-to-end guide for deploying the **data-fetch module** onto a Raspberry
Pi 3 (the device under test). Following it from top to bottom takes a bare
Raspberry Pi OS install to a Pi that produces **every** `~/.pricewiz/*.data`
file on a sensible schedule.

It covers, in order: OS prep, **every dependency**, **every API key**, **every
configuration input** that `pricewiz_fetch.py` reads, a manual smoke test, and
the full set of systemd timers.

> Companion docs: `OUTPUT_FILES.md` (what each file contains), `README.md`
> (module design + full CLI).

---

## 0. Everything `pricewiz_fetch.py` needs (checklist)

| Category | Item | Required for | Provided in |
|---|---|---|---|
| Runtime | Python 3.8+ | everything | Step 2 |
| Dependency | `requests` | OMIE, weather, CO2, ENTSO-E, geocoding | Step 2 |
| Dependency | `pandas` | OMIE parsing (`omie.data`) | Step 2 |
| Dependency | `openpyxl` | `profile.data` (reads the `.xlsx`) | Step 2 |
| API key | `ENTSOE_API_KEY` | `future_*.data`, `past_*.data` | Step 4 |
| API key | `ELECTRICITYMAPS_API_KEY` | `co2.data` | Step 4 |
| Config | `config.json` | paths + tuning (has built-in defaults) | Step 3 |
| Config input | `Perfil_..._E-REDES_2026.xlsx` | `profile.data` | Step 3 |
| Config input | `postalcode.data` | `weather.data`, `future/past_*.data` | Step 5 |
| Config | correct system clock (NTP) | ENTSO-E time windows | Step 2 |
| Output | `~/.pricewiz/` (auto-created) | all writers | — |

No key is needed for **OMIE, ERSE, company tariffs, weather or profile** —
those run with dependencies alone.

---

## 1. Assumptions

- **Hardware:** Raspberry Pi 3 (Model B / B+), armv7/aarch64.
- **OS:** Raspberry Pi OS (Bookworm or Bullseye), Debian-based, headless fine.
- **Network:** internet access (OMIE, Open-Meteo, ENTSO-E, Electricity Maps,
  and the Zippopotam geocoder are all reached over HTTPS).
- You access the Pi via **RealVNC** (no SSH). Run every command below in a
  terminal **on the Pi itself** — open one from the VNC desktop
  (Menu → Accessories → Terminal).

---

## 2. Prepare the Pi — runtime, dependencies, clock (one-time)

In a terminal on the Pi, install Python and the three third-party packages. Prefer the
distro packages — they are pre-built ARM binaries, so you avoid a multi-minute
source compile of pandas/numpy on the Pi 3:

```bash
sudo apt update
sudo apt install -y python3 python3-pip \
                    python3-requests python3-pandas python3-openpyxl
```

> Using a virtualenv instead? `pip install requests pandas openpyxl` works,
> and on Raspberry Pi OS pip pulls pre-built wheels from
> [piwheels](https://www.piwheels.org/) by default, so it stays reasonably
> fast. Plain `pip` on other distros may compile pandas/numpy for several
> minutes.

Make sure the clock is correct — ENTSO-E requests are built from UTC time
windows, so a wrong clock yields empty/misaligned forecasts:

```bash
sudo timedatectl set-ntp true
timedatectl status        # check "System clock synchronized: yes"
```

Verify the toolchain:

```bash
python3 --version            # expect 3.8+ (validated on 3.8 through current)
python3 -c "import requests, pandas, openpyxl; print('deps OK')"
```

---

## 3. Copy the module and its config input to the Pi

The systemd units expect the script at **`~/pricewiz/`** (lowercase, no
`datafetch-mod`). In a terminal **on the Pi** (opened from the VNC desktop),
clone the repo directly — no workstation involved:

```bash
git clone <repo-url> ~/PriceWiz
# the module then lives at ~/PriceWiz/datafetch-mod
```

> No git remote reachable from the Pi? Copy the `datafetch-mod` folder across
> with **RealVNC Viewer's file transfer** (the file-transfer button on the VNC
> toolbar at the top of the window), or sneakernet it on a USB stick.

Then stage the runtime files into `~/pricewiz/`:

```bash
mkdir -p ~/pricewiz
cp ~/PriceWiz/datafetch-mod/pricewiz_fetch.py \
   ~/PriceWiz/datafetch-mod/config.json \
   ~/PriceWiz/datafetch-mod/Perfil_Consumo_Injeção_E-REDES_2026.xlsx \
   ~/pricewiz/
```

**About `config.json`:** every key has a built-in default, so the file is
optional — but copying it keeps behaviour explicit. Paths inside it
(`output_folder`, the per-writer filenames) and tuning knobs (`omie` lookback,
`entsoe.future_hours`, `entsoe.past_days`, `entsoe.request_pause_seconds`) all
live here. `profile.input_file` is resolved **relative to the script's
directory**, which is why the workbook must sit next to `pricewiz_fetch.py` in
`~/pricewiz/`. The script looks for config at `./config.json` first, then
`~/.pricewiz/config.json`.

---

## 4. Install the API keys (by hand — they are git-ignored)

`api_keys.env` is `.gitignore`d so secrets never reach the repo — it will
**not** arrive via `git clone`. Since it is just two lines, the simplest path
is to create it directly on the Pi with a text editor:

```bash
nano ~/pricewiz/api_keys.env
```

Paste these two lines, substituting your real tokens:

```bash
export ENTSOE_API_KEY="your-entsoe-token"
export ELECTRICITYMAPS_API_KEY="your-electricitymaps-token"
```

Save (Ctrl-O, Enter) and exit (Ctrl-X), then lock down the permissions so only
your user can read the tokens:

```bash
chmod 600 ~/pricewiz/api_keys.env
```

> Prefer not to retype the tokens? Copy your existing `api_keys.env` across
> with RealVNC Viewer's file-transfer button instead.

It defines the two tokens the fetcher reads from the environment:

| Variable | Needed for | Where to get it |
|---|---|---|
| `ENTSOE_API_KEY` | `future_*.data`, `past_*.data` | https://transparency.entsoe.eu → My Account → Web API Security Token |
| `ELECTRICITYMAPS_API_KEY` | `co2.data` | https://portal.electricitymaps.com → API Tokens |

The file uses `export VAR=...` lines so you can `source` it for manual runs
(Step 6). systemd needs a second, de-exported copy — created in Step 7.

> With no tokens at all you still get `omie.data`, `erse.data`, `comp.data`,
> `weather.data` and `profile.data`; only the ENTSO-E and CO2 writers need keys.

---

## 5. Set the location

The weather and ENTSO-E fetchers need a Portuguese postal code. It is resolved
from two sources, **in this priority order**:

1. `~/.pricewiz/postalcode.data` — plain text (`4250-320`) or JSON.
2. The GUI's energy-profile file, via `config.json` →
   `postalcode.fallback_energy_profile`. It is set to
   `~/Desktop/Pricewiz/gui-mod/data/user_energy_profile.json` (the `~` is
   expanded, so on the Pi this is `/home/pi/Desktop/Pricewiz/gui-mod/...`).
   The GUI writes this file's `"local"` field when the user submits their
   profile. **Adjust that config value if your gui-mod lives elsewhere** — the
   path is case-sensitive.

Because `postalcode.data` is checked **first**, a non-empty value there
**overrides** the GUI. So:

- **To let the GUI/user own the location** (recommended for production): leave
  `postalcode.data` empty or absent and wait for the first profile submission.
  Weather and generation data stay empty until then; ERSE/company/profile/OMIE
  /CO2 are unaffected.
- **To pin a location now** (e.g. DUT bring-up): write one explicitly —
  ```bash
  mkdir -p ~/.pricewiz
  echo "4250-320" > ~/.pricewiz/postalcode.data
  ```
  Clear it later (`> ~/.pricewiz/postalcode.data`) to hand control back to the GUI.

A missing/malformed postal code aborts only the weather + ENTSO-E writers.

---

## 6. First manual run (smoke test)

Source the keys, then run everything once — this proves connectivity, tokens
and the workbook before you hand control to systemd:

```bash
cd ~/pricewiz
source api_keys.env
python3 pricewiz_fetch.py --include-past -v
```

Expect a summary ending `results=...=ok` and these files present:

```bash
ls -1 ~/.pricewiz
# erse.data comp.data profile.data omie.data weather.data co2.data
# future_eolic.data future_solar.data
# past_eolic.data past_solar.data past_hydric.data past_gas.data ...
```

Sanity-check that the generation series are not empty:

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

## 7. Schedule everything with systemd (user timers)

The module ships **six** units in `datafetch-mod/systemd/`, each matched to how
often its source data actually changes:

| Timer | Runs | Cadence | Needs a key? |
|---|---|---|---|
| `pricewiz-omie.timer` | `--omie-only` | every 30 min + boot | no |
| `pricewiz-erse.timer` | `--erse-only`, `--company-only`, `--profile-only` | Mon 03:00 + boot | no |
| `pricewiz-weather.timer` | `--weather-only` | every 3 h + boot | no |
| `pricewiz-co2.timer` | `--co2-only` | hourly + boot | **yes** |
| `pricewiz-entsoe-future.timer` | `--entsoe-future-only` | hourly + boot | **yes** |
| `pricewiz-entsoe-past.timer` | `--entsoe-past-only` | Mon 04:00 | **yes** |

The static, table/file-driven datasets (ERSE tariffs, company tariffs, the
annual profile) are folded into the single `pricewiz-erse` one-shot — they all
share the same "rarely changes" profile, so they don't need timers of their own.

### 7a. Provide keys to systemd (one extra file)

systemd's `EnvironmentFile=` does **not** understand the `export ` prefix used
in `api_keys.env`, so the three keyed services point at a de-exported copy.
Create it once:

```bash
sed 's/^export //' ~/pricewiz/api_keys.env > ~/pricewiz/api_keys.systemd.env
chmod 600 ~/pricewiz/api_keys.systemd.env
```

> Re-run this `sed` whenever you rotate a key in `api_keys.env`.

### 7b. Install and enable the timers

```bash
mkdir -p ~/.config/systemd/user
cp ~/PriceWiz/datafetch-mod/systemd/*.service \
   ~/PriceWiz/datafetch-mod/systemd/*.timer \
   ~/.config/systemd/user/

systemctl --user daemon-reload
systemctl --user enable --now \
    pricewiz-omie.timer pricewiz-erse.timer pricewiz-weather.timer \
    pricewiz-co2.timer pricewiz-entsoe-future.timer pricewiz-entsoe-past.timer

# Keep user services running after you log out (required for timers to fire)
sudo loginctl enable-linger "$USER"
```

> If you deployed **without** API keys, simply skip enabling the three keyed
> timers (`co2`, `entsoe-future`, `entsoe-past`) and `api_keys.systemd.env`.

### 7c. Inspect

```bash
systemctl --user list-timers 'pricewiz-*'
journalctl --user -u pricewiz-co2.service -f
systemctl --user start pricewiz-entsoe-past.service   # run one now, on demand
```

---

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ENTSO-E API key not found` | `api_keys.env` not sourced (manual) or `api_keys.systemd.env` missing/empty (systemd, Step 7a). |
| `requests not installed` | `sudo apt install python3-requests`. |
| `pandas not installed` (OMIE skipped) | `sudo apt install python3-pandas`. |
| `profile.data` not written | workbook not in `~/pricewiz/`, or `openpyxl` missing. |
| `co2.data` missing on a default run | `ELECTRICITYMAPS_API_KEY` absent — the CO2 writer is skipped silently by design. |
| Weather/ENTSO-E abort with a postal-code error | no `~/.pricewiz/postalcode.data` and no GUI fallback — see Step 5. |
| `past_*` files all zero | clock wrong (run `timedatectl set-ntp true`) — UTC windows must be correct. |
| OMIE `HTTP 404` for a day; `past_coal` all zeros | normal — unpublished day is zero-filled; PT reports no coal. |
| Timers never fire after logout | `sudo loginctl enable-linger "$USER"`. |

---

## 9. Update procedure

When the module changes upstream:

```bash
cd ~/PriceWiz && git pull
cp datafetch-mod/pricewiz_fetch.py datafetch-mod/config.json ~/pricewiz/
cp datafetch-mod/systemd/*.service datafetch-mod/systemd/*.timer \
   ~/.config/systemd/user/      # only if units changed
systemctl --user daemon-reload  # only if units changed
```

`api_keys.env`, `api_keys.systemd.env` and `~/.pricewiz/*.data` are untouched
by updates. After rotating a key, re-run the Step 7a `sed`.
