"""Riga di comando: migrazioni, backup verificato e ripristino del database.

Uso (dalla cartella backend, con l'ambiente virtuale):
    python -m app.cli migrate
    python -m app.cli backup [--dest CARTELLA]
    python -m app.cli verify FILE
    python -m app.cli restore FILE [--yes]
    python -m app.cli list-backups
"""
from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from .config import get_settings

REQUIRED_TABLES = {"project", "task", "task_dependency", "calendar", "alembic_version"}  # tabelle minime (rev. 0001+)


def verify_db(path: Path) -> tuple[bool, str]:
    if not path.exists():
        return False, f"File non trovato: {path}"
    try:
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            res = con.execute("PRAGMA integrity_check").fetchone()[0]
            if res != "ok":
                return False, f"Controllo integrità fallito: {res}"
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            missing = REQUIRED_TABLES - tables
            if missing:
                return False, "Tabelle mancanti: " + ", ".join(sorted(missing))
            rev = con.execute("SELECT version_num FROM alembic_version").fetchone()
            n_proj = con.execute("SELECT COUNT(*) FROM project").fetchone()[0]
            n_task = con.execute("SELECT COUNT(*) FROM task").fetchone()[0]
            return True, f"OK - revisione schema {rev[0] if rev else '?'}, {n_proj} progetti, {n_task} attività"
        finally:
            con.close()
    except sqlite3.DatabaseError as exc:
        return False, f"File non valido: {exc}"


def backup(dest_dir: Path | None = None) -> Path:
    """Backup a caldo con l'API di backup di SQLite (coerente anche con l'app in esecuzione)."""
    settings = get_settings()
    src = settings.db_path
    if not src.exists():
        raise SystemExit(f"Database non trovato: {src}")
    dest_dir = dest_dir or settings.backup_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"planner_{datetime.now():%Y%m%d_%H%M%S}.db"
    s = sqlite3.connect(src)
    d = sqlite3.connect(dest)
    try:
        s.backup(d)
    finally:
        d.close()
        s.close()
    ok, msg = verify_db(dest)
    if not ok:
        dest.unlink(missing_ok=True)
        raise SystemExit(f"Backup NON valido, eliminato: {msg}")
    print(f"Backup creato: {dest}\n{msg}")
    return dest


def restore(file: Path, assume_yes: bool = False) -> None:
    settings = get_settings()
    ok, msg = verify_db(file)
    if not ok:
        raise SystemExit(f"Ripristino annullato, backup non valido: {msg}")
    print(f"Backup verificato: {msg}")
    if not assume_yes:
        ans = input(f"Sostituire il database corrente {settings.db_path}? L'app deve essere chiusa. [s/N] ")
        if ans.strip().lower() not in ("s", "si", "sì", "y", "yes"):
            print("Ripristino annullato.")
            return
    # Copia di sicurezza del database corrente prima della sostituzione
    if settings.db_path.exists():
        safety = backup(settings.backup_dir)
        print(f"Copia di sicurezza del database corrente: {safety}")
    for suffix in ("-wal", "-shm"):
        Path(str(settings.db_path) + suffix).unlink(missing_ok=True)
    tmp = settings.db_path.with_suffix(".restore_tmp")
    shutil.copy2(file, tmp)
    tmp.replace(settings.db_path)
    ok, msg = verify_db(settings.db_path)
    print(("Ripristino completato: " if ok else "ATTENZIONE: ") + msg)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="planner")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="Applica le migrazioni del database")
    b = sub.add_parser("backup", help="Crea un backup verificato")
    b.add_argument("--dest", type=Path)
    v = sub.add_parser("verify", help="Verifica un file di backup")
    v.add_argument("file", type=Path)
    r = sub.add_parser("restore", help="Ripristina da backup (app chiusa)")
    r.add_argument("file", type=Path)
    r.add_argument("--yes", action="store_true")
    sub.add_parser("list-backups", help="Elenca i backup")
    args = parser.parse_args(argv)

    if args.cmd == "migrate":
        from .main import init_database

        init_database()
        print(f"Database aggiornato: {get_settings().db_path}")
    elif args.cmd == "backup":
        backup(args.dest)
    elif args.cmd == "verify":
        ok, msg = verify_db(args.file)
        print(msg)
        sys.exit(0 if ok else 1)
    elif args.cmd == "restore":
        restore(args.file, args.yes)
    elif args.cmd == "list-backups":
        d = get_settings().backup_dir
        files = sorted(d.glob("planner_*.db")) if d.exists() else []
        for f in files:
            print(f"{f.name}\t{f.stat().st_size / 1024:.0f} KB")
        if not files:
            print("Nessun backup presente.")


if __name__ == "__main__":
    main()
