from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from tracker.models import ApplicationCreate, ApplicationUpdate, Status


def test_minimal_application_defaults():
    a = ApplicationCreate(company="Acme", role="Intern")
    assert a.status == Status.WISHLIST
    assert a.source.value == "LinkedIn"
    assert a.applied_on is None


def test_applied_status_fills_in_todays_date():
    a = ApplicationCreate(company="Acme", role="Intern", status="applied")
    assert a.applied_on == date.today()


def test_whitespace_and_blank_fields_are_cleaned():
    a = ApplicationCreate(company="  Acme  ", role="Intern", location="   ", url="", deadline="")
    assert a.company == "Acme"
    assert a.location is None and a.url is None and a.deadline is None


@pytest.mark.parametrize("bad", [
    {"company": "", "role": "Intern"},
    {"company": "Acme"},
    {"company": "Acme", "role": "Intern", "status": "hired"},
    {"company": "Acme", "role": "Intern", "url": "javascript:alert(1)"},
    {"company": "Acme", "role": "Intern", "applied_on": (date.today() + timedelta(days=3)).isoformat()},
    {"company": "Acme", "role": "Intern", "surprise": "field"},
    {"company": "A" * 121, "role": "Intern"},
])
def test_invalid_applications_are_rejected(bad):
    with pytest.raises(ValidationError):
        ApplicationCreate.model_validate(bad)


def test_update_needs_at_least_one_field():
    with pytest.raises(ValidationError, match="at least one field"):
        ApplicationUpdate.model_validate({})


def test_update_cannot_clear_required_field():
    with pytest.raises(ValidationError, match="company cannot be empty"):
        ApplicationUpdate.model_validate({"company": None})
