# Checkpoint — NSE Option Chain Tracker

_Last updated: 2026-06-29 (evening)_

## Status: ✅ Built, tested, and deployed live on https://app.adityuh.com

---

## Changelog

### 2026-07-07 — Phase 2: CSV endpoint for Excel / Google Sheets
- New endpoint `GET /api/v1/option-chain/{symbol}/latest.csv` in `app/api/routes.py`
  — serves the latest stored snapshot as CSV (media type `text/csv`,
  `Cache-Control: public, max-age=60`). Reuses `crud.get_latest_snapshot`, so it
  rides the existing 5-min APScheduler poll (no new server-side refresh logic).
  - `?layout=chain` (default): wide `CE… | STRIKE | PE…` grid, auto-picks the
    nearest non-past expiry.
  - `?layout=long`: one tidy row per leg (symbol/fetched_at/underlying + all fields),
    good for pivots. `?expiry=DD-Mon-YYYY` filters either layout.
- **Google Sheets:** `=IMPORTDATA("https://app.adityuh.com/api/v1/option-chain/NIFTY/latest.csv")`
  (auto-refresh ~hourly). **Excel:** Data → From Web → same URL → set refresh interval.
- Fixed a stray `I` typo (syntax error) at end of line 140 in `app/nse_client.py`
  that was blocking app import.
- Deployed: `pm2 restart optionchain-api`. Verified live on app.adityuh.com (both
  layouts, correct headers, nearest-expiry defaulting).

### 2026-06-29 (evening) — Dashboard volume view + ATM range filter
- `frontend/dist/index.html`: added a **Volume (Vol) column** for both CE and PE
  sides, rendered with an inline horizontal **bar graph** scaled to the max
  traded volume across visible strikes (`volCell` / `total_traded_volume`).
- Strike table now shows only strikes within **±1500 points of ATM** (`RANGE`),
  instead of the full chain, to keep the view focused and fast.
- New table layout: `OI · Chg OI · Vol · IV · LTP | STRIKE | LTP · IV · Vol · Chg OI · OI`.
- Static file — served directly by `hello-gang/server.js`; **no restart needed**.
  Verified live: served `index.html` md5 matches local (10128 bytes).

### 2026-06-29 (early) — Initial build, NSE API rework, deploy
- See sections below — full build, tests, Postgres, Cloudflare Tunnel deploy.

A FastAPI backend polls the NSE option chain every 5 min, stores snapshots in
Postgres, and serves a REST API. A static dashboard frontend is served on the
public domain via the existing Cloudflare Tunnel.

---

## Running services

| Component | Manager | Name / Container | Port (internal) | Notes |
|-----------|---------|------------------|-----------------|-------|
| Frontend  | pm2     | `hello-gang-frontend` (id 1) | `3000` | `hello-gang/server.js`; serves tracker build + proxies `/api`→8000 |
| Backend   | pm2     | `optionchain-api` (id 2)     | `8000` | `run-backend.sh` → uvicorn `app.main:app` |
| Database  | Docker  | `optionchain-pg`             | `5432` | Postgres 16, volume `optionchain_pgdata`, `--restart unless-stopped` |

Untouched, unrelated: pm2 `api-server` (id 0, `hello/server.js`, :8080 → api.adityuh.com).

## Public exposure

Cloudflare Tunnel (`cloudflared`, `/etc/cloudflared/config.yml`):
- `app.adityuh.com` → `127.0.0.1:3000`  ← **this project**
- `api.adityuh.com` → `127.0.0.1:8080`  (other app, untouched)
- `ssh.adityuh.com` → `ssh://localhost:22`

`server.js` serves the static dashboard AND reverse-proxies `/api/*` →
`127.0.0.1:8000`, so everything is one origin (no extra Cloudflare ingress/DNS).

---

## Verified end-to-end

- `https://app.adityuh.com/` → tracker UI ✅
- `https://app.adityuh.com/api/v1/symbols` → `["NIFTY","BANKNIFTY"]` ✅
- Live NSE fetch: NIFTY 498 rows, BANKNIFTY 734 rows, real underlying values, stored in Postgres ✅
- pytest: 11 passed ✅
- Migrations applied: tables `option_chain_snapshots`, `option_data`, `alembic_version` ✅

## Reboot-safety

- `pm2 save` done; `pm2-raptor.service` (systemd) **enabled** → apps resurrect on boot.
- Postgres container `--restart unless-stopped` → auto-starts on boot.

---

## Environment quirks (important)

1. **pm2 is only in node v24.13.0**, not the default v24.16.0. Always:
   ```bash
   export PATH="/home/raptor/.nvm/versions/node/v24.13.0/bin:$PATH"
   ```
   Use `pm2 jlist` for reliable output in non-TTY shells.

2. **No pip / venv / ensurepip** on this box. Python deps live in a gitignored
   project dir `.pylibs/` (installed via `pip --target`). Run anything with:
   ```bash
   PYTHONPATH=/home/raptor/Desktop/Dev/excel-strike-price/.pylibs python3 -m <tool>
   ```

3. **NSE changed their API.** Old `option-chain-indices` now 404s. Client uses:
   - `GET /api/option-chain-contract-info?symbol=SYM` → expiry list
   - `GET /api/option-chain-v3?type=Indices&symbol=SYM&expiry=DD-Mon-YYYY` (per expiry)
   Merges nearest `NSE_MAX_EXPIRIES` (default 2). Bid/ask fields renamed
   (`buyPrice1`/`sellPrice1`…); parser accepts both old and new schemes.

---

## Key files

- `app/` — FastAPI app (config, database, models, schemas, crud, service, nse_client, scheduler, api/routes, main)
- `run-backend.sh` — pm2 launcher (sets PYTHONPATH, runs uvicorn on :8000)
- `.env` — runtime config (DATABASE_URL, NSE_SYMBOLS, FETCH_INTERVAL_MINUTES, NSE_MAX_EXPIRIES)
- `frontend/dist/index.html` — self-contained static dashboard (no build step)
- `alembic/` + `alembic.ini` — migrations (`0001_initial`)
- `tests/` — pytest suite (SQLite-backed, mocked NSE)
- `Dockerfile`, `docker-compose.yml` — alternative containerized run
- `hello-gang/server.js` — repurposed to serve this frontend + proxy
- `hello-gang/server.js.portfolio.bak` — original portfolio server (for restore)

---

## Common operations

```bash
export PATH="/home/raptor/.nvm/versions/node/v24.13.0/bin:$PATH"
export PYL=/home/raptor/Desktop/Dev/excel-strike-price/.pylibs

pm2 jlist                          # status (JSON)
pm2 logs optionchain-api           # backend logs
pm2 restart optionchain-api        # restart backend after code change
pm2 restart hello-gang-frontend    # restart frontend after server.js/dist change

# DB
docker exec -it optionchain-pg psql -U postgres -d option_chain

# Migrations / tests (from project dir)
PYTHONPATH=$PYL python3 -m alembic upgrade head
PYTHONPATH=$PYL python3 -m pytest -q

# Manual fetch
curl -s -X POST http://127.0.0.1:8000/api/v1/fetch/NIFTY
```

## To restore the old portfolio on app.adityuh.com

```bash
cp /home/raptor/Desktop/Dev/hello-gang/server.js.portfolio.bak \
   /home/raptor/Desktop/Dev/hello-gang/server.js
export PATH="/home/raptor/.nvm/versions/node/v24.13.0/bin:$PATH"
pm2 restart hello-gang-frontend
```

---

## Open / optional follow-ups

- Rename pm2 app `hello-gang-frontend` → `optionchain-frontend` (delete + start + save).
- Tune `NSE_MAX_EXPIRIES` in `.env` if more expiries per snapshot are wanted.
- Add a retention/cleanup job for old snapshots (table grows ~1.2k rows / 5 min / symbol).
- Optional: Makefile / CI workflow.
