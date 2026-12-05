"""Punto di ingresso di Planner.exe (versione portabile) e alternativa a scripts/start.ps1.

Uso:
    Planner.exe                     avvia l'app e apre il browser
    Planner.exe --no-browser        avvia senza aprire il browser
    Planner.exe --port 9000         porta diversa (default 8765)
    Planner.exe backup [--dest D]   backup verificato del database
    Planner.exe verify FILE         verifica un backup
    Planner.exe restore FILE        ripristino (app chiusa)
    Planner.exe list-backups        elenco backup

Chiudere la finestra per spegnere l'applicazione.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.request
import webbrowser

CLI_COMMANDS = {"migrate", "backup", "verify", "restore", "list-backups"}


def _health(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=2) as r:
            return json.load(r).get("status") == "ok"
    except Exception:
        return False


def _open_when_ready(url: str) -> None:
    for _ in range(120):
        if _health(url):
            webbrowser.open(url)
            return
        time.sleep(0.5)


def _pause_on_error(msg: str) -> None:
    print(msg, file=sys.stderr)
    if getattr(sys, "frozen", False):
        try:
            input("\nPremere Invio per chiudere...")
        except EOFError:
            pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in CLI_COMMANDS:
        from .cli import main as cli_main

        cli_main(argv)
        return 0

    parser = argparse.ArgumentParser(prog="Planner", description="Project & Production Planner")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PLANNER_PORT", "8765")))
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--data-dir", help="cartella dei dati (default: «data» accanto al programma)")
    args = parser.parse_args(argv)

    if args.data_dir:
        os.environ["PLANNER_DATA_DIR"] = os.path.abspath(args.data_dir)
    url = f"http://127.0.0.1:{args.port}"
    if _health(url):
        print(f"Planner è già in esecuzione su {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    try:
        import uvicorn

        from .config import get_settings
        from .main import create_app

        settings = get_settings()
        app = create_app()
    except Exception as exc:  # pragma: no cover - diagnostica all'avvio
        _pause_on_error(f"Impossibile avviare Planner: {exc}")
        return 1

    print("Project & Production Planner")
    print(f"Indirizzo: {url}")
    print(f"Dati:      {settings.data_dir}")
    print("Per spegnere l'applicazione chiudere questa finestra (o premere Ctrl+C).\n")
    if not args.no_browser:
        threading.Thread(target=_open_when_ready, args=(url,), daemon=True).start()
    try:
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    except (OSError, SystemExit) as exc:  # es. porta occupata (uvicorn termina con SystemExit)
        if isinstance(exc, SystemExit) and not exc.code:
            return 0
        _pause_on_error(
            f"Impossibile avviare il server sulla porta {args.port}. Se è occupata da un altro programma "
            "provare con: Planner.exe --port 8790"
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
