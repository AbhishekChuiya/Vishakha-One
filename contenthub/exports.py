"""One place for spreadsheet downloads (P1-46): every administrative report can be had as Excel (.xlsx) or CSV."""
import csv
import io

from django.http import HttpResponse

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


def safe(value):
    """Stop spreadsheet programs from running text that starts with = + - @ as a formula."""
    value = '' if value is None else str(value)
    return "'" + value if value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')) else value


def csv_response(filename, head, rows):
    resp = HttpResponse(content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{filename}.csv"'
    resp.write('﻿')
    w = csv.writer(resp)
    w.writerow(head)
    w.writerows(rows)
    return resp


def xlsx_response(filename, sheets, title=None):
    """sheets: list of (sheet name, header list, list of rows). Text cells are made formula-safe by the caller."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    wb.remove(wb.active)
    for name, head, rows in sheets:
        ws = wb.create_sheet(name[:31])
        ws.append(head)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(list(r))
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(52, max(12, max(len(str(c.value or '')) for c in col) + 2))
        ws.freeze_panes = 'A2'
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type=XLSX)
    resp['Content-Disposition'] = f'attachment; filename="{filename}.xlsx"'
    return resp


def table_response(fmt, filename, head, rows, sheet='Report'):
    """fmt is 'xlsx' or 'csv' (anything else gives CSV)."""
    rows = [[safe(c) if isinstance(c, str) else c for c in r] for r in rows]
    if fmt == 'xlsx':
        return xlsx_response(filename, [(sheet, head, rows)])
    return csv_response(filename, head, rows)
