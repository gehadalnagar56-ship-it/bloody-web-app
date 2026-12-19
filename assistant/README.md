# assistant/

**You own:** the Arabic helper panel that sits on the desks.

## Your files

| File | What it is |
| --- | --- |
| `routes.py` | `POST /api/assistant/ask` |
| `brain.py` | `build_context()` gathers what the person may see, `answer()` turns a question into a reply |
| `static/js/assistant.js` | the floating panel; it builds its own DOM, so a page only adds one script tag |
| `tests/test_assistant.py` | your tests |

## How it answers

There is no API key and no network call. `answer()` is a small rule matcher over
Arabic and English keywords, and every fact in the reply comes from
`build_context()`, which reads the database through the same `data` helpers the
pages use.

`build_context()` only reads the caller's own rows: their stock, their pending
requests, their donors. The one thing it reads across organizations is the
directory of which centre holds which blood type, which is the same thing the
map already shows.

## Swapping in a language model later

`brain.answer(question, context)` is the seam. Keep `build_context()` as it is,
replace the body of `answer()` with a call to a model, and hand the model the
same `context` dictionary as its only data. No other file changes.

## What you may import

```python
from data.db import get_db
from data.queries import banks_that_can_serve
from data.compatibility import donor_types_for
from data.donors import eligibility
from login.auth import api_login_required
```

## Run your tests

```bash
python -m pytest assistant/tests -v
```
