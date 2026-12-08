import csv
import io


def test_dashboard_page_is_served(client):
    status, headers, body = client.request("GET", "/")
    assert status == 200
    assert "text/html" in headers["content-type"]
    assert b"Internship Tracker" in body
    for asset in ("/app.js", "/styles.css"):
        assert client.request("GET", asset)[0] == 200


def test_full_crud_flow(client):
    status, created = client.json("POST", "/api/applications",
                                  {"company": "Northwind", "role": "Data Intern", "status": "applied"})
    assert status == 201
    app_id = created["id"]
    assert created["applied_on"] is not None

    status, one = client.json("GET", f"/api/applications/{app_id}")
    assert status == 200 and one["company"] == "Northwind"

    status, updated = client.json("PATCH", f"/api/applications/{app_id}", {"status": "interview", "notes": "Round 1 Friday"})
    assert status == 200
    assert updated["status"] == "interview"
    assert [h["status"] for h in updated["history"]] == ["applied", "interview"]

    status, listing = client.json("GET", "/api/applications?status=interview")
    assert status == 200 and [a["id"] for a in listing] == [app_id]

    assert client.request("DELETE", f"/api/applications/{app_id}")[0] == 204
    assert client.json("GET", f"/api/applications/{app_id}")[0] == 404


def test_validation_errors_are_explained(client):
    status, body = client.json("POST", "/api/applications", {"company": "", "role": "Intern", "status": "hired"})
    assert status == 422
    fields = {e["field"] for e in body["errors"]}
    assert {"company", "status"} <= fields


def test_bad_requests(client):
    assert client.request("POST", "/api/applications", raw=b"not json")[0] == 400
    assert client.request("POST", "/api/applications", raw=b"[1, 2]")[0] == 400
    assert client.json("GET", "/api/applications?status=nope")[0] == 400
    assert client.json("GET", "/api/applications?sort=nope")[0] == 400
    assert client.json("PATCH", "/api/applications/123", {"notes": "x"})[0] == 404
    assert client.json("DELETE", "/api/applications/123")[0] == 404
    assert client.json("PATCH", "/api/applications/abc", {"notes": "x"})[0] in (404, 405)


def test_stats_endpoint(client):
    client.json("POST", "/api/applications", {"company": "A", "role": "R", "status": "applied"})
    client.json("POST", "/api/applications", {"company": "B", "role": "R"})
    status, stats = client.json("GET", "/api/stats")
    assert status == 200
    assert stats["total"] == 2 and stats["submitted"] == 1
    assert stats["by_status"]["wishlist"] == 1
    assert stats["applied_this_week"] == 1


def test_csv_export(client):
    client.json("POST", "/api/applications", {"company": "Comma, Inc.", "role": "Intern \"Dev\"", "status": "applied"})
    status, headers, body = client.request("GET", "/api/export.csv")
    assert status == 200
    assert "text/csv" in headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(body.decode())))
    assert rows[0]["company"] == "Comma, Inc." and rows[0]["role"] == 'Intern "Dev"'
