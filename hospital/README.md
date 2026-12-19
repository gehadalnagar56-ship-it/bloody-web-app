# hospital/

**You own:** the hospital desk.

## Your files

| File | What it is |
| --- | --- |
| `routes.py` | the page, the hospital's requests, its stock and its profile |
| `pages/hospital.html` | the page |
| `static/css/hospital.css`, `static/js/hospital.js` | its styles and its JavaScript |
| `tests/test_hospital.py` | your tests |

## Your URLs

| Endpoint | What it does |
| --- | --- |
| `GET /hospital` | the page (Hospital_Staff only) |
| `GET /api/hospital/requests` | this hospital's requests |
| `POST /api/hospital/requests` | create a request |
| `POST /api/hospital/requests/<id>/cancel` | cancel an own pending request |
| `GET /api/hospital/stock` | this hospital's stock |
| `GET /api/hospital/profile` | this hospital's details |
| `PUT /api/hospital/profile` | edit this hospital's details |

The page loads its own assets from `/static/hospital/...`.

The request endpoints used to be `/api/requests` and `/api/profile`. They are
now under `/api/hospital/` so this folder owns them outright, and
`static/js/hospital.js` calls the new paths.

## What you may import

```python
from login.auth import HOSPITAL_ROLE, api_role, page_role, is_valid_phone
from data.db import _insert_id, get_db
```

## What you must not do

- Do not import from `admin`, `donation_center` or `login.routes`. Only the
  guards and helpers in `login/auth.py` are for sharing.
- Do not change the tables in `data/database/`. Ask the data owner.
- Approving a request is the donation centre's job. If you need a request
  status the database does not have yet, ask the data owner to add it.

## Run your tests

```bash
python -m unittest hospital.tests.test_hospital -v
```
