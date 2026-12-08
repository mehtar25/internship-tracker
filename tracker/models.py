"""Data shapes for applications, validated with Pydantic."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator, model_validator


class Status(str, Enum):
    WISHLIST = "wishlist"
    APPLIED = "applied"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


# The order an application moves through. Rejected and withdrawn can happen at any point.
PIPELINE = [Status.WISHLIST, Status.APPLIED, Status.ASSESSMENT, Status.INTERVIEW, Status.OFFER]
CLOSED = {Status.OFFER, Status.REJECTED, Status.WITHDRAWN}


class Source(str, Enum):
    LINKEDIN = "LinkedIn"
    COMPANY_SITE = "Company site"
    REFERRAL = "Referral"
    CAREER_FAIR = "Career fair"
    SCHOOL_BOARD = "School job board"
    OTHER = "Other"


def _strip(v):
    return v.strip() if isinstance(v, str) else v


class ApplicationBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    company: str = Field(min_length=1, max_length=120)
    role: str = Field(min_length=1, max_length=160)
    location: Optional[str] = Field(default=None, max_length=120)
    url: Optional[HttpUrl] = None
    source: Source = Source.LINKEDIN
    status: Status = Status.WISHLIST
    applied_on: Optional[date] = None
    deadline: Optional[date] = None
    contact: Optional[str] = Field(default=None, max_length=160)
    notes: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("location", "contact", "notes", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        v = _strip(v)
        return v or None

    @field_validator("url", "applied_on", "deadline", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        return None if v == "" else v


class ApplicationCreate(ApplicationBase):
    @model_validator(mode="after")
    def applied_date_makes_sense(self):
        if self.applied_on and self.applied_on > date.today():
            raise ValueError("applied_on cannot be in the future")
        if self.status != Status.WISHLIST and self.applied_on is None:
            self.applied_on = date.today()
        return self


class ApplicationUpdate(BaseModel):
    """Every field optional: send only what changed."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    company: Optional[str] = Field(default=None, min_length=1, max_length=120)
    role: Optional[str] = Field(default=None, min_length=1, max_length=160)
    location: Optional[str] = Field(default=None, max_length=120)
    url: Optional[HttpUrl] = None
    source: Optional[Source] = None
    status: Optional[Status] = None
    applied_on: Optional[date] = None
    deadline: Optional[date] = None
    contact: Optional[str] = Field(default=None, max_length=160)
    notes: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("url", "applied_on", "deadline", mode="before")
    @classmethod
    def empty_to_none(cls, v):
        return None if v == "" else v

    @field_validator("location", "contact", "notes", mode="before")
    @classmethod
    def blank_to_none(cls, v):
        v = _strip(v)
        return v or None

    @model_validator(mode="after")
    def not_empty(self):
        if not self.model_fields_set:
            raise ValueError("send at least one field to update")
        for required in ("company", "role", "source", "status"):
            if required in self.model_fields_set and getattr(self, required) is None:
                raise ValueError(f"{required} cannot be empty")
        if self.applied_on and self.applied_on > date.today():
            raise ValueError("applied_on cannot be in the future")
        return self


class StatusChange(BaseModel):
    status: Status
    changed_at: datetime


class Application(ApplicationBase):
    model_config = ConfigDict(extra="ignore")

    id: int
    created_at: datetime
    updated_at: datetime
    history: list[StatusChange] = []
