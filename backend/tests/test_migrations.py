"""Le migrazioni non devono perdere dati né vincoli (le ricostruzioni di tabella su SQLite sono delicate)."""
import sqlite3

import pytest
from alembic import command

from app.db import make_engine
from app.migrations import alembic_config, upgrade_to_head


def _upgrade_to(engine, rev):
    cfg = alembic_config()
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.commit()
        with conn.begin():
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, rev)


def test_upgrade_0001_to_head_preserves_data_and_constraints(tmp_path):
    db = tmp_path / "m.db"
    engine = make_engine(f"sqlite:///{db.as_posix()}")
    _upgrade_to(engine, "0001")
    con = sqlite3.connect(db)
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(
        """
        INSERT INTO calendar (id, name, is_default, hours_per_day) VALUES (1, 'Standard', 1, 8);
        INSERT INTO project (id, code, name, project_type, status, priority, planned_start, color, calendar_id, is_template)
            VALUES (1, 'P1', 'Prova', 'project', 'draft', 'normal', '2026-12-07', '#2563eb', 1, 0);
        INSERT INTO task (id, project_id, parent_id, sort_order, wbs, name, task_type, is_milestone, scheduling_mode,
            start, finish, duration_minutes, percent_complete, status, priority, constraint_type, constraint_date)
            VALUES (1, 1, NULL, 0, '1', 'Fase', 'summary', 0, 'auto', '2026-12-07 08:00:00', '2026-12-09 17:00:00', 960, 0,
                    'not_started', 'normal', 'ASAP', NULL),
                   (2, 1, 1, 0, '1.1', 'A', 'task', 0, 'auto', '2026-12-07 08:00:00', '2026-12-07 17:00:00', 480, 50,
                    'in_progress', 'normal', 'SNET', '2026-12-07 08:00:00'),
                   (3, 1, 1, 1, '1.2', 'B', 'task', 0, 'auto', '2026-12-09 08:00:00', '2026-12-09 17:00:00', 480, 0,
                    'not_started', 'normal', 'ASAP', NULL);
        INSERT INTO task_dependency (id, project_id, predecessor_id, successor_id, dep_type, lag_minutes)
            VALUES (1, 1, 2, 3, 'FS', 0);
        """
    )
    con.commit()
    con.close()

    upgrade_to_head(engine)
    engine.dispose()

    con = sqlite3.connect(db)
    con.execute("PRAGMA foreign_keys=ON")
    assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0003"
    assert con.execute("SELECT COUNT(*) FROM task").fetchone()[0] == 3
    assert con.execute("SELECT COUNT(*) FROM task_dependency").fetchone()[0] == 1
    assert con.execute("SELECT parent_id, constraint_type, duration_elapsed, is_critical FROM task WHERE id=2").fetchone() == (1, "SNET", 0, 0)
    assert con.execute("SELECT schedule_from FROM project WHERE id=1").fetchone()[0] == "start"
    task_sql = con.execute("SELECT sql FROM sqlite_master WHERE name='task'").fetchone()[0]
    for expected in ("MFO", "ck_task_status_valid", "ck_task_percent_range", "ck_task_dates_order", "ON DELETE CASCADE"):
        assert expected in task_sql, expected
    assert "ck_project_schedule_from_valid" in con.execute("SELECT sql FROM sqlite_master WHERE name='project'").fetchone()[0]
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE task SET constraint_type='XYZ' WHERE id=2")
    con.execute("UPDATE task SET constraint_type='MFO' WHERE id=2")
    # Le cascate funzionano ancora dopo la ricostruzione della tabella
    con.execute("DELETE FROM task WHERE id=1")
    assert con.execute("SELECT COUNT(*) FROM task").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM task_dependency").fetchone()[0] == 0
    con.close()


def test_downgrade_and_reupgrade(tmp_path):
    db = tmp_path / "d.db"
    engine = make_engine(f"sqlite:///{db.as_posix()}")
    upgrade_to_head(engine)
    cfg = alembic_config()
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.commit()
        with conn.begin():
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, "0001")
    upgrade_to_head(engine)
    engine.dispose()
    con = sqlite3.connect(db)
    assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0003"
    con.close()


def test_startup_fills_missing_cpm_values(tmp_path, monkeypatch):
    """Progetti esistenti prima della revisione 0002: all'avvio i valori CPM vengono calcolati."""
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("PLANNER_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    with TestClient(create_app(serve_frontend=False, configure_logging=False)) as c:
        pid = c.post("/api/projects", json={"code": "P", "name": "P", "planned_start": "2026-12-07"}).json()["id"]
        c.post(f"/api/projects/{pid}/tasks", json={"name": "A"})
    con = sqlite3.connect(tmp_path / "planner.db")
    con.execute("UPDATE task SET late_start=NULL, late_finish=NULL, total_float=NULL, is_critical=0")
    con.commit()
    con.close()
    with TestClient(create_app(serve_frontend=False, configure_logging=False)) as c:
        t = c.get(f"/api/projects/{pid}/schedule").json()["tasks"][0]
        assert t["late_start"] is not None and t["total_float"] == 0 and t["is_critical"]
    get_settings.cache_clear()
