# admin/

**You own:** the System_Admin console.

## Your files

| File | What it is |
| --- | --- |
| `routes.py` | the page, the dashboard data and approving or rejecting accounts |
| `pages/admin.html` | the page |
| `static/css/admin.css`, `static/js/admin.js` | its styles and its JavaScript |
| `tests/test_admin.py` | your tests |

## Your URLs

`/admin`, `/api/admin/dashboard`, `/api/admin/users/<user_id>/approve`,
`/api/admin/users/<user_id>/reject`

The page loads its own assets from `/static/admin/...`.

## What you may change freely

Everything inside this folder: the layout of the console, which numbers you
show, how the account list looks. The dashboard reads the tables directly with
SQL, so you can add a card without touching another part.

## What you may import

```python
from login.auth import ADMIN_ROLE, api_role, page_role
from data.db import get_db
```

`page_role(ADMIN_ROLE)` guards the page, `api_role(ADMIN_ROLE, ...)` guards the
API. Both live in the login part because accounts are its business.

## What you must not do

- Do not import from `hospital` or `donation_center`. If the console needs
  something they own, ask them for an endpoint or read the table yourself.
- Do not change the tables in `data/database/`. Ask the data owner.

## Run your tests

```bash
python -m unittest admin.tests.test_admin -v
```
