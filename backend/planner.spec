# -*- mode: python ; coding: utf-8 -*-
# Build della versione portabile: vedi scripts/build-portable.ps1
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH)
DIST = ROOT.parent / "frontend" / "dist"

datas = [
    (str(ROOT / "alembic.ini"), "."),
    (str(ROOT / "alembic"), "alembic"),
    (str(DIST), "frontend_dist"),
] + collect_data_files("reportlab") + collect_data_files("openpyxl")
hidden = (
    collect_submodules("uvicorn")
    + collect_submodules("app")
    + collect_submodules("alembic")
    + collect_submodules("sqlalchemy.dialects.sqlite")
    + collect_submodules("reportlab.pdfbase")
    + collect_submodules("openpyxl")
    + ["logging.config"]
)

a = Analysis(
    ["planner_entry.py"],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "_pytest", "IPython", "matplotlib", "numpy"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Planner",
    console=True,  # la finestra mostra stato e indirizzo; chiudendola si spegne l'app
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Planner", upx=False)
