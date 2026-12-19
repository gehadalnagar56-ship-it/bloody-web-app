# donation_center/

**You own:** the donation centre desk (the blood bank side of the project).

## Your files

| File | What it is |
| --- | --- |
| `routes.py` | the page, requests, stock, donors and the centre's profile |
| `pages/donation-center.html` | the page |
| `static/css/donation-center.css` | its styles |
| `static/js/donation-data.js` | loads the centre's profile and stock into the page |
| `static/js/donation-center.js` | the page behaviour |
| `tests/test_donation_center.py` | your tests |

## Your URLs

| Endpoint | What it does |
| --- | --- |
| `GET /donation-center` | the page (Bank_Staff only) |
| `GET /api/donation-center/requests` | pending requests plus the ones this centre took |
| `POST /api/donation-center/requests/<id>/approve` | approve: moves the blood to the hospital |
| `POST /api/donation-center/requests/<id>/cancel` | cancel a pending request |
| `GET /api/donation-center/stock` | this centre's stock |
| `POST /api/donation-center/stock` | set one blood type's quantity |
| `GET /api/donation-center/donors` | donor list |
| `POST /api/donation-center/donors` | add a donor |
| `DELETE /api/donation-center/donors/<id>` | remove a donor |
| `GET /api/donation-center/profile` | this centre's details |
| `PUT /api/donation-center/profile` | edit this centre's details |

The page loads its own assets from `/static/donation-center/...`.

The endpoints used to be `/api/requests`, `/api/bank-stock`, `/api/donors` and
`/api/profile`. They are now under `/api/donation-center/` so this folder owns
them outright, and both JavaScript files call the new paths.

Approving a request is the one place where two tables change together: it takes
the units out of `Bank_Stock`, puts them into `Hospital_Stock` and writes a row
into `Transfers`. Keep all three in one transaction if you change it.

## What you may import

```python
from login.auth import BANK_ROLE, api_role, page_role, is_valid_phone
from data.db import DATABASE_ERRORS, _insert_id, get_db
```

## What you must not do

- Do not import from `admin`, `hospital` or `login.routes`.
- Do not change the tables in `data/database/`. Ask the data owner.

## Run your tests

```bash
python -m unittest donation_center.tests.test_donation_center -v
```
