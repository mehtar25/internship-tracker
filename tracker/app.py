"""REST API and dashboard, built on Starlette (the ASGI framework FastAPI is built on).

    GET    /api/applications            list, with ?status= &q= &sort= &active=true
    POST   /api/applications            create
    GET    /api/applications/{id}       one application, with status history
    PATCH  /api/applications/{id}       update some fields
    DELETE /api/applications/{id}       delete
    GET    /api/stats                   funnel, response rate, weekly pace, deadlines
    GET    /api/export.csv              everything as CSV
    GET    /                            the dashboard
"""

from __future__ import annotations

import csv
import io
import json
import os
from pathlib import Path

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .db import FIELDS, SORTS, Database, NotFound
from .models import ApplicationCreate, ApplicationUpdate, Status

STATIC = Path(__file__).resolve().parent / "static"


def _json(data, status_code: int = 200) -> JSONResponse:
    return JSONResponse(json.loads(json.dumps(data, default=str)), status_code=status_code)


def _validation_error(exc: ValidationError) -> JSONResponse:
    friendly = {
        "url_parsing": "must be a full link starting with https://",
        "url_scheme": "must be a full link starting with https://",
        "date_from_datetime_parsing": "must be a date like 2027-01-15",
        "date_parsing": "must be a date like 2027-01-15",
        "enum": "is not one of the allowed options",
        "extra_forbidden": "is not a field this API accepts",
        "missing": "is required",
    }
    errors = [{"field": ".".join(str(p) for p in e["loc"]) or "body",
               "message": friendly.get(e["type"], e["msg"].removeprefix("Value error, "))} for e in exc.errors()]
    return JSONResponse({"detail": "Invalid input", "errors": errors}, status_code=422)


async def _body(request: Request) -> dict:
    try:
        data = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(400, "Body must be valid JSON")
    if not isinstance(data, dict):
        raise HTTPException(400, "Body must be a JSON object")
    return data


def _app_id(request: Request) -> int:
    return request.path_params["app_id"]


def create_app(db_path: str | Path | None = None) -> Starlette:
    db = Database(db_path or os.environ.get("TRACKER_DB", "tracker.db"))

    async def list_apps(request: Request):
        p = request.query_params
        status = p.get("status") or None
        if status and status not in {s.value for s in Status}:
            raise HTTPException(400, f"Unknown status '{status}'")
        sort = p.get("sort", "updated")
        if sort not in SORTS:
            raise HTTPException(400, f"sort must be one of: {', '.join(SORTS)}")
        apps = db.list(status=status, q=p.get("q") or None, sort=sort,
                       include_closed=p.get("active") != "true")
        return _json([a.model_dump(mode="json") for a in apps])

    async def create(request: Request):
        try:
            data = ApplicationCreate.model_validate(await _body(request))
        except ValidationError as exc:
            return _validation_error(exc)
        return _json(db.create(data).model_dump(mode="json"), 201)

    async def get_one(request: Request):
        try:
            return _json(db.get(_app_id(request)).model_dump(mode="json"))
        except NotFound:
            raise HTTPException(404, "Application not found")

    async def update(request: Request):
        try:
            changes = ApplicationUpdate.model_validate(await _body(request))
            return _json(db.update(_app_id(request), changes).model_dump(mode="json"))
        except ValidationError as exc:
            return _validation_error(exc)
        except NotFound:
            raise HTTPException(404, "Application not found")

    async def delete(request: Request):
        try:
            db.delete(_app_id(request))
        except NotFound:
            raise HTTPException(404, "Application not found")
        return Response(status_code=204)

    async def stats(request: Request):
        return _json(db.stats())

    async def export_csv(request: Request):
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["id", *FIELDS, "created_at", "updated_at"])
        for a in db.list(sort="applied"):
            d = a.model_dump(mode="json")
            w.writerow([d["id"], *(d[f] if d[f] is not None else "" for f in FIELDS), d["created_at"], d["updated_at"]])
        return Response(buf.getvalue(), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="applications.csv"'})

    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    routes = [
        Route("/api/applications", list_apps, methods=["GET"]),
        Route("/api/applications", create, methods=["POST"]),
        Route("/api/applications/{app_id:int}", get_one, methods=["GET"]),
        Route("/api/applications/{app_id:int}", update, methods=["PATCH"]),
        Route("/api/applications/{app_id:int}", delete, methods=["DELETE"]),
        Route("/api/stats", stats, methods=["GET"]),
        Route("/api/export.csv", export_csv, methods=["GET"]),
        Mount("/", StaticFiles(directory=STATIC, html=True), name="static"),
    ]
    app = Starlette(routes=routes, exception_handlers={HTTPException: http_error})
    app.state.db = db
    return app
