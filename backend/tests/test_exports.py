"""Esportazioni PDF ed Excel del Gantt."""
import re
from datetime import datetime
from io import BytesIO

from openpyxl import load_workbook

from tests.conftest import add_task

D = 480


def setup_project(client, project, n_extra=0):
    pid = project["id"]
    fase, _ = add_task(client, pid, "Ingegneria")
    a, _ = add_task(client, pid, "Analisi requisiti", parent_id=fase, duration_minutes=3 * D)
    b, _ = add_task(client, pid, "Progettazione esecutiva", parent_id=fase, duration_minutes=5 * D)
    m, _ = add_task(client, pid, "Approvazione", is_milestone=True)
    client.post(f"/api/projects/{pid}/dependencies/chain", json={"task_ids": [a, b, m]})
    r = client.post("/api/resources", json={"code": "MR", "name": "Mario Rossi"}).json()
    client.put(f"/api/tasks/{a}/assignments", json={"items": [{"resource_id": r["id"]}]})
    client.patch(f"/api/tasks/{a}", json={"percent_complete": 50})
    for i in range(n_extra):
        add_task(client, pid, f"Attività aggiuntiva {i + 1}", duration_minutes=D)
    return pid, fase, a, b, m


def export(client, pid, **body):
    r = client.post(f"/api/projects/{pid}/export", json=body)
    assert r.status_code == 200, r.text
    return r


def test_pdf_export_paginates_and_names_file(client, project):
    pid, *_ = setup_project(client, project, n_extra=70)  # 74 righe: 3 pagine A4
    r = export(client, pid, format="pdf")
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")
    assert re.search(r'filename="C-001_Gantt_\d{8}\.pdf"', r.headers["content-disposition"])
    pages = len(re.findall(rb"/Type /Page\b", r.content))
    assert pages == 3
    # A3: più righe per pagina
    r3 = export(client, pid, format="pdf", paper="A3", critical=False, links=False)
    assert len(re.findall(rb"/Type /Page\b", r3.content)) == 2


def test_xlsx_export_is_formatted_as_gantt(client, project):
    pid, fase, a, b, m = setup_project(client, project)
    r = export(client, pid, format="xlsx", scale="day")
    assert "spreadsheetml" in r.headers["content-type"]
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Gantt", "Dati"]
    ws = wb["Gantt"]
    assert ws["A1"].value == "C-001 – Commessa Alfa"
    assert ws.cell(row=5, column=1).value == "WBS" and ws.cell(row=5, column=2).value == "Nome attività"
    assert ws.freeze_panes == "I7"
    rows = {ws.cell(row=r_, column=2).value: r_ for r_ in range(7, 7 + 4)}
    ra = rows["Analisi requisiti"]
    assert ws.cell(row=ra, column=4).value == datetime(2026, 12, 7)  # data vera, formattata gg/mm/aaaa
    assert ws.cell(row=ra, column=4).number_format == "DD/MM/YYYY"
    assert ws.cell(row=ra, column=6).value == 0.5
    assert ws.cell(row=ra, column=7).value == "Mario Rossi"
    # colonne della scala: la prima è lunedì 7/12; A occupa 7, 9, 10 dicembre (8 festivo)
    first_tl = 9
    assert ws.cell(row=6, column=first_tl).value == "7"
    colors = [ws.cell(row=ra, column=first_tl + k).fill.fgColor.rgb for k in range(5)]
    assert all(col not in ("00000000", "000000") for col in colors[:4])  # la barra attraversa anche il festivo
    assert colors[4] in ("00000000", "000000")  # venerdì 11: fuori dalla barra
    # 50% di 3 giorni lavorativi = fino al 9/12 ore 12: 7 e 8 completati (scuro), 9 e 10 no
    assert colors[0] == colors[1] and colors[2] == colors[3] and colors[0] != colors[2]
    # giorno non lavorativo fuori dalle barre: grigio (riga della milestone, sabato 12/12)
    rmx = rows["Approvazione"]
    assert ws.cell(row=rmx, column=first_tl + 5).fill.fgColor.rgb.endswith("EEF0F3")
    # milestone ◆ nella colonna del suo giorno
    rm = rows["Approvazione"]
    assert any(ws.cell(row=rm, column=c).value == "◆" for c in range(first_tl, first_tl + 40))
    # attività al 100%: tutta la barra scura, anche l'ultimo giorno (finisce alle 17:00)
    client.patch(f"/api/tasks/{a}", json={"percent_complete": 100})
    ws2 = load_workbook(BytesIO(export(client, pid, format="xlsx", scale="day").content))["Gantt"]
    full = [ws2.cell(row=ra, column=first_tl + k).fill.fgColor.rgb for k in (0, 2, 3)]
    assert full[0] == full[1] == full[2]  # tutta scura (completata: non più critica, colore «completato»)
    assert full[0].endswith("163B8D")
    # riepilogo in grassetto
    assert ws.cell(row=rows["Ingegneria"], column=2).font.b
    # foglio dati con tabella e date-ora vere
    wd = wb["Dati"]
    assert wd.max_row == 5 and "Attivita" in wd.tables
    assert isinstance(wd.cell(row=3, column=5).value, datetime)
    assert ws.page_setup.orientation == "landscape"


def test_export_subset_and_baseline(client, project):
    pid, fase, a, b, m = setup_project(client, project)
    client.post(f"/api/projects/{pid}/baselines", json={"number": 0})
    client.patch(f"/api/tasks/{b}", json={"duration_minutes": 7 * D})
    r = export(client, pid, format="xlsx", baseline=0, task_ids=[b, m])
    ws = load_workbook(BytesIO(r.content))["Gantt"]
    assert ws.cell(row=5, column=9).value == "Inizio baseline"
    names = [ws.cell(row=r_, column=2).value for r_ in range(7, 9)]
    assert names == ["Progettazione esecutiva", "Approvazione"]
    assert ws.cell(row=7, column=11).value == "+2 g"
    assert ws.cell(row=9, column=2).value is None
    pdf = export(client, pid, format="pdf", baseline=0, task_ids=[b, m])
    assert pdf.content.startswith(b"%PDF")


def test_export_validation(client, project):
    pid = project["id"]
    assert client.post(f"/api/projects/{pid}/export", json={"format": "docx"}).status_code == 422
    assert client.post(f"/api/projects/{pid}/export", json={"format": "pdf", "baseline": 3}).status_code == 404
    assert client.post("/api/projects/999/export", json={"format": "pdf"}).status_code == 404
    # progetto vuoto: file valido comunque
    assert export(client, pid, format="pdf").content.startswith(b"%PDF")
    assert export(client, pid, format="xlsx").status_code == 200
