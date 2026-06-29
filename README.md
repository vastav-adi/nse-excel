# NSE Option Chain Tracker

A FastAPI backend that polls the NSE option chain every few minutes, stores each
snapshot in PostgreSQL, and exposes the data over a REST API.

- **FastAPI** for the API
- **PostgreSQL** + **SQLAlchemy 2.0** ORM for storage
- **Alembic** for migrations
- **APScheduler** for the periodic NSE poll (default: every 5 minutes)

## Architecture

```
NSE  ──>  nse_client.py  ──>  service.py  ──>  PostgreSQL
                                  ^                 |
APScheduler (scheduler.py) ───────┘                v
                                            FastAPI (api/routes.py)
```

Each poll creates one `option_chain_snapshots` row per symbol plus one
`option_data` row per strike/leg (CE & PE). Snapshots are immutable, so history
is preserved and you can diff OI/IV over time.

## Setup

1. Create and activate a virtualenv, then install deps:

   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. Start PostgreSQL and create the database:

   ```bash
   createdb option_chain
   ```

3. Configure the app:

   ```bash
   cp .env.example .env
   # edit DATABASE_URL, NSE_SYMBOLS, FETCH_INTERVAL_MINUTES as needed
   ```

4. Run migrations:

   ```bash
   alembic upgrade head
   ```

5. Start the API (the scheduler runs inside the same process):

   ```bash
   uvicorn app.main:app --reload
   ```

Interactive docs: http://localhost:8000/docs

## Configuration (`.env`)

| Variable                 | Default                  | Purpose                                  |
|--------------------------|--------------------------|------------------------------------------|
| `DATABASE_URL`           | local postgres           | SQLAlchemy connection string             |
| `NSE_SYMBOLS`            | `NIFTY,BANKNIFTY`        | Comma-separated symbols to poll          |
| `FETCH_INTERVAL_MINUTES` | `5`                      | Poll interval                            |
| `ENABLE_SCHEDULER`       | `true`                   | Run the background poller in this process|
| `NSE_REQUEST_TIMEOUT`    | `15`                     | Per-request timeout (seconds)            |

Indices (`NIFTY`, `BANKNIFTY`, `FINNIFTY`, `MIDCPNIFTY`, `NIFTYNXT50`) use NSE's
`option-chain-indices` endpoint; anything else is treated as an equity.

## REST API (`/api/v1`)

| Method | Path                                   | Description                              |
|--------|----------------------------------------|------------------------------------------|
| GET    | `/health`                              | Liveness + config                        |
| GET    | `/api/v1/symbols`                      | Configured symbols                       |
| GET    | `/api/v1/status`                       | Latest snapshot summary per symbol       |
| GET    | `/api/v1/snapshots?symbol=&limit=&offset=` | List snapshots (newest first)        |
| GET    | `/api/v1/snapshots/{id}`               | Snapshot with all option rows            |
| GET    | `/api/v1/snapshots/{id}/options?expiry=&option_type=` | Filtered option rows       |
| GET    | `/api/v1/option-chain/{symbol}/latest` | Latest stored chain for a symbol         |
| POST   | `/api/v1/fetch/{symbol}`               | Fetch a symbol from NSE on demand        |

## Notes on NSE access

NSE gates its JSON API behind cookies handed out on the homepage, so the client
primes a session (homepage → option-chain page) before calling the API and
re-primes once on a 401/403. NSE may still rate-limit or block server IPs;
running from a residential IP or behind a proxy is more reliable. The poller is
resilient — a failure for one symbol is logged and skipped without affecting the
others or the schedule.

## Migrations

```bash
# after changing models.py
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```
