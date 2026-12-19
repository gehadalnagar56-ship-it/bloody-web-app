# static/

Shared brand assets. Nobody owns this folder; it is here because more than one
page uses these files.

| Path | Used by |
| --- | --- |
| `vendor/bootstrap.min.css`, `vendor/bootstrap.bundle.min.js` | the admin, hospital and donation centre pages |
| `vendor/fontawesome/` | every page (icons) |
| `images/WhatsApp Image 2026-11-23 ... .jpeg` | the landing page background (`login/static/css/style.css`) |
| `images/WhatsApp Image 2026-12-02 ... (2).jpeg` | the hospital and donation centre hero images |

They are served at `/vendor/...` and `/images/...` by `app.py`, which keeps the
URLs the pages already use.

A page's own CSS and JavaScript do not belong here. They live in that page's
folder under `static/css/` and `static/js/`.
