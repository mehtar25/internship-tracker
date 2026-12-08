# Internship Application Tracker

![tests](https://github.com/mehtar25/internship-tracker/actions/workflows/tests.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![stack](https://img.shields.io/badge/stack-Starlette%20%C2%B7%20Pydantic%20%C2%B7%20SQLite%20%C2%B7%20JavaScript-1f3a66)

A small full-stack web app I built to run my own Summer 2027 internship search. It tracks every application from wishlist to offer, keeps a history of each status change, and turns that history into the numbers that matter: how many I've sent, how often companies respond, how often that leads to an interview, and what's due soon.

![Dashboard](docs/dashboard.png)

## Features

* **Pipeline view**: wishlist → applied → assessment → interview → offer, plus rejected and withdrawn. Click a stage to filter the table.
* **Funnel stats that tell the truth**: response and interview rates are computed from the *status history*, so an application that reached an interview and was later rejected still counts as an interview.
* **Deadlines**: anything still on the wishlist with a deadline in the next 14 days, with items due within 3 days highlighted.
* **Weekly pace**: applications sent per week, for the last 8 weeks.
* **Search, filter and sort**: across company, role, location and notes, by status, or active applications only.
* **Quick status changes** right in the table, and a full edit dialog with the application's timeline.
* **CSV export** for spreadsheets or backups.
* **Validation everywhere**: required fields, real URLs only, no future "applied" dates, friendly error messages in the form.

![Edit dialog with status history](docs/edit-dialog.png)

## Quick start

```bash
git clone https://github.com/mehtar25/internship-tracker.git
cd internship-tracker
pip install -r requirements.txt

python -m tracker --seed     # first run: adds 10 fictional sample applications
python -m tracker            # later runs
```

The dashboard opens at http://127.0.0.1:8000. Data lives in `tracker.db` (SQLite) in the folder you run it from. Use `--db path/to/file.db` to keep it elsewhere and `--port` to change the port. The sample companies are made up; delete them once you've added your own.

## Architecture

```
Browser (HTML + CSS + vanilla JS)
        │  fetch() JSON
        ▼
Starlette REST API  ── Pydantic models validate every request
        │
        ▼
Repository layer (tracker/db.py)  ── parameterised SQL only
        │
        ▼
SQLite: applications  +  status_history (1-to-many, ON DELETE CASCADE)
```

| Layer | File | Notes |
|---|---|---|
| Models | `tracker/models.py` | Pydantic v2: enums for status and source, URL and date validation, partial updates |
| Data | `tracker/db.py` | Schema, CRUD, search, sorting, and stats queries with `GROUP BY` and `COUNT(DISTINCT …)` |
| API | `tracker/app.py` | Starlette (the ASGI framework FastAPI is built on), JSON errors with field-level messages |
| UI | `tracker/static/` | No framework or build step. All user text is escaped before rendering |
| Server | `tracker/__main__.py` | Runs on Uvicorn, with optional sample data |

### REST API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/applications?status=&q=&sort=&active=true` | List, search, filter and sort |
| `POST` | `/api/applications` | Create (201, or 422 with field errors) |
| `GET` | `/api/applications/{id}` | One application with its status history |
| `PATCH` | `/api/applications/{id}` | Update only the fields sent. Status changes are logged |
| `DELETE` | `/api/applications/{id}` | Delete (204), history included |
| `GET` | `/api/stats` | Funnel, rates, weekly pace, sources, upcoming deadlines |
| `GET` | `/api/export.csv` | Everything as CSV |

```bash
curl -X POST http://127.0.0.1:8000/api/applications \
     -H "Content-Type: application/json" \
     -d '{"company": "Northwind", "role": "Data Analyst Intern", "status": "applied"}'
```

### Design decisions

* **Status history table instead of one status column.** It costs one extra insert per change. In return, the funnel stays accurate and every application has a timeline.
* **Parameterised SQL only.** Search text goes in as a `?` parameter, never pasted into SQL. A test searches for `'; DROP TABLE applications; --` and checks that nothing breaks.
* **Escaping in the UI.** Company names are rendered as text. A test saves `<img src=x onerror=alert(1)>` as a company and confirms that no image element appears.
* **No frontend framework.** About 220 lines of plain JavaScript keep it fast and easy to read, with nothing to build.

## Tests

```bash
pytest
```

27 tests in three layers:

* **Models**: defaults, cleaning blank input, and rejecting bad status, URL, future date, unknown fields and too-long text
* **Database**: create/read/update/delete, history logging, clearing optional fields, cascade delete, search/filter/sort, SQL-injection input, and funnel maths
* **API over real HTTP**: each test starts the app on Uvicorn on a free port and sends real requests. They cover the full CRUD flow, 400/404/422 responses, stats and CSV quoting

GitHub Actions runs them on Python 3.10 to 3.13 for every push.

## Ideas for next steps

* Email or calendar reminders for deadlines
* Import from a LinkedIn "Saved jobs" export
* User accounts and a hosted version (PostgreSQL)
* Charts of time-to-response by source

## License

MIT
