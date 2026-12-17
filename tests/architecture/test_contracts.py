"""m16_15 R1: contracts written in two places stay equal (artifacts/decisions/m16_15_plan.md section 1).

(a) the six live tables: db/migrations/005_live.sql (PostgreSQL) and src/live/store.py TABLES (SQLAlchemy, also
SQLite and the tests): same columns in the same order, same NOT NULL. Before m16_15 only the PostgreSQL tests (with
LEWS_DB_URL) could see a difference. (b) the order of the five levels in fusion, notify and the dashboard reader.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SQL = ROOT / "db" / "migrations" / "005_live.sql"


def sql_tables(text: str) -> dict:
    """{table: [(column, not_null)]} of the CREATE TABLE blocks (table constraints such as PRIMARY KEY (...) skipped)."""
    out = {}
    text = re.sub(r"--[^\n]*", "", text)
    for name, body in re.findall(r"CREATE TABLE (\w+) \((.*?)\n\);", text, flags=re.S):
        pk = set()
        m = re.search(r"^\s*PRIMARY KEY \(([^)]*)\)", body, flags=re.M)
        if m:
            pk = {c.strip() for c in m.group(1).split(",")}
        cols = []
        for line in body.splitlines():
            m = re.match(r"\s{4}(\w+)\s+(\w+)(.*)", line)
            if not m or m.group(1).upper() in ("PRIMARY", "CONSTRAINT", "UNIQUE", "FOREIGN", "CHECK"):
                continue
            col, rest = m.group(1), m.group(3)
            not_null = "NOT NULL" in rest or "PRIMARY KEY" in rest or col in pk
            cols.append((col, not_null))
        out[name] = cols
    return out


def test_sql_parser_sees_six_tables():
    assert set(sql_tables(SQL.read_text(encoding="utf-8"))) == {"live_run", "live_packet", "live_rain", "live_state",
                                                                "live_alert", "live_service"}


@pytest.mark.parametrize("table", ["live_run", "live_packet", "live_rain", "live_state", "live_alert", "live_service"])
def test_live_tables_equal_migration(table):
    from src.live.store import TABLES
    sql = sql_tables(SQL.read_text(encoding="utf-8"))[table]
    t = {x.name: x for x in TABLES}[table]
    orm = [(c.name, not c.nullable) for c in t.columns]
    assert orm == sql, f"{table}: store.TABLES {orm} != 005_live.sql {sql}"


def test_level_order_is_one_order():
    from src.dashboard.data import ORDERED
    from src.fusion.spatial_temporal.matrix_fusion import LEVEL_ORDER
    from src.notify.events import LEVEL_ORDER as NOTIFY_ORDER
    assert tuple(LEVEL_ORDER) == tuple(NOTIFY_ORDER) == tuple(ORDERED)
