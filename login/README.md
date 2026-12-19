# login/

**You own:** the landing page, signing in, registration, password reset, and
the guards the other four parts use.

## Your files

| File | What it is |
| --- | --- |
| `routes.py` | the page and the account API |
| `auth.py` | the guards (`api_role`, `api_login_required`, `page_role`) plus password hashing and phone validation |
| `mail.py` | the password reset email |
| `pages/index.html` | the landing page |
| `static/css/style.css`, `static/js/script.js` | its styles and its JavaScript |
| `tests/test_login.py` | your tests |

## Your URLs

`/`, `/index.html`, `/api/login`, `/api/logout`, `/api/register`,
`/api/session`, `/api/password-reset/request`, `/api/password-reset/confirm`

The page loads its own assets from `/static/login/...`. Bootstrap and the
brand images are shared and come from `/vendor/...` and `/images/...`.

## What the other parts use from you

```python
from login.auth import api_role, api_login_required, page_role
```

- `api_role("System_Admin", message="Administrator access required.")` answers
  403 to anybody whose role does not match.
- `api_login_required` answers 401 to somebody who is not signed in.
- `page_role(...)` redirects a wrong role back to `/`.

Also available: `hash_password`, `verify_password`, `is_valid_phone`,
`session_user`.

**Changing `auth.py` changes the other four parts.** Add a guard if you need
one; do not change what the existing ones return without telling the team.

## You may import

`config` for settings, and `data.db.get_db` / `data.db._insert_id` for the
database. Do not import from `admin`, `hospital` or `donation_center`.

## Run your tests

```bash
python -m unittest login.tests.test_login -v
```

The password reset tests patch `login.mail.is_configured` and
`login.mail.send_reset_code`, so keep calling them through the module
(`mail.send_reset_code(...)`) if you edit `routes.py`.
