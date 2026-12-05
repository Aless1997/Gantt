"""Test di integrazione API: persistenza, ricalcolo, struttura WBS, dipendenze, errori."""
from tests.conftest import add_task, task_by_id

D = 480


def test_health_and_openapi(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["db_revision"] == "0003"
    assert client.get("/openapi.json").status_code == 200


def test_standard_calendar_seeded(client):
    cals = client.get("/api/calendars").json()
    assert len(cals) == 1 and cals[0]["is_default"]
    cal = client.get(f"/api/calendars/{cals[0]['id']}").json()
    assert len(cal["working_times"]) == 10
    names = {e["name"] for e in cal["exceptions"]}
    assert "Natale" in names and "Lunedì dell'Angelo (Pasquetta)" in names


def test_project_crud_and_filters(client, project):
    pid = project["id"]
    assert project["status"] == "draft"
    r = client.post("/api/projects", json={"code": "c-001", "name": "Dup", "planned_start": "2026-12-07"})
    assert r.status_code == 409  # codice univoco, senza distinzione maiuscole/minuscole
    r = client.patch(f"/api/projects/{pid}", json={"status": "in_progress", "client": "  ACME  "})
    assert r.json()["status"] == "in_progress" and r.json()["client"] == "ACME"
    assert len(client.get("/api/projects?q=alfa").json()) == 1
    assert len(client.get("/api/projects?status=completed").json()) == 0
    assert len(client.get("/api/projects?client=acm").json()) == 1
    assert client.get("/api/projects/clients").json() == ["ACME"]
    r = client.patch(f"/api/projects/{pid}", json={"planned_finish": "2026-01-01"})
    assert r.status_code == 400
    r = client.post("/api/projects", json={"code": "X", "name": "X", "planned_start": "2026-12-07", "color": "red"})
    assert r.status_code == 422 and "Colore" in r.json()["detail"]


def test_period_filter(client, project):
    assert len(client.get("/api/projects?period_from=2026-12-01&period_to=2026-12-31").json()) == 1
    assert len(client.get("/api/projects?period_to=2026-11-30").json()) == 0


def test_archive_and_delete_requires_confirmation(client, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/delete", json={"confirm_code": "C-001"})
    assert r.status_code == 400  # prima archiviare
    client.post(f"/api/projects/{pid}/archive")
    assert client.get("/api/projects").json() == []
    assert len(client.get("/api/projects?archived=true").json()) == 1
    r = client.post(f"/api/projects/{pid}/delete", json={"confirm_code": "sbagliato"})
    assert r.status_code == 400
    r = client.post(f"/api/projects/{pid}/delete", json={"confirm_code": "C-001"})
    assert r.status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_task_creation_wbs_and_dates(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "Ingegneria")
    b, _ = add_task(client, pid, "Analisi", parent_id=a, duration_minutes=2 * D)
    c, s = add_task(client, pid, "Progettazione", parent_id=a, duration_minutes=3 * D)
    m, s = add_task(client, pid, "Consegna", is_milestone=True)
    ta, tb, tm = task_by_id(s, a), task_by_id(s, b), task_by_id(s, m)
    assert ta["task_type"] == "summary" and ta["wbs"] == "1"
    assert tb["wbs"] == "1.1" and task_by_id(s, c)["wbs"] == "1.2" and tm["wbs"] == "2"
    assert tb["start"] == "2026-12-07T08:00:00" and tb["finish"] == "2026-12-09T17:00:00"
    assert tm["duration_minutes"] == 0 and tm["task_type"] == "milestone"
    assert ta["finish"] == "2026-12-10T17:00:00"


def test_insert_after(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    add_task(client, pid, "C")
    _, s = add_task(client, pid, "B", after_task_id=a)
    assert [t["name"] for t in s["tasks"]] == ["A", "B", "C"]


def test_dependency_recalculation_persisted(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    b, _ = add_task(client, pid, "B", duration_minutes=D)
    c, _ = add_task(client, pid, "C", duration_minutes=D)
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b})
    r = client.post(
        f"/api/projects/{pid}/dependencies", json={"predecessor_id": b, "successor_id": c, "dep_type": "FS", "lag_minutes": D}
    )
    s = r.json()
    assert task_by_id(s, b)["start"] == "2026-12-10T08:00:00"
    assert task_by_id(s, c)["start"] == "2026-12-14T08:00:00"
    r = client.patch(f"/api/tasks/{a}", json={"duration_minutes": 3 * D})
    assert set(r.json()["changed_task_ids"]) >= {a, b, c}
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s, b)["start"] == "2026-12-11T08:00:00"
    assert task_by_id(s, c)["start"] == "2026-12-15T08:00:00"
    # modifica tipo e lag del collegamento
    dep_id = next(d["id"] for d in s["dependencies"] if d["successor_id"] == c)
    r = client.patch(f"/api/dependencies/{dep_id}", json={"dep_type": "SS", "lag_minutes": 0})
    assert task_by_id(r.json(), c)["start"] == "2026-12-11T08:00:00"
    r = client.delete(f"/api/dependencies/{dep_id}")
    assert task_by_id(r.json(), c)["start"] == "2026-12-07T08:00:00"


def test_cycle_rejected_and_nothing_saved(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    b, _ = add_task(client, pid, "B")
    c, _ = add_task(client, pid, "C")
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b})
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": b, "successor_id": c})
    r = client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": c, "successor_id": a})
    assert r.status_code == 409 and "circolare" in r.json()["detail"]
    r = client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": b, "successor_id": a})
    assert r.status_code == 400
    r = client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": a})
    assert r.status_code == 400
    assert len(client.get(f"/api/projects/{pid}/schedule").json()["dependencies"]) == 2


def test_move_creating_cycle_rolls_back(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    s_, _ = add_task(client, pid, "S")
    add_task(client, pid, "X", parent_id=s_)
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": s_})
    r = client.post(f"/api/tasks/{a}/move", json={"parent_id": s_, "index": 0})
    assert r.status_code == 409
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s, a)["parent_id"] is None


def test_drag_start_sets_snet_and_link_wins(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    b, _ = add_task(client, pid, "B")
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b})
    r = client.patch(f"/api/tasks/{b}", json={"start": "2026-12-15T08:00:00"})
    tb = task_by_id(r.json(), b)
    assert tb["constraint_type"] == "SNET" and tb["start"] == "2026-12-15T08:00:00"
    r = client.patch(f"/api/tasks/{b}", json={"start": "2026-12-07T08:00:00"})
    assert task_by_id(r.json(), b)["start"] == "2026-12-10T08:00:00"
    r = client.patch(f"/api/tasks/{b}", json={"constraint_type": "ASAP"})
    assert task_by_id(r.json(), b)["constraint_date"] is None


def test_finish_change_updates_duration(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    r = client.patch(f"/api/tasks/{a}", json={"finish": "2026-12-11T17:00:00"})
    t = task_by_id(r.json(), a)
    assert t["duration_minutes"] == 4 * D  # 7, 9, 10, 11 (l'8 è festivo)
    r = client.patch(f"/api/tasks/{a}", json={"finish": "2026-12-01T17:00:00"})
    assert r.status_code == 400


def test_milestone_toggle(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    t = task_by_id(client.patch(f"/api/tasks/{a}", json={"is_milestone": True}).json(), a)
    assert t["duration_minutes"] == 0 and t["task_type"] == "milestone"
    assert client.patch(f"/api/tasks/{a}", json={"duration_minutes": 60}).status_code == 400
    t = task_by_id(client.patch(f"/api/tasks/{a}", json={"is_milestone": False}).json(), a)
    assert t["duration_minutes"] == D


def test_manual_task_not_moved_with_warning(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    b, _ = add_task(client, pid, "B", scheduling_mode="manual", start="2026-12-07T08:00:00")
    r = client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b})
    s = r.json()
    assert task_by_id(s, b)["start"] == "2026-12-07T08:00:00"
    assert any(w["code"] == "LINK_VIOLATED" and w["task_id"] == b for w in s["warnings"])
    assert any(w["code"] == "LINK_VIOLATED" for w in client.get(f"/api/projects/{pid}/schedule").json()["warnings"])
    # Passando ad automatico l'attività si sposta e l'avviso sparisce
    s = client.patch(f"/api/tasks/{b}", json={"scheduling_mode": "auto"}).json()
    assert task_by_id(s, b)["start"] == "2026-12-10T08:00:00"


def test_summary_locked_fields(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "S")
    add_task(client, pid, "X", parent_id=a)
    r = client.patch(f"/api/tasks/{a}", json={"duration_minutes": 100})
    assert r.status_code == 400
    r = client.patch(f"/api/tasks/{a}", json={"name": "Riepilogo"})
    assert r.status_code == 200


def test_progress_status_coherence_and_weighted_summary(client, project):
    pid = project["id"]
    s_, _ = add_task(client, pid, "S")
    a, _ = add_task(client, pid, "A", parent_id=s_, duration_minutes=D)
    b, _ = add_task(client, pid, "B", parent_id=s_, duration_minutes=3 * D)
    s = client.patch(f"/api/tasks/{a}", json={"percent_complete": 100}).json()
    assert task_by_id(s, a)["status"] == "completed"
    assert task_by_id(s, s_)["percent_complete"] == 25.0
    s = client.patch(f"/api/tasks/{b}", json={"percent_complete": 50}).json()
    assert task_by_id(s, b)["status"] == "in_progress"
    assert task_by_id(s, s_)["percent_complete"] == 62.5
    assert task_by_id(s, b)["remaining_minutes"] == 720
    assert client.get(f"/api/projects/{pid}").json()["percent_complete"] == 62.5


def test_indent_outdent_move(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    b, _ = add_task(client, pid, "B")
    c, _ = add_task(client, pid, "C")
    s = client.post(f"/api/tasks/{b}/indent").json()
    assert task_by_id(s, b)["parent_id"] == a and task_by_id(s, b)["wbs"] == "1.1"
    assert task_by_id(s, c)["wbs"] == "2"
    assert client.post(f"/api/tasks/{a}/indent").status_code == 400
    s = client.post(f"/api/tasks/{b}/outdent").json()
    assert task_by_id(s, b)["parent_id"] is None and task_by_id(s, b)["wbs"] == "2"
    assert task_by_id(s, a)["task_type"] == "task"
    s = client.post(f"/api/tasks/{c}/move", json={"parent_id": None, "index": 0}).json()
    assert [t["name"] for t in s["tasks"]] == ["C", "A", "B"]
    r = client.post(f"/api/tasks/{a}/move", json={"parent_id": a, "index": 0})
    assert r.status_code == 400


def test_copy_paste_with_internal_links(client, project):
    pid = project["id"]
    s_, _ = add_task(client, pid, "Fase")
    a, _ = add_task(client, pid, "A", parent_id=s_)
    b, _ = add_task(client, pid, "B", parent_id=s_)
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b})
    s = client.post(f"/api/projects/{pid}/tasks/paste", json={"source_task_ids": [s_], "after_task_id": s_}).json()
    assert len(s["tasks"]) == 6
    assert len(s["dependencies"]) == 2
    new_root = task_by_id(s, s["created_ids"][0])
    assert new_root["wbs"] == "2" and new_root["task_type"] == "summary"


def test_delete_subtree(client, project):
    pid = project["id"]
    s_, _ = add_task(client, pid, "Fase")
    a, _ = add_task(client, pid, "A", parent_id=s_)
    b, _ = add_task(client, pid, "B")
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b})
    s = client.post(f"/api/projects/{pid}/tasks/delete", json={"task_ids": [s_]}).json()
    assert [t["name"] for t in s["tasks"]] == ["B"]
    assert s["dependencies"] == []
    assert task_by_id(s, b)["wbs"] == "1"


def test_bulk_update(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    b, _ = add_task(client, pid, "B")
    r = client.post(
        f"/api/projects/{pid}/tasks/bulk-update",
        json={"task_ids": [a, b], "changes": {"priority": "high", "assignee": "Mario"}},
    )
    assert all(t["priority"] == "high" and t["assignee"] == "Mario" for t in r.json()["tasks"])
    r = client.post(f"/api/projects/{pid}/tasks/bulk-update", json={"task_ids": [a], "changes": {"name": "X"}})
    assert r.status_code == 400


def test_project_start_change_reschedules(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    client.patch(f"/api/projects/{pid}", json={"planned_start": "2026-12-14"})
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s, a)["start"] == "2026-12-14T08:00:00"


def test_deadline_warning_and_late_flag(client, project):
    pid = project["id"]
    add_task(client, pid, "A", duration_minutes=10 * D)
    client.patch(f"/api/projects/{pid}", json={"planned_finish": "2026-12-10"})
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert any(w["code"] == "DEADLINE_EXCEEDED" for w in s["warnings"])
    assert s["project"]["late"] is True


def test_calendar_exception_reschedules(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    cal_id = project["calendar_id"]
    r = client.post(
        f"/api/calendars/{cal_id}/exceptions", json={"name": "Chiusura", "start_date": "2026-12-07", "end_date": "2026-12-07"}
    )
    assert r.status_code == 201
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s, a)["start"] == "2026-12-09T08:00:00"
    client.delete(f"/api/calendars/{cal_id}/exceptions/{r.json()['id']}")
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s, a)["start"] == "2026-12-07T08:00:00"


def test_calendar_week_validation(client):
    cal_id = client.get("/api/calendars").json()[0]["id"]
    r = client.patch(
        f"/api/calendars/{cal_id}",
        json={"working_times": [{"weekday": 0, "start_minute": 480, "end_minute": 720}, {"weekday": 0, "start_minute": 600, "end_minute": 900}]},
    )
    assert r.status_code == 400
    nw = client.get(f"/api/calendars/{cal_id}/nonworking?start=2026-12-01&end=2026-12-31").json()
    assert "2026-12-25" in nw["days"] and "2026-12-05" in nw["days"]
    assert nw["day_start_minute"] == 480 and nw["day_end_minute"] == 1020


def test_duplicate_and_template(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    b, _ = add_task(client, pid, "B")
    client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b})
    r = client.post(f"/api/projects/{pid}/duplicate", json={"code": "TPL-1", "as_template": True})
    assert r.status_code == 201
    tpl = r.json()
    assert tpl["is_template"]
    assert len(client.get("/api/projects").json()) == 1
    assert len(client.get("/api/projects?templates=true").json()) == 1
    r = client.post(
        "/api/projects",
        json={"code": "C-002", "name": "Da modello", "planned_start": "2027-01-11", "template_id": tpl["id"]},
    )
    assert r.status_code == 201
    s = client.get(f"/api/projects/{r.json()['id']}/schedule").json()
    assert len(s["tasks"]) == 2 and len(s["dependencies"]) == 1
    assert s["tasks"][0]["start"] == "2027-01-11T08:00:00"
    assert s["tasks"][1]["start"] == "2027-01-12T08:00:00"


def test_persistence_across_restart(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("PLANNER_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    with TestClient(create_app(serve_frontend=False, configure_logging=False)) as c:
        pid = c.post("/api/projects", json={"code": "P", "name": "Persistente", "planned_start": "2026-12-07"}).json()["id"]
        c.post(f"/api/projects/{pid}/tasks", json={"name": "Attività"})
    with TestClient(create_app(serve_frontend=False, configure_logging=False)) as c:
        s = c.get(f"/api/projects/{pid}/schedule").json()
        assert s["project"]["name"] == "Persistente" and s["tasks"][0]["name"] == "Attività"
    get_settings.cache_clear()


def test_backup_and_verify(tmp_path, client, project):
    from app import cli

    dest = cli.backup(tmp_path / "bk")
    ok, msg = cli.verify_db(dest)
    assert ok and "1 progetti" in msg
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"non un database")
    assert not cli.verify_db(bad)[0]


def test_set_predecessors_atomic(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    b, _ = add_task(client, pid, "B", duration_minutes=2 * D)
    c, _ = add_task(client, pid, "C")
    r = client.put(f"/api/tasks/{c}/predecessors", json={"items": [{"predecessor_id": a}, {"predecessor_id": b, "dep_type": "SS", "lag_minutes": D}]})
    s = r.json()
    assert len(s["dependencies"]) == 2
    assert task_by_id(s, c)["start"] == "2026-12-09T08:00:00"
    # sostituzione: rimane solo B FS
    s = client.put(f"/api/tasks/{c}/predecessors", json={"items": [{"predecessor_id": b}]}).json()
    assert [(d["predecessor_id"], d["dep_type"]) for d in s["dependencies"]] == [(b, "FS")]
    # ciclo -> nessuna modifica salvata
    client.put(f"/api/tasks/{a}/predecessors", json={"items": [{"predecessor_id": c}]})
    r = client.put(f"/api/tasks/{c}/predecessors", json={"items": [{"predecessor_id": a}]})
    assert r.status_code in (400, 409)
    deps = client.get(f"/api/projects/{pid}/schedule").json()["dependencies"]
    assert {(d["predecessor_id"], d["successor_id"]) for d in deps} == {(b, c), (c, a)}


def test_link_chain(client, project):
    pid = project["id"]
    ids = [add_task(client, pid, n)[0] for n in "ABC"]
    s = client.post(f"/api/projects/{pid}/dependencies/chain", json={"task_ids": ids}).json()
    assert len(s["dependencies"]) == 2
    assert task_by_id(s, ids[2])["start"] == "2026-12-10T08:00:00"


def test_outdent_many_skips_top_level(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    b, _ = add_task(client, pid, "B", parent_id=a)
    c, _ = add_task(client, pid, "C")
    s = client.post(f"/api/projects/{pid}/tasks/outdent", json={"task_ids": [a, b, c]}).json()
    assert task_by_id(s, b)["parent_id"] is None
    r = client.post(f"/api/projects/{pid}/tasks/outdent", json={"task_ids": [a, c]})
    assert r.status_code == 400 and "primo livello" in r.json()["detail"]


def test_unknown_api_route_gives_clear_message(client):
    for method in ("get", "post", "patch"):
        r = getattr(client, method)("/api/funzione-inesistente", **({} if method == "get" else {"json": {}}))
        assert r.status_code == 404 and "riavviarlo" in r.json()["detail"]
