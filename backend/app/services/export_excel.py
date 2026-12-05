"""Esportazione Excel (.xlsx) del Gantt, già formattata.

Foglio «Gantt»: tabella attività a sinistra; a destra una colonna per periodo (giorno/settimana/mese) con le
barre disegnate colorando le celle. Colori: attività (colore del progetto), critiche (rosso, se richiesto),
riepiloghi (grigio scuro), parte completata più scura, milestone ◆, giorni non lavorativi grigi, baseline come
bordo inferiore grigio spesso, oggi come bordo rosso. Riquadri bloccati, stampa orizzontale adattata in larghezza.
Foglio «Dati»: tutti i valori come numeri/date veri, con filtri.
"""
from __future__ import annotations

from datetime import datetime, time
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .export_data import STATUS_IT, ExportData, choose_scale, fmt_date, fmt_num, periods

GREY_TXT = "6B7280"
HEADER_FILL = PatternFill("solid", fgColor="F3F4F7")
NONWORK_FILL = PatternFill("solid", fgColor="EEF0F3")
SUMMARY = "374151"
SUMMARY_DONE = "111827"
CRIT = "DC2626"
CRIT_DONE = "991B1B"
THIN = Side(style="thin", color="DFE2E7")
HAIR = Side(style="hair", color="E5E7EB")
BASE_SIDE = Side(style="thick", color="9CA3AF")
TODAY_SIDE = Side(style="mediumDashed", color="EF4444")


def _darken(hex_color: str, f: float = 0.6) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return f"{int(r * f):02X}{int(g * f):02X}{int(b * f):02X}"


def _fill(c: str) -> PatternFill:
    return PatternFill("solid", fgColor=c)


def build_xlsx(data: ExportData, *, scale: str = "auto", critical: bool = True) -> bytes:
    scale = choose_scale(data, scale)
    pers = periods(data, scale)
    p = data.project
    color = (p.color or "#2563eb").lstrip("#").upper()
    done_color = _darken(color)
    has_bl = data.baseline_label is not None

    wb = Workbook()
    ws = wb.active
    ws.title = "Gantt"
    ws.sheet_view.showGridLines = False

    # --------------------------------------------------------------- colonne tabella
    cols = [("WBS", 7), ("Nome attività", 42), ("Durata", 8), ("Inizio", 11), ("Fine", 11), ("% compl.", 8),
            ("Risorse", 22), ("Predecessori", 12)]
    if has_bl:
        cols += [("Inizio baseline", 11), ("Fine baseline", 11), ("Var. fine", 9)]
    n_left = len(cols)
    first_tl = n_left + 1
    tl_width = {"day": 3.2, "week": 5.2, "month": 5.5}[scale]

    # --------------------------------------------------------------- intestazione
    ws["A1"] = f"{p.code} – {p.name}"
    ws["A1"].font = Font(bold=True, size=14)
    info = [f"Inizio {fmt_date(p.scheduled_start or p.planned_start)}", f"Fine calcolata {fmt_date(p.scheduled_finish)}"]
    if p.planned_finish:
        info.append(f"Consegna {fmt_date(p.planned_finish)}")
    info.append(f"Avanzamento {fmt_num(p.percent_complete, 0)}%")
    if p.client:
        info.insert(0, f"Cliente: {p.client}")
    if data.baseline_label:
        info.append(f"Confronto con {data.baseline_label}")
    info.append(f"Esportato il {data.generated.strftime('%d/%m/%Y %H:%M')}")
    ws["A2"] = " · ".join(info)
    ws["A2"].font = Font(size=9, color=GREY_TXT)

    legend = [("Attività", color), ("Completato", done_color), ("Riepilogo", SUMMARY)]
    if critical:
        legend.append(("Critica", CRIT))
    legend.append(("Non lavorativo", "EEF0F3"))
    c = 1
    for label, col in legend:
        ws.cell(row=3, column=c).fill = _fill(col)
        ws.cell(row=3, column=c + 1, value=label).font = Font(size=8, color=GREY_TXT)
        c += 2
    ws.cell(row=3, column=c, value="◆ milestone").font = Font(size=8, color=GREY_TXT)
    if has_bl:
        ws.cell(row=3, column=c + 2, value="bordo grigio = baseline").font = Font(size=8, color=GREY_TXT)

    h1, h2 = 5, 6
    first = 7
    for i, (label, width) in enumerate(cols, start=1):
        ws.merge_cells(start_row=h1, start_column=i, end_row=h2, end_column=i)
        cell = ws.cell(row=h1, column=i, value=label)
        cell.font = Font(bold=True, size=9)
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(vertical="center", horizontal="center" if i > 2 else "left", wrap_text=True)
        cell.border = Border(bottom=THIN, right=THIN, top=THIN)
        ws.cell(row=h2, column=i).border = Border(bottom=THIN, right=THIN)
        ws.column_dimensions[get_column_letter(i)].width = width

    # intestazione periodi: riga superiore raggruppata (mese/anno), inferiore con l'etichetta del periodo
    group_start = first_tl
    for j, per in enumerate(pers):
        col = first_tl + j
        ws.column_dimensions[get_column_letter(col)].width = tl_width
        cell = ws.cell(row=h2, column=col, value=per.label)
        cell.font = Font(size=7, color="374151")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.fill = NONWORK_FILL if scale == "day" and data.nonworking(per.start) else HEADER_FILL
        cell.border = Border(bottom=THIN, left=HAIR)
        last = j == len(pers) - 1 or pers[j + 1].top != per.top
        if last:
            ws.merge_cells(start_row=h1, start_column=group_start, end_row=h1, end_column=col)
            top = ws.cell(row=h1, column=group_start, value=per.top.capitalize())
            top.font = Font(bold=True, size=8)
            top.alignment = Alignment(horizontal="left", vertical="center")
            for cc in range(group_start, col + 1):
                ws.cell(row=h1, column=cc).fill = HEADER_FILL
                ws.cell(row=h1, column=cc).border = Border(top=THIN, bottom=THIN, left=THIN if cc == group_start else None)
            group_start = col + 1
    ws.row_dimensions[h1].height = 16
    ws.row_dimensions[h2].height = 15

    today = datetime.now().date()
    today_col = next((first_tl + j for j, per in enumerate(pers) if per.start <= today <= per.end), None)

    # --------------------------------------------------------------- righe
    for i, r in enumerate(data.rows):
        row = first + i
        ws.row_dimensions[row].height = 17
        bold = r.kind == "summary"
        values = [r.wbs, r.name, r.duration, r.start.date(), r.finish.date(), r.percent / 100.0, r.resources, r.predecessors]
        if has_bl:
            values += [r.baseline_start.date() if r.baseline_start else None,
                       r.baseline_finish.date() if r.baseline_finish else None, r.finish_variance]
        for k, v in enumerate(values, start=1):
            cell = ws.cell(row=row, column=k, value=v)
            cell.font = Font(size=9, bold=bold, color=CRIT if (critical and r.critical and k == 2 and not bold) else None)
            cell.border = Border(bottom=HAIR, right=HAIR)
            cell.alignment = Alignment(vertical="center")
        ws.cell(row=row, column=2).alignment = Alignment(vertical="center", indent=min(r.level * 2, 15))
        for k in (4, 5) + ((9, 10) if has_bl else ()):
            ws.cell(row=row, column=k).number_format = "DD/MM/YYYY"
            ws.cell(row=row, column=k).alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(row=row, column=6).number_format = "0%"
        ws.cell(row=row, column=3).alignment = Alignment(horizontal="right", vertical="center")

        # barra
        if r.kind == "summary":
            fill_c, done_c = SUMMARY, SUMMARY_DONE
        elif critical and r.critical:
            fill_c, done_c = CRIT, CRIT_DONE
        else:
            fill_c, done_c = color, done_color
        for j, per in enumerate(pers):
            col = first_tl + j
            cell = ws.cell(row=row, column=col)
            p_start = datetime.combine(per.start, time())
            p_end = datetime.combine(per.end, time(23, 59))
            border = {"bottom": HAIR}
            if r.kind == "milestone":
                if p_start <= r.start <= p_end:
                    cell.value = "◆"
                    cell.font = Font(size=10, bold=True, color=CRIT if (critical and r.critical) else "111827")
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                elif scale == "day" and data.nonworking(per.start):
                    cell.fill = NONWORK_FILL
            elif r.start <= p_end and r.finish >= p_start and not (r.finish == p_start):
                # completato se la parte di barra che cade nel periodo termina entro il punto di avanzamento
                done = r.progress_at is not None and min(p_end, r.finish) <= r.progress_at
                cell.fill = _fill(done_c if done else fill_c)
            elif scale == "day" and data.nonworking(per.start):
                cell.fill = NONWORK_FILL
            if r.baseline_start and r.baseline_finish:
                bs, bf = r.baseline_start, r.baseline_finish
                if bs <= p_end and bf >= p_start:
                    border["bottom"] = BASE_SIDE
            if col == today_col:
                border["left"] = TODAY_SIDE
            cell.border = Border(**border)

    # nome lungo: il testo può proseguire sulle celle vuote a destra solo se non avvolto
    last_row = first + max(len(data.rows), 1) - 1
    ws.freeze_panes = ws.cell(row=first, column=first_tl)

    # --------------------------------------------------------------- stampa
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3 if len(pers) > 60 else ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_title_rows = f"{h1}:{h2}"
    ws.print_area = f"A1:{get_column_letter(first_tl + len(pers) - 1)}{last_row}"
    ws.page_margins.left = ws.page_margins.right = 0.4
    ws.oddFooter.center.text = "Pagina &P di &N"
    ws.oddFooter.right.text = f"{p.code} – esportato il {data.generated.strftime('%d/%m/%Y')}"

    # --------------------------------------------------------------- foglio dati
    wd = wb.create_sheet("Dati")
    heads = ["WBS", "Livello", "Nome", "Tipo", "Inizio", "Fine", "Durata", "% completamento", "Stato", "Critica",
             "Margine totale", "Risorse", "Predecessori"]
    if has_bl:
        heads += ["Inizio baseline", "Fine baseline", "Variazione fine"]
    wd.append(heads)
    kinds = {"task": "Attività", "summary": "Riepilogo", "milestone": "Milestone"}
    for r in data.rows:
        line = [r.wbs, r.level + 1, r.name, kinds.get(r.kind, r.kind), r.start, r.finish, r.duration, r.percent / 100.0,
                STATUS_IT.get(r.status, r.status), "Sì" if r.critical else "No", r.total_float, r.resources, r.predecessors]
        if has_bl:
            line += [r.baseline_start, r.baseline_finish, r.finish_variance]
        wd.append(line)
    for row in wd.iter_rows(min_row=2):
        for cell in row:
            if isinstance(cell.value, datetime):
                cell.number_format = "DD/MM/YYYY HH:MM"
        row[7].number_format = "0%"
    widths = [8, 7, 45, 11, 16, 16, 9, 14, 13, 8, 13, 28, 16, 16, 16, 14]
    for i, w in enumerate(widths[: len(heads)], start=1):
        wd.column_dimensions[get_column_letter(i)].width = w
    if data.rows:
        ref = f"A1:{get_column_letter(len(heads))}{len(data.rows) + 1}"
        t = Table(displayName="Attivita", ref=ref)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
        wd.add_table(t)
    wd.freeze_panes = "D2"

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
