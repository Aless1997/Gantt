"""Programma di avvio (Planner.exe / python -m app.launcher)."""
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_launcher_starts_serves_and_detects_running(tmp_path):
    port = _free_port()
    cmd = [sys.executable, "-m", "app.launcher", "--no-browser", "--port", str(port), "--data-dir", str(tmp_path)]
    p = subprocess.Popen(cmd, cwd=BACKEND, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        ok = False
        for _ in range(60):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=2) as r:
                    ok = r.status == 200
                    break
            except Exception:
                time.sleep(0.5)
        assert ok, "il server non risponde"
        assert (tmp_path / "planner.db").exists()
        # secondo avvio: non avvia un altro server, esce subito con codice 0
        r2 = subprocess.run(cmd, cwd=BACKEND, capture_output=True, timeout=30)
        assert r2.returncode == 0
        assert b"esecuzione" in r2.stdout
    finally:
        p.terminate()
        p.wait(timeout=15)


def test_launcher_cli_passthrough(tmp_path, monkeypatch):
    monkeypatch.setenv("PLANNER_DATA_DIR", str(tmp_path))
    from app.config import get_settings

    get_settings.cache_clear()
    r = subprocess.run([sys.executable, "-m", "app.launcher", "list-backups"], cwd=BACKEND, capture_output=True, timeout=30,
                       env={**__import__("os").environ, "PLANNER_DATA_DIR": str(tmp_path)})
    assert r.returncode == 0 and b"Nessun backup" in r.stdout
    get_settings.cache_clear()
