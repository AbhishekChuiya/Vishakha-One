"""Birthday upload: read an Excel (.xlsx) or CSV file of people and their birthdays.

Columns (headings can be in any order, extra columns are ignored):
    Employee ID (optional) | Name | Department (optional) | Date of Birth (or Birthday)
The date can include the year or not (14-Mar-1990, 14/03/1990, 1990-03-14, 14 March, 14-Mar). Day comes before month in
numeric dates (14/03 = 14 March). The year of birth is read only to get the month and day and is NOT stored.
"""
import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from django.db import transaction

try:
    import openpyxl
except ImportError:  # pragma: no cover
    openpyxl = None

MAX_BYTES = 2 * 1024 * 1024
MAX_UNZIPPED = 30 * 1024 * 1024
MAX_ROWS = 5000

_ALIASES = {
    "employee_id": {"employeeid", "empid", "employeecode", "empcode", "id", "code", "employeeno", "empno"},
    "name": {"name", "employeename", "fullname", "person", "employee", "empname"},
    "department": {"department", "dept", "function", "division"},
    "dob": {"dateofbirth", "dob", "birthday", "birthdate", "birthdaydate", "bday", "dateofbirthddmmyyyy", "dobddmmyyyy"},
}
_ALIAS_TO_FIELD = {a: k for k, v in _ALIASES.items() for a in v}
_FULL = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y", "%d-%b-%y", "%d/%m/%y",
         "%d %b, %Y", "%d %B, %Y", "%b %d, %Y", "%B %d, %Y")
_PARTIAL = ("%d-%b", "%d %b", "%d %B", "%d-%B", "%d/%m", "%d-%m", "%d.%m", "%b %d", "%B %d")


class ImportProblem(Exception):
    """The file cannot be used; the message is written for the administrator."""


@dataclass
class Parsed:
    rows: list = field(default_factory=list)      # dicts: name, employee_id, department, month, day
    warnings: list = field(default_factory=list)


def excel_available():
    return openpyxl is not None


def _clean(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v)).strip()


def _key(v):
    return re.sub(r"[^a-z0-9]", "", str(v or "").lower())


def month_day(value):
    """(month, day) from a date-like cell, or None."""
    if isinstance(value, datetime):
        return value.month, value.day
    if isinstance(value, date):
        return value.month, value.day
    if isinstance(value, (int, float)) and 20000 < value < 80000:       # Excel serial date
        d = date(1899, 12, 30) + timedelta(days=int(value))
        return d.month, d.day
    text = _clean(value)
    if not text:
        return None
    for fmt in _FULL:
        try:
            d = datetime.strptime(text, fmt)
            return d.month, d.day
        except ValueError:
            pass
    for fmt in _PARTIAL:
        try:
            d = datetime.strptime(f"{text} 2000", f"{fmt} %Y")           # 2000 is a leap year, so 29 Feb is accepted
            return d.month, d.day
        except ValueError:
            pass
    return None


def _read_xlsx(data):
    if openpyxl is None:
        raise ImportProblem("Excel files are not enabled on this server yet. Please save the file as CSV and upload that.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise ImportProblem("This Excel file is unexpectedly large. Please use the sample file.")
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except ImportProblem:
        raise
    except Exception:
        raise ImportProblem("This does not look like a valid Excel (.xlsx) file. Please use the sample file.")
    try:
        for sheet in wb.worksheets:
            rows = [list(r) for r in sheet.iter_rows(values_only=True, max_row=MAX_ROWS + 20)]
            if _header(rows):
                return rows
    finally:
        wb.close()
    raise ImportProblem("Could not find the table. Row 1 must have the headings: Employee ID, Name, Department, Date of Birth.")


def _read_csv(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    first = text.splitlines()[0] if text.strip() else ""
    delim = max((",", ";", "\t"), key=first.count)
    return [list(r) for r in csv.reader(io.StringIO(text), delimiter=delim)][:MAX_ROWS + 20]


def _header(rows):
    for i, row in enumerate(rows[:15]):
        mapping = {}
        for c, cell in enumerate(row):
            f = _ALIAS_TO_FIELD.get(_key(cell))
            if f and f not in mapping.values():
                mapping[c] = f
        if "name" in mapping.values() and "dob" in mapping.values():
            return i, mapping
    return None


def parse_upload(filename, data):
    name = (filename or "").lower()
    if len(data) > MAX_BYTES:
        raise ImportProblem("The file is larger than 2 MB. Please check it.")
    if name.endswith(".xlsx"):
        rows = _read_xlsx(data)
    elif name.endswith(".csv"):
        rows = _read_csv(data)
    else:
        raise ImportProblem("Please upload an Excel (.xlsx) or CSV (.csv) file. Download the sample file to see the format.")
    h = _header(rows)
    if h is None:
        raise ImportProblem("Could not find the table. Row 1 must have the headings: Employee ID, Name, Department, Date of Birth.")
    idx, mapping = h
    out, warnings, seen = Parsed(), [], set()
    for n, row in enumerate(rows[idx + 1:], start=idx + 2):
        cells = {mapping[c]: row[c] for c in mapping if c < len(row)}
        if not any(_clean(v) for v in cells.values()):
            continue
        person = _clean(cells.get("name"))[:150]
        emp = _clean(cells.get("employee_id"))[:32].upper()
        md = month_day(cells.get("dob"))
        if not person:
            warnings.append(f"Row {n}: no name, skipped.")
            continue
        if md is None:
            warnings.append(f"Row {n} ({person}): the date '{_clean(cells.get('dob'))}' was not understood, skipped.")
            continue
        key = emp or (person.lower(), md)
        if key in seen:
            warnings.append(f"Row {n} ({person}): appears more than once; the later row was used.")
        seen.add(key)
        out.rows.append({"name": person, "employee_id": emp, "department": _clean(cells.get("department"))[:100], "month": md[0], "day": md[1]})
    if not out.rows:
        raise ImportProblem("No people with a valid birthday were found in the file.")
    out.warnings = warnings
    return out


@transaction.atomic
def apply_rows(rows, replace_all=False):
    """Create or update people. Returns (created, updated, removed)."""
    from .models import Birthday
    created = updated = 0
    kept = set()
    for r in rows:
        defaults = {"person_name": r["name"], "department": r["department"], "month": r["month"], "day": r["day"], "is_active": True}
        if r["employee_id"]:
            obj, was_created = Birthday.objects.update_or_create(employee_id=r["employee_id"], defaults=defaults)
        else:
            obj, was_created = Birthday.objects.update_or_create(
                employee_id="", person_name=r["name"], month=r["month"], day=r["day"], defaults=defaults)
        kept.add(obj.pk)
        created += was_created
        updated += (not was_created)
    removed = 0
    if replace_all:
        removed = Birthday.objects.exclude(pk__in=kept).count()
        Birthday.objects.exclude(pk__in=kept).delete()
    return created, updated, removed


def build_sample():
    rows = [("EMP001", "Sample Person One", "Finance", date(1990, 3, 14)), ("EMP002", "Sample Person Two", "HR", date(1988, 11, 2)),
            ("", "Sample Person Three", "Operations", date(1995, 7, 21))]
    if openpyxl is None:
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["Employee ID", "Name", "Department", "Date of Birth"])
        for e, n, d, dob in rows:
            w.writerow([e, n, d, dob.strftime("%d-%m-%Y")])
        return out.getvalue().encode("utf-8-sig"), "birthdays_sample.csv", "text/csv"
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Birthdays"
    for c, h in enumerate(["Employee ID", "Name", "Department", "Date of Birth"], start=1):
        cell = ws.cell(row=1, column=c, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="D53639")
        cell.alignment = Alignment(vertical="center")
    for r, (e, n, d, dob) in enumerate(rows, start=2):
        ws.cell(row=r, column=1, value=e or None)
        ws.cell(row=r, column=2, value=n)
        ws.cell(row=r, column=3, value=d)
        ws.cell(row=r, column=4, value=dob).number_format = "DD-MMM-YYYY"
    for letter, width in zip("ABCD", (16, 30, 22, 18)):
        ws.column_dimensions[letter].width = width
    ws.freeze_panes = "A2"
    g = wb.create_sheet("How to fill")
    for i, t in enumerate([
        "How to fill the birthday list",
        "",
        "1. One row per person on the 'Birthdays' sheet. Keep the headings in row 1.",
        "2. Employee ID is optional but recommended: it keeps people unique and shows their profile photo.",
        "3. Date of Birth: any normal date (14-Mar-1990, 14/03/1990). Day comes before month. The year may be left out (14-Mar).",
        "4. Only the day and month are saved. The year of birth is never stored or shown.",
        "5. The three rows shown are examples - delete them and add your people.",
        "6. Save as .xlsx or .csv, then in Content Manager open Birthdays and upload the file.",
    ], start=1):
        c = g.cell(row=i, column=1, value=t)
        if i == 1:
            c.font = Font(bold=True, size=14, color="D53639")
    g.column_dimensions["A"].width = 110
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue(), "birthdays_sample.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
