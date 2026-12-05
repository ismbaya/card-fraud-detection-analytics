"""
excel_dashboard.py - build a formula-driven Excel dashboard with openpyxl.

The workbook has four parts:
  Dashboard  title, drop-down filters, KPI tiles and native Excel charts
  Calc       summary tables built with COUNTIFS / AVERAGEIFS / SUMIFS that read
             the filters, so every tile and chart updates when a filter changes
  Data       the clean records as an Excel table
  Notes      indicator definitions, data source and cleaning notes

Nothing on the Dashboard or Calc sheets is a pasted number: all values are formulas.
"""
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, DoughnutChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

FONT = "Arial"
NAVY = "1F3A5F"
TEAL = "1F6E8C"
LIGHT = "EAF2F6"
PALETTE = ["1F6E8C", "E07A2E", "2E8B57", "8E5EA2", "C0392B", "7F8C8D", "16A085", "D4AC0D"]
thin = Side(style="thin", color="C9D6DF")


def _f(size=10, bold=False, color="222222"):
    return Font(name=FONT, size=size, bold=bold, color=color)


class Dashboard:
    def __init__(self, title, subtitle, df, filters, data_sheet="Data"):
        self.wb = Workbook()
        try:  # default (Normal) font for every cell, including the large data sheet
            normal = [st for st in self.wb._named_styles if st.name == "Normal"][0]
            normal.font = Font(name=FONT, size=10)
            self.wb._fonts[0] = Font(name=FONT, size=10)
        except Exception:
            pass
        self.dash = self.wb.active
        self.dash.title = "Dashboard"
        self.calc = self.wb.create_sheet("Calc")
        self.data = self.wb.create_sheet(data_sheet)
        self.notes = self.wb.create_sheet("Notes")
        self.df = df
        self.n = len(df) + 1
        self.dname = data_sheet
        self.cols = {c: get_column_letter(i + 1) for i, c in enumerate(df.columns)}
        self.calc_row = 1
        self.chart_slot = 0
        self._write_data()
        self._header(title, subtitle)
        self._filters(filters)

    # ------------------------------------------------------------ data
    def _write_data(self):
        ws = self.data
        ws.append(list(self.df.columns))
        for row in self.df.itertuples(index=False):
            ws.append([None if (isinstance(v, float) and v != v) else
                       (v.item() if hasattr(v, "item") else v) for v in row])
        ref = f"A1:{get_column_letter(len(self.df.columns))}{self.n}"
        t = Table(displayName="tbl_" + self.dname.replace(" ", "_"), ref=ref)
        t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
        ws.add_table(t)
        for i, c in enumerate(self.df.columns, 1):
            ws.column_dimensions[get_column_letter(i)].width = max(12, min(32, len(c) + 4))
            ws.cell(1, i).font = _f(10, True, "FFFFFF")
        ws.freeze_panes = "A2"

    def rng(self, col):
        c = self.cols[col]
        return f"{self.dname}!${c}$2:${c}${self.n}"

    # ------------------------------------------------------------ header + filters
    def _header(self, title, subtitle):
        ws = self.dash
        ws.sheet_view.showGridLines = False
        for i in range(1, 21):
            ws.column_dimensions[get_column_letter(i)].width = 11
        ws.column_dimensions["A"].width = 2
        ws.merge_cells("B1:T1")
        ws["B1"] = title
        ws["B1"].font = _f(18, True, "FFFFFF")
        ws["B1"].fill = PatternFill("solid", fgColor=NAVY)
        ws["B1"].alignment = Alignment(vertical="center", indent=1)
        ws.row_dimensions[1].height = 34
        ws.merge_cells("B2:T2")
        ws["B2"] = subtitle
        ws["B2"].font = _f(10, False, "555555")
        ws["B2"].alignment = Alignment(indent=1)

    def _filters(self, filters):
        ws = self.dash
        self.filter_cells = []
        lists = self.wb.create_sheet("Lists")
        col = 2
        for k, (label, column) in enumerate(filters):
            ws.cell(4, col, label).font = _f(9, True, "555555")
            cell = ws.cell(5, col, "All")
            ws.merge_cells(start_row=5, start_column=col, end_row=5, end_column=col + 2)
            cell.font = _f(11, True, TEAL)
            cell.fill = PatternFill("solid", fgColor="FFF8E1")
            cell.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            values = ["All"] + sorted(str(v) for v in self.df[column].dropna().unique())
            for r, v in enumerate(values, 1):
                lists.cell(r, k + 1, v)
            lc = get_column_letter(k + 1)
            dv = DataValidation(type="list", formula1=f"=Lists!${lc}$1:${lc}${len(values)}", allow_blank=False)
            ws.add_data_validation(dv)
            dv.add(cell)
            self.filter_cells.append((f"Dashboard!${get_column_letter(col)}$5", column))
            col += 4
        ws.cell(4, col, "Pick a value from the yellow drop-downs; tiles and charts recalculate.").font = _f(9, False, "888888")
        lists.sheet_state = "hidden"

    def crit(self):
        """Filter criteria pairs for COUNTIFS-style functions."""
        parts = []
        for cell, column in self.filter_cells:
            parts.append(f'{self.rng(column)},IF({cell}="All","*",{cell})')
        return ",".join(parts)

    # ------------------------------------------------------------ formulas
    def count(self, extra=""):
        c = self.crit()
        args = ",".join(x for x in [c, extra] if x)
        if not args:
            return f"ROWS({self.rng(self.df.columns[0])})"
        return f"COUNTIFS({args})"

    def metric(self, kind, column=None, extra="", value="Yes", column2=None):
        c = ",".join(x for x in [self.crit(), extra] if x)
        if kind == "count":
            return self.count(extra)
        if kind == "sum":
            return f"SUMIFS({self.rng(column)},{c})"
        if kind == "avg":
            return f'IFERROR(AVERAGEIFS({self.rng(column)},{c}),"")'
        if kind == "pct":       # share of records where column = value
            return f'IFERROR(COUNTIFS({c},{self.rng(column)},"{value}")/{self.count(extra)},"")'
        if kind == "ratio":     # sum(column) / sum(column2)
            return f'IFERROR(SUMIFS({self.rng(column)},{c})/SUMIFS({self.rng(column2)},{c}),"")'
        if kind == "pct_change":  # avg(column2) vs avg(column)
            return (f'IFERROR(AVERAGEIFS({self.rng(column2)},{c})/AVERAGEIFS({self.rng(column)},{c})-1,"")')
        raise ValueError(kind)

    # ------------------------------------------------------------ KPI tiles
    def kpis(self, tiles, row=7):
        ws = self.dash
        col = 2
        width = 3 if len(tiles) <= 6 else 2
        for label, formula, fmt in tiles:
            ws.merge_cells(start_row=row, start_column=col, end_row=row, end_column=col + width - 1)
            ws.merge_cells(start_row=row + 1, start_column=col, end_row=row + 2, end_column=col + width - 1)
            top = ws.cell(row, col, label)
            top.font = _f(9, True, "FFFFFF")
            top.fill = PatternFill("solid", fgColor=TEAL)
            top.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            v = ws.cell(row + 1, col, "=" + formula)
            v.font = _f(20, True, NAVY)
            v.fill = PatternFill("solid", fgColor=LIGHT)
            v.alignment = Alignment(horizontal="center", vertical="center")
            v.number_format = fmt
            for r in range(row, row + 3):
                for cc in range(col, col + width):
                    ws.cell(r, cc).border = Border(top=thin, bottom=thin, left=thin, right=thin)
                    if r > row:
                        ws.cell(r, cc).fill = PatternFill("solid", fgColor=LIGHT)
            col += width + 0
        ws.row_dimensions[row].height = 28
        ws.row_dimensions[row + 1].height = 22
        ws.row_dimensions[row + 2].height = 22

    # ------------------------------------------------------------ summary + chart
    def summary(self, title, by, categories, metrics, chart="bar", chart_title=None,
                y_title=None, fmt_chart=None, horizontal=False, by_is_number=False):
        """metrics: list of (header, kind, column, value_or_None, column2_or_None, number_format)"""
        ws = self.calc
        r0 = self.calc_row
        ws.cell(r0, 1, title).font = _f(11, True, NAVY)
        ws.cell(r0 + 1, 1, by).font = _f(10, True, "FFFFFF")
        ws.cell(r0 + 1, 1).fill = PatternFill("solid", fgColor=TEAL)
        for j, m in enumerate(metrics, 2):
            h = ws.cell(r0 + 1, j, m[0])
            h.font = _f(10, True, "FFFFFF")
            h.fill = PatternFill("solid", fgColor=TEAL)
            h.alignment = Alignment(wrap_text=True)
        for i, cat in enumerate(categories):
            r = r0 + 2 + i
            ws.cell(r, 1, cat).font = _f(10)
            q = f"$A${r}" if by_is_number else f"$A${r}"
            extra = f"{self.rng(by)},{q}"
            for j, (h, kind, col, val, col2, fmt) in enumerate(metrics, 2):
                c = ws.cell(r, j, "=" + self.metric(kind, col, extra, val or "Yes", col2))
                c.number_format = fmt
                c.font = _f(10)
        last = r0 + 1 + len(categories)
        ws.column_dimensions["A"].width = 30
        for j in range(2, 2 + len(metrics)):
            ws.column_dimensions[get_column_letter(j)].width = 18
        self.calc_row = last + 3
        if chart:
            self._chart(chart, r0, last, len(metrics), chart_title or title, y_title, fmt_chart, horizontal)
        return r0, last

    def _chart(self, kind, r0, last, nmet, title, y_title, fmt, horizontal):
        if kind in ("pie", "doughnut"):
            ch = PieChart() if kind == "pie" else DoughnutChart()
            data = Reference(self.calc, min_col=2, min_row=r0 + 1, max_row=last)
            ch.add_data(data, titles_from_data=True)
            ch.set_categories(Reference(self.calc, min_col=1, min_row=r0 + 2, max_row=last))
            ch.dataLabels = DataLabelList()
            ch.dataLabels.showPercent = True
            from openpyxl.chart.series import DataPoint
            for i in range(last - r0 - 1):
                pt = DataPoint(idx=i)
                pt.graphicalProperties.solidFill = PALETTE[i % len(PALETTE)]
                ch.series[0].dPt.append(pt)
        else:
            ch = LineChart() if kind == "line" else BarChart()
            if kind != "line":
                ch.type = "bar" if horizontal else "col"
                ch.gapWidth = 60
            data = Reference(self.calc, min_col=2, max_col=1 + nmet, min_row=r0 + 1, max_row=last)
            ch.add_data(data, titles_from_data=True)
            ch.set_categories(Reference(self.calc, min_col=1, min_row=r0 + 2, max_row=last))
            for i, s in enumerate(ch.series):
                if kind == "line":
                    s.graphicalProperties.line.solidFill = PALETTE[i % len(PALETTE)]
                    s.graphicalProperties.line.width = 28000
                    s.smooth = False
                else:
                    s.graphicalProperties.solidFill = PALETTE[i % len(PALETTE)]
                    s.graphicalProperties.line.solidFill = PALETTE[i % len(PALETTE)]
            ch.x_axis.delete = False
            ch.y_axis.delete = False
            ch.y_axis.majorGridlines = None
            if kind != "line":
                ch.y_axis.scaling.min = 0   # bars always start at zero
            if fmt:
                ch.y_axis.numFmt = fmt
                ch.y_axis.number_format = fmt
            if y_title:
                ch.y_axis.title = y_title
                ch.y_axis.title.overlay = False
            if nmet == 1:
                ch.legend = None
        ch.title = title
        ch.title.overlay = False
        if ch.legend is not None:
            ch.legend.position = "b"
            ch.legend.overlay = False
        ch.roundedCorners = False
        ch.height = 7.6
        ch.width = 19.5
        slot = self.chart_slot
        row = 11 + (slot // 2) * 16
        col = "B" if slot % 2 == 0 else "K"
        self.dash.add_chart(ch, f"{col}{row}")
        self.chart_slot += 1

    # ------------------------------------------------------------ notes
    def add_notes(self, rows):
        ws = self.notes
        ws.column_dimensions["A"].width = 32
        ws.column_dimensions["B"].width = 110
        for i, (a, b) in enumerate(rows, 1):
            ws.cell(i, 1, a).font = _f(10, True, NAVY)
            c = ws.cell(i, 2, b)
            c.font = _f(10)
            c.alignment = Alignment(wrap_text=True, vertical="top")

    def save(self, path):
        for ws in self.wb.worksheets:
            if ws is self.data:
                continue
            for row in ws.iter_rows():
                for c in row:
                    if c.font is not None and c.font.name != FONT:
                        f = c.font.copy(name=FONT)
                        c.font = f
        self.dash.sheet_properties.tabColor = TEAL
        ps = self.dash.page_setup
        ps.orientation = "landscape"
        ps.paperSize = self.dash.PAPERSIZE_A4
        self.dash.sheet_properties.pageSetUpPr.fitToPage = True
        ps.fitToWidth = 1
        ps.fitToHeight = 0
        self.wb.active = 0
        self.wb.save(path)
