# swl

**swl** is a lightweight, command-line AM DX / SWL logging and station-suggestion tool.

It is designed for:
- nighttime medium-wave DX listening
- SSH / terminal-based workflows
- editable, future-proof logs (Markdown + YAML)
- no database, no GUI, no heavy dependencies

The philosophy is:
> *Capture what you heard, suggest what it might be, confirm when you know.*

---

## Features (current)

- FCC-derived AM station cache (530–1700 kHz)
- Distance/bearing-aware station suggestions
- Day / night–aware ranking (`--when auto|day|night`)
- YAML + Markdown log entries (human-editable)
- Automatic timestamping (UTC + local)
- Optional weather + space-weather snapshot
- Structured confirmation via `match:` field
- Works cleanly over SSH (low RF noise setups)

---

## Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e .
````

---

## First-time setup

### View or create config

```bash
swl config
```

This creates (if missing):

```text
~/.config/swl/config.yaml
```

Example:

```yaml
qth:
  name: "San Diego County, CA"
  lat: 32.7867
  lon: -117.0178
paths:
  log_dir: "/home/derek/swl-logs"
  cache_dir: "/home/derek/.local/share/swl"
editor: "nvim"
```

---

## Station cache

### Build / refresh the FCC station cache

```bash
swl stations update
```

Force refresh:

```bash
swl stations update --force
```

Override the FCC URL (advanced):

```bash
swl stations update --url "https://transition.fcc.gov/fcc-bin/amq?...&list=4"
```

---

## Suggesting stations

### Basic suggestion

```bash
swl suggest 760
```

### Force night or day behavior

```bash
swl suggest 760 --when night
swl suggest 760 --when day
```

### What “auto” means

`--when auto` (default) treats **18:00–05:59 local time** as night.
This will later be upgraded to sunrise/sunset logic.

---

## Logging receptions

### Log an unidentified station (most common DX workflow)

```bash
swl log 760 --tag unid --note "Weak Spanish talk, possible sports"
```

This creates a Markdown file with:

* timestamps
* conditions
* candidate list
* editable notes

### Log a known station (confirmed at creation time)

```bash
swl log 1000 --match KCEO --tag local --note "Strong daytime groundwave"
```

This immediately sets a structured `match:` entry.

### Back-date a log entry

```bash
swl log 640 --at "2026-02-01 02:15" --tag unid
```

Interpret timestamp as UTC:

```bash
swl log 640 --at "2026-02-01T02:15Z" --utc
```

### Open editor immediately after creation

```bash
swl log 760 --edit
```

---

## Confirming stations (`swl match`)

### Confirm a previously logged UNID

```bash
swl match path/to/log.md --callsign WJR --freq 760
```

### Overwrite an existing match

```bash
swl match path/to/log.md --callsign KFI --freq 640 --force
```

### What `match` writes

Example YAML front matter:

```yaml
match:
  callsign: KCEO
  facility_id: 34459
  frequency_khz: 1000
  city: SAN DIEGO
  state: CA
  country: US
  dist_km: 12.3
  bearing_deg: 274
  power_day_w: 5000
  power_night_w: 5000
```

This enables later analysis without parsing free-text notes.

---

## Log file format

Each log is a standalone Markdown file:

```markdown
---
ts_utc: 2026-02-01T02:35:12Z
ts_local: 2026-01-31T18:35:12-08:00
freq_khz: 760
mode: AM
candidates:
  - callsign: WJR
    community: Detroit
    state: MI
    dist_km: 3070
    bearing_deg: 63
    score: 0.72
match: null
tags: [unid]
---
Heard male talk with music bed. Possible ID at :58.
```

You are encouraged to edit these files by hand.

---

## Typical workflows

### Nighttime DX session

1. Tune unfamiliar signal
2. Run:

   ```bash
   swl suggest 760 --when night
   ```
3. Log:

   ```bash
   swl log 760 --tag unid
   ```
4. Later, confirm:

   ```bash
   swl match <logfile> --callsign WJR
   ```

### Known local station

```bash
swl log 1000 --match KCEO --tag local
```

---

## Planned upgrades

### Near-term (already designed)

* Sunrise/sunset-based `--when auto` (Astral / NOAA)
* Country filtering for suggestions (`--country US`)
* `swl find` (search logs by freq, tag, callsign)
* `swl stats` (most-heard freqs, confirmed stations, etc.)

### Medium-term

* Audio recording attachment to logs
* Directional vs nondirectional hints
* Better night/day facility weighting
* Export formats (CSV, ADIF-like)

### Explicitly not planned

* GUI
* SQLite / heavy database
* Automatic “you are hearing X” assertions

---

## Design principles

* **Human-readable first**
* **Editable logs**
* **Authoritative data sources**
* **No hidden state**
* **SSH-friendly**

---

## License

MIT (or your preferred license)

