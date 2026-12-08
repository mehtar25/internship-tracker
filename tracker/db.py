"""SQLite storage: applications plus a history of every status change.

All queries are parameterised (``?`` placeholders), so user input is never
pasted into SQL. Keeping status history in its own table lets the stats
answer questions like "how many applications ever reached an interview",
not just "how many are at the interview stage right now".
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator

from .models import CLOSED, Application, ApplicationCreate, ApplicationUpdate, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    company     TEXT NOT NULL,
    role        TEXT NOT NULL,
    location    TEXT,
    url         TEXT,
    source      TEXT NOT NULL,
    status      TEXT NOT NULL,
    applied_on  TEXT,
    deadline    TEXT,
    contact     TEXT,
    notes       TEXT,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS status_history (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id  INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    status          TEXT NOT NULL,
    changed_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_history_app ON status_history(application_id);
CREATE INDEX IF NOT EXISTS idx_app_status ON applications(status);
"""

SORTS = {
    "updated": "updated_at DESC",
    "deadline": "deadline IS NULL, deadline ASC",
    "applied": "applied_on IS NULL, applied_on DESC",
    "company": "company COLLATE NOCASE ASC",
}

FIELDS = ["company", "role", "location", "url", "source", "status", "applied_on", "deadline", "contact", "notes"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _to_db(value):
    if value is None:
        return None
    if hasattr(value, "value"):  # Enum
        return value.value
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


class NotFound(LookupError):
    pass


class Database:
    def __init__(self, path: str | Path = "tracker.db"):
        self.path = str(path)
        with self.connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    # ---- create / read / update / delete -------------------------------------------

    def create(self, data: ApplicationCreate) -> Application:
        now = _now()
        values = [_to_db(getattr(data, f)) for f in FIELDS]
        with self.connect() as con:
            cur = con.execute(
                f"INSERT INTO applications ({', '.join(FIELDS)}, created_at, updated_at) "
                f"VALUES ({', '.join('?' * len(FIELDS))}, ?, ?)",
                [*values, now, now],
            )
            app_id = cur.lastrowid
            con.execute("INSERT INTO status_history (application_id, status, changed_at) VALUES (?, ?, ?)",
                        (app_id, data.status.value, now))
        return self.get(app_id)

    def get(self, app_id: int) -> Application:
        with self.connect() as con:
            row = con.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
            if row is None:
                raise NotFound(app_id)
            history = con.execute(
                "SELECT status, changed_at FROM status_history WHERE application_id = ? ORDER BY id",
                (app_id,),
            ).fetchall()
        return Application(**dict(row), history=[dict(h) for h in history])

    def list(self, status: str | None = None, q: str | None = None, sort: str = "updated",
             include_closed: bool = True) -> list[Application]:
        sql = "SELECT id FROM applications WHERE 1=1"
        args: list = []
        if status:
            sql += " AND status = ?"
            args.append(status)
        if not include_closed:
            sql += f" AND status NOT IN ({', '.join('?' * len(CLOSED))})"
            args.extend(s.value for s in CLOSED)
        if q:
            sql += " AND (company LIKE ? OR role LIKE ? OR location LIKE ? OR notes LIKE ?)"
            like = f"%{q}%"
            args.extend([like] * 4)
        sql += f" ORDER BY {SORTS.get(sort, SORTS['updated'])}, id DESC"
        with self.connect() as con:
            ids = [r["id"] for r in con.execute(sql, args).fetchall()]
        return [self.get(i) for i in ids]

    def update(self, app_id: int, changes: ApplicationUpdate) -> Application:
        current = self.get(app_id)
        fields = {k: getattr(changes, k) for k in changes.model_fields_set}
        new_status = fields.get("status")
        if new_status and new_status != Status.WISHLIST and current.applied_on is None and "applied_on" not in fields:
            fields["applied_on"] = date.today()
        now = _now()
        sets = ", ".join(f"{k} = ?" for k in fields)
        with self.connect() as con:
            con.execute(f"UPDATE applications SET {sets}, updated_at = ? WHERE id = ?",
                        [*(_to_db(v) for v in fields.values()), now, app_id])
            if new_status and new_status != current.status:
                con.execute("INSERT INTO status_history (application_id, status, changed_at) VALUES (?, ?, ?)",
                            (app_id, new_status.value, now))
        return self.get(app_id)

    def delete(self, app_id: int) -> None:
        with self.connect() as con:
            cur = con.execute("DELETE FROM applications WHERE id = ?", (app_id,))
            if cur.rowcount == 0:
                raise NotFound(app_id)

    # ---- dashboard numbers ---------------------------------------------------------

    def stats(self, today: date | None = None) -> dict:
        today = today or date.today()
        with self.connect() as con:
            by_status = {s.value: 0 for s in Status}
            for r in con.execute("SELECT status, COUNT(*) AS n FROM applications GROUP BY status"):
                by_status[r["status"]] = r["n"]

            # "ever reached" uses the history table, so a rejection after an
            # interview still counts as an interview for the funnel
            def reached(*statuses: Status) -> int:
                marks = ", ".join("?" * len(statuses))
                return con.execute(
                    f"SELECT COUNT(DISTINCT application_id) FROM status_history WHERE status IN ({marks})",
                    [s.value for s in statuses],
                ).fetchone()[0]

            submitted = reached(Status.APPLIED, Status.ASSESSMENT, Status.INTERVIEW, Status.OFFER, Status.REJECTED)
            heard_back = reached(Status.ASSESSMENT, Status.INTERVIEW, Status.OFFER, Status.REJECTED)
            interviews = reached(Status.INTERVIEW, Status.OFFER)
            offers = reached(Status.OFFER)

            week_ago = (today - timedelta(days=6)).isoformat()
            this_week = con.execute(
                "SELECT COUNT(*) FROM applications WHERE applied_on >= ? AND applied_on <= ?",
                (week_ago, today.isoformat()),
            ).fetchone()[0]

            weekly = [dict(r) for r in con.execute(
                "SELECT strftime('%Y-W%W', applied_on) AS week, COUNT(*) AS n FROM applications "
                "WHERE applied_on IS NOT NULL GROUP BY week ORDER BY week DESC LIMIT 8"
            )][::-1]

            by_source = {r["source"]: r["n"] for r in con.execute(
                "SELECT source, COUNT(*) AS n FROM applications WHERE status != 'wishlist' GROUP BY source ORDER BY n DESC"
            )}

            soon = (today + timedelta(days=14)).isoformat()
            closed = [s.value for s in CLOSED] + [Status.APPLIED.value]
            deadlines = [dict(r) for r in con.execute(
                f"SELECT id, company, role, deadline, status FROM applications "
                f"WHERE deadline >= ? AND deadline <= ? AND status NOT IN ({', '.join('?' * len(closed))}) "
                f"ORDER BY deadline",
                [today.isoformat(), soon, *closed],
            )]

        def rate(a: int, b: int) -> float:
            return round(a / b, 3) if b else 0.0

        return {
            "total": sum(by_status.values()),
            "by_status": by_status,
            "submitted": submitted,
            "response_rate": rate(heard_back, submitted),
            "interview_rate": rate(interviews, submitted),
            "offers": offers,
            "applied_this_week": this_week,
            "weekly": weekly,
            "by_source": by_source,
            "upcoming_deadlines": deadlines,
        }
