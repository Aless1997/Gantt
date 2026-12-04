"""Fase 2 via API: CPM persistito, vincoli, pianificazione a ritroso, tempo trascorso, baseline."""
from tests.conftest import add_task, task_by_id

D = 480


def link(client, pid, a, b, **kw):
    r = client.post(f"/api/projects/{pid}/dependencies", json={"predecessor_id": a, "successor_id": b, **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_critical_path_and_float_persisted(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    b, _ = add_task(client, pid, "B", duration_minutes=3 * D)
    c, _ = add_task(client, pid, "C", duration_minutes=D)
    link(client, pid, a, b)
    s = link(client, pid, a, c)
    assert task_by_id(s, a)["is_critical"] and task_by_id(s, b)["is_critical"]
    tc = task_by_id(s, c)
    assert not tc["is_critical"] and tc["total_float"] == 2 * D
    assert tc["late_start"] == "2026-12-14T08:00:00" and tc["early_start"] == "2026-12-10T08:00:00"
    # rilettura dal DB
    s2 = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s2, c)["total_float"] == 2 * D
    # allungando C diventa critica
    s3 = client.patch(f"/api/tasks/{c}", json={"duration_minutes": 4 * D}).json()
    assert task_by_id(s3, c)["is_critical"] and not task_by_id(s3, b)["is_critical"]


def test_all_constraint_types(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    s = client.patch(f"/api/tasks/{a}", json={"constraint_type": "MSO", "constraint_date": "2026-12-14T08:00:00"}).json()
    assert task_by_id(s, a)["start"] == "2026-12-14T08:00:00"
    s = client.patch(f"/api/tasks/{a}", json={"constraint_type": "MFO", "constraint_date": "2026-12-11T17:00:00"}).json()
    assert task_by_id(s, a)["finish"] == "2026-12-11T17:00:00"
    s = client.patch(f"/api/tasks/{a}", json={"constraint_type": "FNET", "constraint_date": "2026-12-16T17:00:00"}).json()
    assert task_by_id(s, a)["finish"] == "2026-12-16T17:00:00"
    s = client.patch(f"/api/tasks/{a}", json={"constraint_type": "ALAP"}).json()
    assert task_by_id(s, a)["constraint_date"] is None
    assert task_by_id(s, a)["start"] == "2026-12-07T08:00:00"  # unica attività: fine progetto = sua fine
    s = client.patch(f"/api/tasks/{a}", json={"constraint_type": "FNLT", "constraint_date": "2026-12-07T17:00:00"}).json()
    t = task_by_id(s, a)
    assert t["total_float"] < 0 and t["is_critical"]
    assert any(w["code"] == "CONSTRAINT_CONFLICT" for w in s["warnings"])
    # tipo con data obbligatoria senza data: usa la data corrente dell'attività
    s = client.patch(f"/api/tasks/{a}", json={"constraint_type": "SNLT"}).json()
    assert task_by_id(s, a)["constraint_date"] == task_by_id(s, a)["start"]
    r = client.patch(f"/api/tasks/{a}", json={"constraint_type": "XXX"})
    assert r.status_code == 422


def test_mso_drag_keeps_hard_constraint(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A")
    client.patch(f"/api/tasks/{a}", json={"constraint_type": "MSO", "constraint_date": "2026-12-10T08:00:00"})
    s = client.patch(f"/api/tasks/{a}", json={"start": "2026-12-14T00:00:00"}).json()
    t = task_by_id(s, a)
    assert t["constraint_type"] == "MSO" and t["constraint_date"] == "2026-12-14T08:00:00"


def test_backward_project(client, project):
    pid = project["id"]
    r = client.patch(f"/api/projects/{pid}", json={"schedule_from": "finish"})
    assert r.status_code == 400  # serve la data di consegna
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    b, _ = add_task(client, pid, "B", duration_minutes=3 * D)
    link(client, pid, a, b)
    r = client.patch(f"/api/projects/{pid}", json={"schedule_from": "finish", "planned_finish": "2026-12-18"})
    assert r.status_code == 200
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert task_by_id(s, b)["finish"] == "2026-12-18T17:00:00"
    assert task_by_id(s, a)["start"] == "2026-12-14T08:00:00"
    # trascinare a ritroso imposta «Non iniziare dopo»
    s = client.patch(f"/api/tasks/{a}", json={"start": "2026-12-10T00:00:00"}).json()
    ta = task_by_id(s, a)
    assert ta["constraint_type"] == "SNLT" and ta["start"] == "2026-12-10T08:00:00"
    # consegna troppo vicina: avviso
    client.patch(f"/api/projects/{pid}", json={"planned_finish": "2026-12-09"})
    s = client.get(f"/api/projects/{pid}/schedule").json()
    assert any(w["code"] == "START_BEFORE_PROJECT" for w in s["warnings"])
    r = client.post("/api/projects", json={"code": "X", "name": "X", "planned_start": "2026-12-07", "schedule_from": "finish"})
    assert r.status_code == 422


def test_elapsed_lag_and_duration(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "Getto", start="2026-12-11T08:00:00")
    b, _ = add_task(client, pid, "Stagionatura", duration_minutes=D)
    c, _ = add_task(client, pid, "Disarmo")
    s = client.patch(f"/api/tasks/{b}", json={"duration_elapsed": True}).json()
    assert task_by_id(s, b)["duration_minutes"] == 1440 and task_by_id(s, b)["duration_elapsed"]
    client.patch(f"/api/tasks/{b}", json={"duration_minutes": 2 * 1440})
    link(client, pid, a, b)
    s = link(client, pid, b, c)
    assert task_by_id(s, b)["start"] == "2026-12-11T17:00:00"
    assert task_by_id(s, b)["finish"] == "2026-12-13T17:00:00"
    assert task_by_id(s, c)["start"] == "2026-12-14T08:00:00"
    # ritardo trascorso sul collegamento tramite colonna predecessori
    s = client.put(f"/api/tasks/{c}/predecessors", json={"items": [{"predecessor_id": a, "lag_minutes": 3 * 1440, "lag_elapsed": True}]}).json()
    dep = next(d for d in s["dependencies"] if d["successor_id"] == c)
    assert dep["lag_elapsed"] is True
    assert task_by_id(s, c)["start"] == "2026-12-15T08:00:00"  # ven 17:00 + 72 h = lun 17:00 -> mar 08:00
    # tornando a durata lavorativa si conservano i giorni (2 gt -> 2 g)
    s = client.patch(f"/api/tasks/{b}", json={"duration_elapsed": False}).json()
    assert task_by_id(s, b)["duration_minutes"] == 2 * D


def test_baseline_save_conflict_overwrite_compare_delete(client, project):
    pid = project["id"]
    a, _ = add_task(client, pid, "A", duration_minutes=2 * D)
    b, _ = add_task(client, pid, "B", duration_minutes=3 * D)
    link(client, pid, a, b)
    r = client.post(f"/api/projects/{pid}/baselines", json={"number": 0})
    assert r.status_code == 201 and r.json()["task_count"] == 2 and r.json()["name"] == "Baseline 0"
    r = client.post(f"/api/projects/{pid}/baselines", json={"number": 0, "name": "Nuova"})
    assert r.status_code == 409 and r.json()["exists"] is True
    # ritardo: A si allunga di 2 giorni
    client.patch(f"/api/tasks/{a}", json={"duration_minutes": 4 * D})
    c, _ = add_task(client, pid, "Nuova attività")
    cmp = client.get(f"/api/projects/{pid}/baselines/0/comparison?status_date=2026-12-09T17:00:00").json()
    rows = {t["task_id"]: t for t in cmp["tasks"]}
    assert rows[a]["finish_variance"] == 2 * D and rows[a]["start_variance"] == 0
    assert rows[a]["duration_variance"] == 2 * D
    assert rows[b]["start_variance"] == 2 * D and rows[b]["finish_variance"] == 2 * D
    assert cmp["finish_slip"] == 2 * D
    assert cmp["late_tasks"] == 2
    assert cmp["tasks_not_in_baseline"] == 1
    # al 9/12 sera la baseline prevedeva A completata (7 e 9 dicembre)
    assert rows[a]["expected_percent"] == 100.0 and rows[a]["progress_variance"] == -100.0
    # sovrascrittura confermata
    r = client.post(f"/api/projects/{pid}/baselines", json={"number": 0, "overwrite": True})
    assert r.status_code == 201 and r.json()["task_count"] == 3
    cmp = client.get(f"/api/projects/{pid}/baselines/0/comparison").json()
    assert cmp["finish_slip"] == 0 and cmp["late_tasks"] == 0
    client.post(f"/api/projects/{pid}/baselines", json={"number": 1, "name": "Revisione cliente"})
    lst = client.get(f"/api/projects/{pid}/baselines").json()
    assert [x["number"] for x in lst] == [0, 1]
    assert client.delete(f"/api/baselines/{lst[1]['id']}").status_code == 204
    assert client.get(f"/api/projects/{pid}/baselines/1/comparison").status_code == 404
    assert client.post(f"/api/projects/{pid}/baselines", json={"number": 11}).status_code == 422
    # eliminando un'attività la baseline resta coerente
    client.post(f"/api/projects/{pid}/tasks/delete", json={"task_ids": [c]})
    assert client.get(f"/api/projects/{pid}/baselines").json()[0]["task_count"] == 2


def test_timestamps_are_local_time(client, project):
    from datetime import datetime, timedelta

    r = client.post(f"/api/projects/{project['id']}/baselines", json={"number": 2})
    saved = datetime.fromisoformat(r.json()["updated_at"])
    assert abs(saved - datetime.now()) < timedelta(minutes=2)
    created = datetime.fromisoformat(client.get(f"/api/projects/{project['id']}").json()["created_at"])
    assert abs(created - datetime.now()) < timedelta(minutes=2)
