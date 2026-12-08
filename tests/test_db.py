from datetime import date, timedelta

import pytest

from tracker.db import NotFound
from tracker.models import ApplicationCreate, ApplicationUpdate, Status
from tracker.seed import SAMPLES, seed


def make(db, **kw):
    data = {"company": "Acme", "role": "Software Intern", **kw}
    return db.create(ApplicationCreate(**data))


def test_create_and_get_round_trip(db):
    a = make(db, location="Edmonton, AB", url="https://example.com/job", notes="Great team")
    b = db.get(a.id)
    assert b.company == "Acme" and b.location == "Edmonton, AB" and str(b.url) == "https://example.com/job"
    assert [h.status for h in b.history] == [Status.WISHLIST]


def test_missing_application_raises(db):
    with pytest.raises(NotFound):
        db.get(999)
    with pytest.raises(NotFound):
        db.delete(999)


def test_status_changes_are_recorded_once(db):
    a = make(db)
    db.update(a.id, ApplicationUpdate(status="applied"))
    db.update(a.id, ApplicationUpdate(notes="followed up"))  # no status change
    db.update(a.id, ApplicationUpdate(status="interview"))
    b = db.get(a.id)
    assert [h.status.value for h in b.history] == ["wishlist", "applied", "interview"]
    assert b.applied_on == date.today()  # filled in when it left the wishlist
    assert b.notes == "followed up"


def test_update_can_clear_optional_field(db):
    a = make(db, location="Calgary, AB", contact="Sam")
    assert db.update(a.id, ApplicationUpdate(location=None)).location is None
    assert db.update(a.id, ApplicationUpdate(contact="   ")).contact is None  # blank form field


def test_delete_removes_history_too(db):
    a = make(db, status="applied")
    db.delete(a.id)
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM status_history").fetchone()[0] == 0


def test_search_filter_and_sort(db):
    make(db, company="Zeta", role="Data Intern", status="applied", applied_on=date.today() - timedelta(days=5))
    make(db, company="alpha", role="Android Intern", status="interview", applied_on=date.today() - timedelta(days=1))
    make(db, company="Mid", role="Backend Intern", status="rejected", applied_on=date.today() - timedelta(days=3))
    assert [a.company for a in db.list(sort="company")] == ["alpha", "Mid", "Zeta"]
    assert [a.company for a in db.list(sort="applied")] == ["alpha", "Mid", "Zeta"]
    assert [a.company for a in db.list(q="android")] == ["alpha"]
    assert [a.company for a in db.list(status="applied")] == ["Zeta"]
    assert {a.company for a in db.list(include_closed=False)} == {"Zeta", "alpha"}


def test_search_input_is_not_sql(db):
    make(db, company="Acme")
    assert db.list(q="'; DROP TABLE applications; --") == []
    assert len(db.list()) == 1


def test_stats_funnel_uses_history(db):
    today = date(2026, 12, 8)
    a = make(db, status="applied", applied_on=today - timedelta(days=2))
    db.update(a.id, ApplicationUpdate(status="interview"))
    db.update(a.id, ApplicationUpdate(status="rejected"))  # interviewed, then rejected
    make(db, status="applied", applied_on=today - timedelta(days=20))
    make(db, company="Later", deadline=today + timedelta(days=5))  # wishlist with a deadline

    s = db.stats(today=today)
    assert s["total"] == 3
    assert s["submitted"] == 2
    assert s["response_rate"] == 0.5
    assert s["interview_rate"] == 0.5  # the rejection still counts as an interview reached
    assert s["by_status"]["rejected"] == 1 and s["by_status"]["interview"] == 0
    assert s["applied_this_week"] == 1
    assert [d["company"] for d in s["upcoming_deadlines"]] == ["Later"]


def test_seed_creates_sample_pipeline(db):
    assert seed(db) == len(SAMPLES)
    s = db.stats()
    assert s["total"] == len(SAMPLES)
    assert s["offers"] == 1
    assert s["by_status"]["wishlist"] == 2
