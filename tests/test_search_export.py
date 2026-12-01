"""Checkpoint 7 stretch features: keyword search by client name and CSV export."""
import csv
import io
from datetime import datetime

import pytest

from app import db
from app.admin import csv_safe, filter_intakes
from app.models import Intake


def add(name, status="New", age="60+", when=datetime(2026, 11, 20, 10, 0), summary="Warehouse work."):
    record = Intake(client_name=name, client_email=f"{name.split()[0].lower()}@example.com",
                    client_phone="(208) 555-0100", age_category=age, disability_details="Back injury.",
                    tried_accommodations=True, case_summary=summary, status=status, submitted_at=when)
    db.session.add(record)
    db.session.commit()
    return record


@pytest.fixture
def people(app):
    add("Pat Rivera", "New", "60+", datetime(2026, 11, 3, 9, 0))
    add("Maria Rivera-Lopez", "In Review", "50-59", datetime(2026, 11, 12, 9, 0))
    add("Sam O'Neil", "New", "Child Disability", datetime(2026, 11, 25, 9, 0))
    add("Dana 100% Smith", "Archived", "60+", datetime(2026, 11, 26, 9, 0))


def names(**filters):
    return [i.client_name for i in filter_intakes(**filters)]


# --- Keyword search by client name -------------------------------------------------

def test_search_by_name_is_case_insensitive_and_partial(people):
    assert sorted(names(q="rivera")) == ["Maria Rivera-Lopez", "Pat Rivera"]
    assert names(q="PAT") == ["Pat Rivera"]


def test_search_combines_with_other_filters(people):
    assert names(q="rivera", status="In Review") == ["Maria Rivera-Lopez"]
    assert names(q="rivera", age_category="Child Disability") == []


def test_search_treats_wildcards_literally(people):
    assert names(q="100%") == ["Dana 100% Smith"]
    assert names(q="%") == ["Dana 100% Smith"]
    assert names(q="_") == []


def test_search_handles_quotes_safely(people):
    assert names(q="O'Neil") == ["Sam O'Neil"]


def test_dashboard_search_box(client, login, people):
    login()
    page = client.get("/admin?q=rivera")
    assert b"Pat Rivera" in page.data
    assert b"Sam O&#39;Neil" not in page.data
    assert b'value="rivera"' in page.data
    assert b"Showing 2 of 4 intakes (filtered)" in page.data


# --- CSV export ----------------------------------------------------------------------

def read_csv(resp):
    text = resp.data.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


def test_csv_export_downloads_all_intakes(client, login, people):
    login()
    resp = client.get("/admin/export.csv")
    assert resp.status_code == 200
    assert resp.mimetype == "text/csv"
    assert "attachment" in resp.headers["Content-Disposition"]
    assert resp.data.startswith("\ufeff".encode())  # Excel-friendly UTF-8

    rows = read_csv(resp)
    assert rows[0][:4] == ["Intake ID", "Submitted (UTC)", "Status", "Name"]
    assert len(rows) == 5  # header + 4 intakes


def test_csv_export_uses_the_same_filters(client, login, people):
    login()
    rows = read_csv(client.get("/admin/export.csv?q=rivera&status=New"))
    assert [r[3] for r in rows[1:]] == ["Pat Rivera"]

    rows = read_csv(client.get("/admin/export.csv?start=2026-11-20&end=2026-11-30"))
    assert sorted(r[3] for r in rows[1:]) == ["Dana 100% Smith", "Sam O'Neil"]


def test_dashboard_csv_button_keeps_filters(client, login, people):
    login()
    page = client.get("/admin?q=rivera&status=New&start=2026-11-01")
    assert b"Download CSV" in page.data
    assert b"/admin/export.csv?" in page.data
    for part in (b"q=rivera", b"status=New", b"start=2026-11-01"):
        assert part in page.data


@pytest.mark.parametrize("value, expected", [
    ("=HYPERLINK(\"http://evil\")", "'=HYPERLINK(\"http://evil\")"),
    ("+1 208 555 0100", "'+1 208 555 0100"),
    ("-2+3", "'-2+3"),
    ("@SUM(A1)", "'@SUM(A1)"),
    ("Pat Rivera", "Pat Rivera"),
    (None, ""),
])
def test_csv_blocks_spreadsheet_formulas(value, expected):
    assert csv_safe(value) == expected


def test_formula_in_client_answers_is_neutralised_in_export(client, login, app):
    login()
    add("=cmd|' /C calc'!A0", summary="=1+1")
    rows = read_csv(client.get("/admin/export.csv"))
    assert rows[1][3].startswith("'=")
    assert rows[1][9] == "'=1+1"