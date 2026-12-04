"""Fase 3: risorse, assegnazioni, carico, sovraccarichi, livellamento assistito.

Calendario standard 8 h/g, 8/12/2026 festivo. Progetto dal lunedì 7/12/2026.
Scenario base: A (3 g) e B (2 g) senza collegamenti, entrambe su R1 al 100%:
  7/12 -> 16 h su 8 disponibili; 9/12 -> 16 h su 8; 10/12 -> 8 h su 8.
"""
from tests.conftest import add_task, task_by_id

D = 480


def res(client, code, **kw):
    r = client.post("/api/resources", json={"code": code, "name": kw.pop("name", code), **kw})
    assert r.status_code == 201, r.text
    return r.json()


def assign(client, tid, items):
    r = client.put(f"/api/tasks/{tid}/assignments", json={"items": items})
    assert r.status_code == 200, r.text
    return r.json()


def scenario(client, project):
    pid = project["id"]
    r1 = res(client, "R1", name="Mario Rossi")
    a, _ = add_task(client, pid, "A", duration_minutes=3 * D)
    b, _ = add_task(client, pid, "B", duration_minutes=2 * D)
    assign(client, a, [{"resource_id": r1["id"]}])
    s = assign(client, b, [{"resource_id": r1["id"]}])
    return pid, r1, a, b, s


def test_resource_crud_and_availability(client):
    r = res(client, "REP-SALD", name="Reparto saldatura", resource_type="department", max_units=2, efficiency=0.9,
            hourly_cost=45.5)
    assert r["hours_per_day"] == 14.4
    assert client.post("/api/resources", json={"code": "rep-sald", "name": "X"}).status_code == 409
    assert client.post("/api/resources", json={"code": "Z", "name": "Z", "max_units": 0}).status_code == 422
    assert client.post("/api/resources", json={"code": "Z", "name": "Z", "resource_type": "robot"}).status_code == 422
    u = client.patch(f"/api/resources/{r['id']}", json={"active": False}).json()
    assert u["active"] is False
    assert len(client.get("/api/resources?include_inactive=false").json()) == 0
    assert len(client.get("/api/resources?q=sald").json()) == 1
    assert client.delete(f"/api/resources/{r['id']}").status_code == 204


def test_assignment_units_and_work(client, project):
    pid, r1, a, b, s = scenario(client, project)
    asg = {x["task_id"]: x for x in s["assignments"]}
    assert asg[a]["work_hours"] == 24 and asg[a]["units"] == 1
    # 50% -> 12 h
    s = assign(client, a, [{"resource_id": r1["id"], "units": 0.5, "role": "Saldatore"}])
    x = next(x for x in s["assignments"] if x["task_id"] == a)
    assert x["work_hours"] == 12 and x["role"] == "Saldatore"
    # ore indicate -> unità ricavate
    s = assign(client, a, [{"resource_id": r1["id"], "work_hours": 36}])
    x = next(x for x in s["assignments"] if x["task_id"] == a)
    assert x["units"] == 1.5 and x["work_hours"] == 36
    # unità fisse: allungando l'attività le ore crescono
    s = client.patch(f"/api/tasks/{a}", json={"duration_minutes": 4 * D}).json()
    assert next(x for x in s["assignments"] if x["task_id"] == a)["work_hours"] == 48


def test_assignment_rules(client, project):
    pid, r1, a, b, _ = scenario(client, project)
    summ, _ = add_task(client, pid, "Fase")
    add_task(client, pid, "Figlia", parent_id=summ)
    assert client.put(f"/api/tasks/{summ}/assignments", json={"items": [{"resource_id": r1["id"]}]}).status_code == 400
    r = client.put(f"/api/tasks/{a}/assignments", json={"items": [{"resource_id": r1["id"]}, {"resource_id": r1["id"]}]})
    assert r.status_code == 400
    assert client.delete(f"/api/resources/{r1['id']}").status_code == 409  # assegnata: si disattiva
    r2 = res(client, "R2")
    client.patch(f"/api/resources/{r2['id']}", json={"active": False})
    assert client.put(f"/api/tasks/{b}/assignments", json={"items": [{"resource_id": r2["id"]}]}).status_code == 400
    # rimozione
    s = assign(client, b, [])
    assert all(x["task_id"] != b for x in s["assignments"])


def test_weekly_load_and_overload(client, project):
    _, r1, a, b, _ = scenario(client, project)
    load = client.get("/api/resources-load?start=2026-12-07&end=2026-12-13&granularity=week").json()
    row = next(r for r in load["rows"] if r["resource"]["id"] == r1["id"])
    cell = row["cells"][0]
    assert cell["available"] == 32  # 7, 9, 10, 11 (8 festivo)
    assert cell["assigned"] == 40
    assert cell["overload_hours"] == 16 and cell["overloaded_days"] == 2
    assert cell["saturation"] == 125.0
    daily = client.get("/api/resources-load?start=2026-12-07&end=2026-12-11&granularity=day").json()
    cells = next(r for r in daily["rows"] if r["resource"]["id"] == r1["id"])["cells"]
    assert [c["assigned"] for c in cells] == [16, 0, 16, 8, 0]
    assert cells[1]["available"] == 0  # festivo
    assert cells[4]["saturation"] == 0  # venerdì libero: inattività
    det = client.get(f"/api/resources/{r1['id']}/load-detail?start=2026-12-07&end=2026-12-07").json()
    assert {t["task_id"] for t in det[0]["tasks"]} == {a, b}


def test_overallocations_in_schedule_and_cross_project(client, project):
    pid, r1, a, b, s = scenario(client, project)
    over = {(o["task_id"], o["first_day"], o["last_day"], o["days"]) for o in s["overallocations"]}
    assert (a, "2026-12-07", "2026-12-09", 2) in over and (b, "2026-12-07", "2026-12-09", 2) in over
    # B su un'altra commessa: il carico conta su tutte le commesse attive
    assign(client, b, [])
    p2 = client.post("/api/projects", json={"code": "C-002", "name": "Altra", "planned_start": "2026-12-07"}).json()
    c, _ = add_task(client, p2["id"], "C", duration_minutes=D)
    assign(client, c, [{"resource_id": r1["id"]}])
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert [(o["task_id"], o["days"]) for o in s["overallocations"]] == [(a, 1)]
    client.post(f"/api/projects/{p2['id']}/archive")
    assert client.get(f"/api/projects/{pid}/schedule").json()["overallocations"] == []


def test_leveling_proposals_and_apply(client, project):
    pid, r1, a, b, _ = scenario(client, project)
    eps = client.post("/api/leveling/proposals", json={"status_date": "2026-12-01"}).json()
    assert len(eps) == 1
    ep = eps[0]
    assert ep["resource_id"] == r1["id"] and ep["first_day"] == "2026-12-07" and ep["last_day"] == "2026-12-09"
    assert ep["overload_hours"] == 16 and ep["peak_saturation"] == 200.0
    best = ep["candidates"][0]
    # B non critica (margine 1 g) viene proposta per prima; primo giorno utile: venerdì 11/12
    assert best["task_id"] == b and not best["critical"]
    assert best["proposed_start"] == "2026-12-11T08:00:00" and best["proposed_finish"] == "2026-12-14T17:00:00"
    assert best["delay_minutes"] == 3 * D
    assert best["finish_delta_minutes"] == 2 * D  # la commessa finisce il 14/12 invece del 10/12
    second = ep["candidates"][1]
    assert second["task_id"] == a and second["critical"] and second["proposed_start"] == "2026-12-10T08:00:00"
    # nessuna modifica finché non si approva
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s, b)["start"] == "2026-12-07T08:00:00"
    # approvazione
    r = client.post("/api/leveling/apply", json={"task_id": b, "start": best["proposed_start"]})
    assert r.status_code == 200
    s = r.json()
    tb = task_by_id(s, b)
    assert tb["start"] == "2026-12-11T08:00:00" and tb["constraint_type"] == "SNET"
    assert s["overallocations"] == []
    assert client.post("/api/leveling/proposals", json={"status_date": "2026-12-01"}).json() == []


def test_leveling_excludes_started_manual_fixed(client, project):
    pid, r1, a, b, _ = scenario(client, project)
    client.patch(f"/api/tasks/{a}", json={"percent_complete": 10})
    client.patch(f"/api/tasks/{b}", json={"scheduling_mode": "manual"})
    eps = client.post("/api/leveling/proposals", json={"status_date": "2026-12-01"}).json()
    assert eps and eps[0]["candidates"] == []
    assert "già iniziata" in eps[0]["reason"] and "manuale" in eps[0]["reason"]
    assert client.post("/api/leveling/apply", json={"task_id": b, "start": "2026-12-14T08:00:00"}).status_code == 400


def test_leveling_respects_other_resources(client, project):
    # B usa R1 e R2; R2 è occupata da C il 10-11/12 -> B può partire solo dal 14/12
    pid, r1, a, b, _ = scenario(client, project)
    r2 = res(client, "R2")
    assign(client, b, [{"resource_id": r1["id"]}, {"resource_id": r2["id"]}])
    c, _ = add_task(client, pid, "C", duration_minutes=2 * D, start="2026-12-10T08:00:00")
    assign(client, c, [{"resource_id": r2["id"]}])
    eps = client.post("/api/leveling/proposals", json={"status_date": "2026-12-01", "resource_id": r1["id"]}).json()
    cand = next(x for x in eps[0]["candidates"] if x["task_id"] == b)
    assert cand["proposed_start"] == "2026-12-14T08:00:00"


def test_copy_task_copies_assignments(client, project):
    pid, r1, a, b, _ = scenario(client, project)
    s = client.post(f"/api/projects/{pid}/tasks/paste", json={"source_task_ids": [a]}).json()
    new = s["created_ids"][0]
    assert any(x["task_id"] == new and x["resource_id"] == r1["id"] for x in s["assignments"])
    dup = client.post(f"/api/projects/{pid}/duplicate", json={"code": "COPIA"}).json()
    s2 = client.get(f"/api/projects/{dup['id']}/schedule").json()
    assert len(s2["assignments"]) == 3


def test_baseline_stores_resource_work(client, project):
    pid, r1, a, b, _ = scenario(client, project)
    client.post(f"/api/projects/{pid}/baselines", json={"number": 0})
    import sqlite3

    from app.config import get_settings

    con = sqlite3.connect(get_settings().db_path)
    rows = con.execute("SELECT task_id, resource_id, work_hours FROM baseline_assignment ORDER BY task_id").fetchall()
    con.close()
    assert rows == [(a, r1["id"], 24.0), (b, r1["id"], 16.0)]



def test_structural_overload_explained_and_holidays_merge_episodes(client):
    # Reparto 2 unità al 90% = 14,4 h/g; attività al 200% = 16 h/g su 8 giorni che scavalcano Natale
    cal_id = client.get("/api/calendars").json()[0]["id"]
    client.post(f"/api/calendars/{cal_id}/italian-holidays?year=2026")
    p = client.post("/api/projects", json={"code": "S", "name": "S", "planned_start": "2026-12-21"}).json()
    rep = res(client, "REP", resource_type="department", max_units=2, efficiency=0.9)
    t, _ = add_task(client, p["id"], "Saldatura", duration_minutes=6 * D)
    assign(client, t, [{"resource_id": rep["id"], "units": 2}])
    eps = client.post("/api/leveling/proposals", json={"status_date": "2026-12-01"}).json()
    assert len(eps) == 1  # 21-24/12 e 28-29/12: un solo episodio (25-27 non lavorativi)
    assert eps[0]["first_day"] == "2026-12-21" and eps[0]["last_day"] == "2026-12-29"
    assert eps[0]["candidates"][0]["proposed_start"] is None
    assert "spostarla non basta" in eps[0]["reason"]
