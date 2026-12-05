"""Script di ingresso per PyInstaller (Planner.exe)."""
import multiprocessing
import sys

from app.launcher import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(main())
