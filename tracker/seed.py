"""Sample data so the dashboard has something to show on first run.

The companies are fictional, so the demo never looks like a real record.
"""

from __future__ import annotations

from datetime import date, timedelta

from .db import Database
from .models import ApplicationCreate, ApplicationUpdate, Status

SAMPLES = [
    # company, role, location, source, status path, days ago applied, deadline in days
    ("Northwind Analytics", "Data Analyst Intern", "Edmonton, AB", "LinkedIn", ["applied", "assessment", "interview"], 20, None),
    ("Prairie Cloud Systems", "Software Developer Intern", "Calgary, AB", "Company site", ["applied", "interview", "offer"], 35, None),
    ("Aurora Health Tech", "Backend Developer Co-op", "Remote (Canada)", "Referral", ["applied", "rejected"], 28, None),
    ("River Valley Robotics", "ML Engineering Intern", "Edmonton, AB", "Career fair", ["applied", "assessment"], 9, None),
    ("Chinook Fintech", "Android Developer Intern", "Calgary, AB", "LinkedIn", ["applied"], 4, None),
    ("Boreal Data Co.", "Data Science Intern", "Remote (Canada)", "LinkedIn", ["applied", "rejected"], 15, None),
    ("Maple Logistics", "Software Engineering Intern", "Vancouver, BC", "School job board", ["applied"], 2, None),
    ("Polar Labs", "Python Developer Intern", "Edmonton, AB", "Company site", ["wishlist"], None, 6),
    ("Summit Games Studio", "Tools Programmer Intern", "Montreal, QC", "LinkedIn", ["wishlist"], None, 12),
    ("Glacier Security", "Security Analyst Intern", "Ottawa, ON", "LinkedIn", ["applied", "withdrawn"], 22, None),
]


def seed(db: Database, today: date | None = None) -> int:
    today = today or date.today()
    for company, role, location, source, path, ago, due in SAMPLES:
        first = Status(path[0])
        app = db.create(ApplicationCreate(
            company=company, role=role, location=location, source=source, status=first,
            applied_on=None if ago is None else today - timedelta(days=ago),
            deadline=None if due is None else today + timedelta(days=due),
            notes="Sample entry: edit or delete me.",
        ))
        for step in path[1:]:
            db.update(app.id, ApplicationUpdate(status=Status(step)))
        _backdate_history(db, app.id, today, ago)
    return len(SAMPLES)


def _backdate_history(db: Database, app_id: int, today: date, ago: int | None) -> None:
    """Spread the sample status changes between the application date and today."""
    start = today - timedelta(days=ago if ago is not None else 3)
    with db.connect() as con:
        rows = con.execute("SELECT id FROM status_history WHERE application_id = ? ORDER BY id", (app_id,)).fetchall()
        span = (today - start).days
        for i, row in enumerate(rows):
            day = start + timedelta(days=round(span * i / max(len(rows), 2)))
            con.execute("UPDATE status_history SET changed_at = ? WHERE id = ?", (f"{day.isoformat()}T15:00:00+00:00", row["id"]))
