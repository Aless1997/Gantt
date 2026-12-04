from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Applicazione con database SQLite temporaneo su file (migrazioni reali)."""
    monkeypatch.setenv("PLANNER_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    app = create_app(serve_frontend=False, configure_logging=False)
    with TestClient(app) as c:
        yield c
    get_settings.cache_clear()


@pytest.fixture
def project(client):
    # Test indipendenti dall'anno corrente: festività 2026 (8/12 Immacolata) sempre presenti
    cal_id = client.get("/api/calendars").json()[0]["id"]
    assert client.post(f"/api/calendars/{cal_id}/italian-holidays?year=2026").status_code == 200
    r = client.post("/api/projects", json={"code": "C-001", "name": "Commessa Alfa", "planned_start": "2026-12-07"})
    assert r.status_code == 201, r.text
    return r.json()


def add_task(client, pid, name, **kw):
    r = client.post(f"/api/projects/{pid}/tasks", json={"name": name, **kw})
    assert r.status_code == 201, r.text
    data = r.json()
    tid = data["created_ids"][0]
    return tid, data


def task_by_id(schedule, tid):
    return next(t for t in schedule["tasks"] if t["id"] == tid)
