"""Upgrading to emergency card draws leaves every existing income ordinary.

Migration 13 adds the card and fee columns to both kinds of income row. Each
existing row gets no card and a nil fee, which is exactly what ordinary
income is. Built from a database put back to version 12 with the columns
removed, because the current baseline already carries them and would prove
nothing about an upgrade.
"""

import sqlite3

import pytest

from clear_budget.domain.entities.income_source import IncomeSource
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.year_month import YearMonth
from clear_budget.infrastructure.sqlite._migrations import (
    LATEST_VERSION,
    apply_pending,
)
from clear_budget.infrastructure.sqlite._schema import create_schema
from clear_budget.infrastructure.sqlite.income_source_repository import (
    SQLiteIncomeSourceRepository,
)

_DRAW_COLUMNS = ("source_card_id", "card_fee_pence")
_TABLES = ("income_sources", "income_month_extras")
_JANUARY = YearMonth(2027, 1)


@pytest.fixture
def upgraded(tmp_path):
    """Income rows written before migration 13, then migrated."""
    conn = sqlite3.connect(tmp_path / "old.db")
    conn.row_factory = sqlite3.Row
    create_schema(conn)
    cursor = conn.cursor()
    for table in _TABLES:
        for column in _DRAW_COLUMNS:
            cursor.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
    cursor.execute(
        "INSERT INTO income_sources (name, amount_pence, is_reliable, day_of_month)"
        " VALUES ('Wages', 150000, 1, 25)"
    )
    cursor.execute(
        "INSERT INTO income_month_extras"
        " (year, month, name, amount_pence, day_of_month, is_reliable)"
        " VALUES (2027, 1, 'Refund', 2000, 3, 1)"
    )
    cursor.execute("UPDATE schema_version SET version = ?", (LATEST_VERSION - 1,))
    apply_pending(cursor)
    conn.commit()
    yield conn
    conn.close()


def test_both_income_tables_gain_the_columns(upgraded) -> None:
    for table in _TABLES:
        columns = {row[1] for row in upgraded.execute(f"PRAGMA table_info({table})")}
        assert set(_DRAW_COLUMNS) <= columns


def test_existing_income_stays_ordinary(upgraded) -> None:
    repo = SQLiteIncomeSourceRepository(upgraded)
    incomes = repo.list_active_for_month(year_month=_JANUARY)
    incomes += repo.list_extras_for_month(year_month=_JANUARY)
    assert [(i.is_card_draw, i.card_fee) for i in incomes] == [
        (False, Amount.zero()),
        (False, Amount.zero()),
    ]


def _draw(**overrides) -> IncomeSource:
    fields = {
        "id": 0,
        "name": "Cash",
        "amount": Amount(pence=20000),
        "is_reliable": True,
        "day_of_month": 12,
        "source_card_id": 4,
        "card_fee": Amount(pence=600),
    }
    fields.update(overrides)
    return IncomeSource(**fields)


class TestADrawRoundTrips:
    def test_a_recurring_draw(self, upgraded) -> None:
        repo = SQLiteIncomeSourceRepository(upgraded)
        saved = repo.add(income=_draw())
        repo.update(income=_draw(id=saved.id, card_fee=Amount(pence=300)))
        stored = repo.get_by_id(income_id=saved.id)
        assert (stored.source_card_id, stored.card_fee) == (4, Amount(pence=300))
        assert [i.source_card_id for i in repo.list_all()] == [None, 4]
        assert [i.source_card_id for i in repo.list_active()] == [None, 4]

    def test_a_one_off_draw(self, upgraded) -> None:
        repo = SQLiteIncomeSourceRepository(upgraded)
        saved = repo.add_month_extra(year_month=_JANUARY, income=_draw())
        repo.update_month_extra(
            year_month=_JANUARY, income=_draw(id=saved.id, source_card_id=5)
        )
        stored = repo.list_extras_for_month(year_month=_JANUARY)[-1]
        assert (stored.source_card_id, stored.card_fee) == (5, Amount(pence=600))

    def test_a_missing_income_answers_none(self, upgraded) -> None:
        assert SQLiteIncomeSourceRepository(upgraded).get_by_id(income_id=999) is None
