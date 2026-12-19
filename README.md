# Bloody Web

[![tests](https://github.com/gehadalnagar56-ship-it/bloody_web/actions/workflows/tests.yml/badge.svg)](https://github.com/gehadalnagar56-ship-it/bloody_web/actions/workflows/tests.yml)

A blood-bank network: hospitals ask for blood, donation centres answer, and a
system administrator keeps the network running.

## The five parts

| Folder | What it is |
| --- | --- |
| `login/` | accounts, sessions, the landing page, password reset by email |
| `admin/` | the System_Admin console, statistics, the audit log, CSV exports |
| `hospital/` | the hospital desk: request blood, track requests, see who can supply |
| `donation_center/` | the donation-centre desk: approve requests, stock, donors |
| `data/` | the schema, the seed data, the migrations and the shared rules |

Two supporting folders: `assistant/` is the Arabic helper panel, and the files
at the root (`app.py`, `config.py`, `testkit.py`) build and test the project.

## Run it

```bash
pip install -r requirements.txt
python app.py
```

The first start creates the database, seeds the network and applies the
migrations. Then open http://127.0.0.1:5000.

## Test it

```bash
python -m pytest -q
```

Every part has its own tests in its own `tests/` folder.

## Deploy

Vercel runs `api/index.py` (see `parts-shared/vercel.json`), Render uses
`render.yaml`. On Vercel the database must be PostgreSQL through `DATABASE_URL`,
because the local filesystem is temporary.
