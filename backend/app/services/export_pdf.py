"""Esportazione PDF del Gantt, pensata per la stampa e la lettura.

- Pagine orizzontali A4 o A3; tutta la durata del progetto sta nella larghezza della pagina, le righe proseguono
  sulle pagine successive con intestazioni ripetute.
- Tabella (WBS, nome con rientro, durata, inizio, fine, %) e diagramma vettoriale: barre con avanzamento,
  riepiloghi, milestone, collegamenti (quando entrambe le attività sono nella stessa pagina), giorni non
  lavorativi, oggi, consegna, baseline facoltativa, percorso critico facoltativo, risorse accanto alle barre.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from io import BytesIO

from reportlab.lib.colors import Color, HexColor
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from .export_data import MESI, MESI_BREVI, ExportData, fmt_date, fmt_num

FONT = "Helvetica"
BOLD = "Helvetica-Bold"
TEXT = HexColor("#1F2430")
MUTED = HexColor("#6B7280")
GRID = HexColor("#E5E7EB")
HEAD_BG = HexColor("#F3F4F7")
ZEBRA = HexColor("#FAFBFC")
NONWORK = HexColor("#EEF0F3")
SUMMARY = HexColor("#1F2937")
CRIT = HexColor("#DC2626")
CRIT_DONE = HexColor("#991B1B")
LINK = HexColor("#64748B")
BASE = HexColor("#9CA3AF")
TODAY = HexColor("#EF4444")
DEADLINE = HexColor("#7C3AED")

M = 26  # margine
HEADER_H = 50
FOOTER_H = 16
TH = 26  # altezza intestazione tabella/timeline
RH = 13  # altezza riga


def _darken(c: Color, f: float = 0.62) -> Color:
    return Color(c.red * f, c.green * f, c.blue * f)


def _fit(text: str, font: str, size: float, width: float) -> str:
    if stringWidth(text, font, size) <= width:
        return text
    ell = "…"
    while text and stringWidth(text + ell, font, size) > width:
        text = text[:-1]
    return text + ell if text else ""


class _Pdf:
    def __init__(self, data: ExportData, paper: str, critical: bool, show_links: bool) -> None:
        self.d = data
        self.size = landscape(A3 if paper == "A3" else A4)
        self.W, self.H = self.size
        self.critical = critical
        self.show_links = show_links
        self.color = HexColor(data.project.color or "#2563eb")
        self.done = _darken(self.color)
        big = paper == "A3"
        self.cols = [("WBS", 36), ("Nome attività", 230 if big else 150), ("Durata", 38), ("Inizio", 46), ("Fine", 46), ("%", 26)]
        self.table_w = sum(w for _, w in self.cols)
        self.x_tl = M + self.table_w + 6
        self.tl_w = self.W - M - self.x_tl
        self.days = (data.end - data.start).days + 1
        self.ppd = self.tl_w / self.days
        self.body_top = self.H - M - HEADER_H - TH
        self.rows_per_page = max(1, int((self.body_top - M - FOOTER_H) // RH))

    # ------------------------------------------------------------------ coordinate
    def x(self, t: datetime) -> float:
        return self.x_tl + self.d.day_pos(t) * self.ppd

    def xd(self, d: date) -> float:
        return self.x_tl + (d - self.d.start).days * self.ppd

    def row_y(self, i: int) -> float:
        """Linea centrale della riga i della pagina."""
        return self.body_top - i * RH - RH / 2

    # ------------------------------------------------------------------ disegno
    def render(self) -> bytes:
        buf = BytesIO()
        c = Canvas(buf, pagesize=self.size)
        p = self.d.project
        c.setTitle(f"{p.code} – {p.name}")
        c.setAuthor("Planner")
        rows = self.d.rows
        pages = [rows[i: i + self.rows_per_page] for i in range(0, len(rows), self.rows_per_page)] or [[]]
        for n, chunk in enumerate(pages, start=1):
            self.page(c, chunk, n, len(pages))
            c.showPage()
        c.save()
        return buf.getvalue()

    def page(self, c: Canvas, rows, n: int, total: int) -> None:
        self.header(c)
        self.table_header(c)
        self.timeline_header(c)
        bottom = self.body_top - len(rows) * RH
        # sfondi: righe alternate, giorni non lavorativi, griglia
        for i in range(len(rows)):
            if i % 2:
                c.setFillColor(ZEBRA)
                c.rect(M, self.body_top - (i + 1) * RH, self.W - 2 * M, RH, stroke=0, fill=1)
        if self.ppd >= 2.5:
            c.setFillColor(NONWORK)
            d = self.d.start
            while d <= self.d.end:
                if self.d.nonworking(d):
                    c.rect(self.xd(d), bottom, self.ppd, self.body_top - bottom, stroke=0, fill=1)
                d += timedelta(days=1)
        c.setStrokeColor(GRID)
        c.setLineWidth(0.4)
        for xg, _ in self.bottom_units():
            c.line(xg, bottom, xg, self.body_top)
        c.line(self.x_tl, bottom, self.x_tl, self.body_top + TH)
        # oggi e consegna
        today = datetime.now()
        if self.d.start <= today.date() <= self.d.end:
            c.setStrokeColor(TODAY)
            c.setDash(2, 2)
            c.setLineWidth(0.8)
            xt = self.x(today)
            c.line(xt, bottom, xt, self.body_top)
            c.setDash()
        p = self.d.project
        if p.planned_finish and self.d.start <= p.planned_finish <= self.d.end:
            c.setStrokeColor(DEADLINE)
            c.setLineWidth(1.2)
            xdl = self.xd(p.planned_finish + timedelta(days=1))
            c.line(xdl, bottom, xdl, self.body_top)
        # contenuto
        index = {r.id: i for i, r in enumerate(rows)}
        for i, r in enumerate(rows):
            self.table_row(c, i, r)
        if self.show_links:
            self.links(c, rows, index)
        for i, r in enumerate(rows):
            self.bar(c, i, r)
        # bordo inferiore e piè di pagina
        c.setStrokeColor(GRID)
        c.line(M, bottom, self.W - M, bottom)
        c.setFont(FONT, 7)
        c.setFillColor(MUTED)
        c.drawString(M, M, f"{p.code} – {p.name}   ·   esportato il {self.d.generated.strftime('%d/%m/%Y %H:%M')}")
        c.drawRightString(self.W - M, M, f"Pagina {n} di {total}")
        if not rows:
            c.setFont(FONT, 10)
            c.drawString(M, self.body_top - 30, "Nessuna attività da esportare.")

    def header(self, c: Canvas) -> None:
        p = self.d.project
        top = self.H - M
        c.setFillColor(TEXT)
        c.setFont(BOLD, 14)
        c.drawString(M, top - 14, _fit(f"{p.code} – {p.name}", BOLD, 14, self.W - 2 * M - 200))
        info = []
        if p.client:
            info.append(f"Cliente: {p.client}")
        info += [f"Inizio {fmt_date(p.scheduled_start or p.planned_start)}", f"Fine calcolata {fmt_date(p.scheduled_finish)}"]
        if p.planned_finish:
            info.append(f"Consegna {fmt_date(p.planned_finish)}")
        info.append(f"Avanzamento {fmt_num(p.percent_complete, 0)}%")
        if self.d.baseline_label:
            info.append(f"Confronto: {self.d.baseline_label}")
        c.setFont(FONT, 8)
        c.setFillColor(MUTED)
        c.drawString(M, top - 28, _fit("   ·   ".join(info), FONT, 8, self.W - 2 * M))
        # legenda
        x = M
        y = top - 42
        items = [("bar", self.color, "Attività"), ("bar", self.done, "Completato"), ("sum", SUMMARY, "Riepilogo")]
        if self.critical:
            items.append(("bar", CRIT, "Critica"))
        items.append(("ms", TEXT, "Milestone"))
        if self.d.baseline_label:
            items.append(("base", BASE, "Baseline"))
        if self.d.start <= datetime.now().date() <= self.d.end:
            items.append(("line", TODAY, "Oggi"))
        if p.planned_finish:
            items.append(("line", DEADLINE, "Consegna"))
        c.setFont(FONT, 7)
        for kind, col, label in items:
            c.setFillColor(col)
            c.setStrokeColor(col)
            if kind == "bar":
                c.roundRect(x, y, 14, 6, 1.5, stroke=0, fill=1)
            elif kind == "sum":
                c.rect(x, y + 1.5, 14, 3, stroke=0, fill=1)
            elif kind == "base":
                c.rect(x, y + 2, 14, 2.5, stroke=0, fill=1)
            elif kind == "ms":
                self.diamond(c, x + 5, y + 3, 3.5, col)
            else:
                c.setLineWidth(1)
                c.line(x + 7, y - 1, x + 7, y + 7)
            c.setFillColor(MUTED)
            c.drawString(x + 18, y + 0.5, label)
            x += 26 + stringWidth(label, FONT, 7)

    def table_header(self, c: Canvas) -> None:
        y = self.body_top
        c.setFillColor(HEAD_BG)
        c.rect(M, y, self.W - 2 * M, TH, stroke=0, fill=1)
        c.setFillColor(TEXT)
        c.setFont(BOLD, 7.5)
        x = M
        for label, w in self.cols:
            if label in ("Durata", "%"):
                c.drawRightString(x + w - 3, y + 9, label)
            else:
                c.drawString(x + 3, y + 9, label)
            x += w
        c.setStrokeColor(GRID)
        c.line(M, y, self.W - M, y)

    def bottom_units(self) -> list[tuple[float, str]]:
        """Suddivisione inferiore della scala: giorni, settimane, mesi o trimestri secondo lo spazio."""
        out: list[tuple[float, str]] = []
        d0, d1 = self.d.start, self.d.end
        if self.ppd >= 11:
            d = d0
            while d <= d1:
                out.append((self.xd(d), str(d.day)))
                d += timedelta(days=1)
        elif self.ppd * 7 >= 26:
            d = d0 - timedelta(days=d0.weekday())
            while d <= d1:
                out.append((self.xd(max(d, d0)), f"{d.day:02d}/{d.month:02d}"))
                d += timedelta(days=7)
        elif self.ppd * 30 >= 16:
            d = d0.replace(day=1)
            while d <= d1:
                out.append((self.xd(max(d, d0)), MESI_BREVI[d.month - 1]))
                d = (d + timedelta(days=32)).replace(day=1)
        else:
            d = d0.replace(day=1, month=((d0.month - 1) // 3) * 3 + 1)
            while d <= d1:
                out.append((self.xd(max(d, d0)), f"T{(d.month - 1) // 3 + 1}"))
                m = d.month + 3
                d = date(d.year + (m - 1) // 12, (m - 1) % 12 + 1, 1)
        return out

    def timeline_header(self, c: Canvas) -> None:
        y = self.body_top
        units = self.bottom_units()
        monthly = self.ppd * 30 >= 16 and self.ppd < 11 and self.ppd * 7 < 26
        # riga superiore: mesi (o anni se la riga inferiore è già per mese/trimestre)
        c.setFont(BOLD, 7.5)
        c.setFillColor(TEXT)
        c.setStrokeColor(GRID)
        d = self.d.start
        while d <= self.d.end:
            if monthly or self.ppd * 30 < 16:
                nxt = date(d.year + 1, 1, 1)
                label = str(d.year)
            else:
                nxt = (d.replace(day=1) + timedelta(days=32)).replace(day=1)
                label = f"{MESI[d.month - 1]} {d.year}"
            x0 = self.xd(d)
            x1 = self.xd(min(nxt, self.d.end + timedelta(days=1)))
            c.line(x0, y + TH / 2, x0, y + TH)
            c.drawString(x0 + 2, y + TH / 2 + 4, _fit(label.capitalize(), BOLD, 7.5, max(0, x1 - x0 - 4)))
            d = nxt
        c.line(self.x_tl, y + TH / 2, self.W - M, y + TH / 2)
        # riga inferiore
        c.setFont(FONT, 6.5)
        c.setFillColor(MUTED)
        for k, (xu, label) in enumerate(units):
            nx = units[k + 1][0] if k + 1 < len(units) else self.W - M
            if nx - xu >= stringWidth(label, FONT, 6.5) + 2:
                c.drawCentredString((xu + nx) / 2, y + 4, label)
            c.setStrokeColor(GRID)
            c.line(xu, y, xu, y + TH / 2)

    def table_row(self, c: Canvas, i: int, r) -> None:
        y = self.row_y(i) - 2.6
        bold = r.kind == "summary"
        font = BOLD if bold else FONT
        x = M
        crit = self.critical and r.critical and not bold
        for (label, w), val in zip(self.cols, [r.wbs, r.name, r.duration, fmt_date(r.start), fmt_date(r.finish),
                                               f"{fmt_num(r.percent, 0)}%"]):
            c.setFont(font, 7.5)
            c.setFillColor(CRIT if (crit and label == "Nome attività") else TEXT)
            if label == "Nome attività":
                indent = min(r.level * 8, 60)
                c.drawString(x + 3 + indent, y, _fit(val, font, 7.5, w - 6 - indent))
            elif label in ("Durata", "%"):
                c.drawRightString(x + w - 3, y, val)
            else:
                c.drawString(x + 3, y, _fit(val, font, 7.5, w - 5))
            x += w

    def diamond(self, c: Canvas, cx: float, cy: float, s: float, col) -> None:
        c.setFillColor(col)
        p = c.beginPath()
        p.moveTo(cx, cy + s)
        p.lineTo(cx + s, cy)
        p.lineTo(cx, cy - s)
        p.lineTo(cx - s, cy)
        p.close()
        c.drawPath(p, stroke=0, fill=1)

    def bar(self, c: Canvas, i: int, r) -> None:
        cy = self.row_y(i) + (1.2 if r.baseline_start else 0)
        x1 = self.x(r.start)
        x2 = max(self.x(r.finish), x1 + 1)
        label_x = x2 + 4
        if r.baseline_start and r.baseline_finish:
            c.setFillColor(BASE)
            bx1, bx2 = self.x(r.baseline_start), self.x(r.baseline_finish)
            if r.kind == "milestone":
                self.diamond(c, bx1, cy - 5.2, 2.2, BASE)
            else:
                c.rect(bx1, cy - 6.2, max(1, bx2 - bx1), 2.2, stroke=0, fill=1)
        if r.kind == "milestone":
            col = CRIT if (self.critical and r.critical) else TEXT
            self.diamond(c, x1, cy, 4.2, col)
            label_x = x1 + 7
            label = fmt_date(r.start)[:5]
        elif r.kind == "summary":
            c.setFillColor(SUMMARY)
            c.rect(x1, cy - 1, x2 - x1, 3.5, stroke=0, fill=1)
            for xe, sgn in ((x1, 1), (x2, -1)):
                p = c.beginPath()
                p.moveTo(xe, cy + 2.5)
                p.lineTo(xe + sgn * 3.5, cy + 2.5)
                p.lineTo(xe, cy - 3.5)
                p.close()
                c.drawPath(p, stroke=0, fill=1)
            if r.progress_at is not None:
                c.setFillColor(HexColor("#6EE7B7"))
                c.rect(x1, cy + 0.8, max(1, min(x2, self.x(r.progress_at)) - x1), 1.7, stroke=0, fill=1)
            label = ""
        else:
            crit = self.critical and r.critical
            base_col = CRIT if crit else self.color
            done_col = CRIT_DONE if crit else self.done
            c.setFillColor(base_col)
            c.roundRect(x1, cy - 3.5, x2 - x1, 7, 1.2, stroke=0, fill=1)
            if r.progress_at is not None:
                c.setFillColor(done_col)
                c.roundRect(x1, cy - 3.5, max(1, min(x2, self.x(r.progress_at)) - x1), 7, 1.2, stroke=0, fill=1)
            label = r.resources
        if label:
            c.setFont(FONT, 6.3)
            c.setFillColor(MUTED)
            room = self.W - M - label_x
            if room > 20:
                c.drawString(label_x, cy - 2.2, _fit(label, FONT, 6.3, room))

    def links(self, c: Canvas, rows, index) -> None:
        by_id = {r.id: r for r in rows}
        c.setStrokeColor(LINK)
        c.setFillColor(LINK)
        c.setLineWidth(0.5)
        for pred, succ, kind in self.d.links:
            if pred not in index or succ not in index:
                continue
            a, b = by_id[pred], by_id[succ]
            ya, yb = self.row_y(index[pred]), self.row_y(index[succ])
            ff = kind in ("FS", "FF")
            ts = kind in ("FS", "SS")
            ms_a = 4.2 if a.kind == "milestone" else 0
            ms_b = 4.2 if b.kind == "milestone" else 0
            xa = (self.x(a.finish) + ms_a) if ff else (self.x(a.start) - ms_a)
            xb = (self.x(b.start) - ms_b) if ts else (self.x(b.finish) + ms_b)
            g = 4
            ymid = yb + (RH / 2 if yb < ya else -RH / 2)
            if ff and ts:
                pts = [(xa, ya), (xa + g, ya), (xa + g, yb), (xb, yb)] if xb - xa >= 2 * g else \
                      [(xa, ya), (xa + g, ya), (xa + g, ymid), (xb - g, ymid), (xb - g, yb), (xb, yb)]
            elif not ff and ts:
                xm = min(xa, xb) - g
                pts = [(xa, ya), (xm, ya), (xm, yb), (xb, yb)]
            elif ff and not ts:
                xm = max(xa, xb) + g
                pts = [(xa, ya), (xm, ya), (xm, yb), (xb, yb)]
            else:
                pts = [(xa, ya), (xa - g, ya), (xa - g, yb), (xb, yb)] if xa - g >= xb + g else \
                      [(xa, ya), (xa - g, ya), (xa - g, ymid), (xb + g, ymid), (xb + g, yb), (xb, yb)]
            p = c.beginPath()
            p.moveTo(*pts[0])
            for pt in pts[1:]:
                p.lineTo(*pt)
            c.drawPath(p, stroke=1, fill=0)
            # punta della freccia
            (px, py), (qx, qy) = pts[-2], pts[-1]
            sgn = 1 if qx >= px else -1
            h = c.beginPath()
            h.moveTo(qx, qy)
            h.lineTo(qx - sgn * 3, qy + 1.6)
            h.lineTo(qx - sgn * 3, qy - 1.6)
            h.close()
            c.drawPath(h, stroke=0, fill=1)


def build_pdf(data: ExportData, *, paper: str = "A4", critical: bool = True, links: bool = True) -> bytes:
    return _Pdf(data, paper, critical, links).render()

