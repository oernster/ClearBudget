"""Numbered schema migrations, applied in order and failing loudly.

The previous mechanism was a sequence of `ALTER TABLE ... ADD COLUMN` statements
each wrapped in `except Exception: pass`, on the assumption that a failure meant
the column was already present. That assumption is unverifiable: a corrupt file,
a locked database and a full disk all raise as well; each one became a silent
no-op with the application continuing against a schema it had never checked.

Two changes remove that. A column is added only after reading `PRAGMA table_info`,
so "already present" is established by looking rather than inferred from an
exception; every other failure propagates. A `schema_version` row then records
how far the database has been taken, so each migration runs once, in order, rather
than being re-attempted on every startup.

Both a new database and one predating this module converge on the same state: the
baseline DDL creates current tables in full, so every column step finds its column
already there and does nothing; the version is recorded at the end.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

# The single row holding the version. Structural, not a domain value.
_VERSION_ROW_ID = 1
_BASELINE_VERSION = 0

Migration = Callable[[sqlite3.Cursor], None]


def _ensure_version_table(cursor: sqlite3.Cursor) -> None:
    """Create the version table and seed it at the baseline if it is new."""
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS schema_version ("
        " id INTEGER PRIMARY KEY CHECK (id = 1),"
        " version INTEGER NOT NULL"
        ")"
    )
    cursor.execute(
        "INSERT OR IGNORE INTO schema_version (id, version) VALUES (?, ?)",
        (_VERSION_ROW_ID, _BASELINE_VERSION),
    )


def read_version(cursor: sqlite3.Cursor) -> int:
    """Return the version this database has been migrated to."""
    cursor.execute(
        "SELECT version FROM schema_version WHERE id = ?", (_VERSION_ROW_ID,)
    )
    row = cursor.fetchone()
    return _BASELINE_VERSION if row is None else int(row[0])


def _write_version(cursor: sqlite3.Cursor, version: int) -> None:
    cursor.execute(
        "UPDATE schema_version SET version = ? WHERE id = ?",
        (version, _VERSION_ROW_ID),
    )


def _column_names(cursor: sqlite3.Cursor, table: str) -> frozenset[str]:
    """Return the column names of a table, empty if the table does not exist."""
    cursor.execute(f"PRAGMA table_info({table})")
    name_index = 1
    return frozenset(str(row[name_index]) for row in cursor.fetchall())


def _add_column(
    cursor: sqlite3.Cursor, table: str, column: str, definition: str
) -> None:
    """Add a column unless it is already present.

    Presence is read from the table rather than inferred from a failure, so any
    error raised here is a real one and is allowed to propagate.
    """
    if column in _column_names(cursor, table):
        return
    cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _add_columns(
    cursor: sqlite3.Cursor, table: str, columns: tuple[tuple[str, str], ...]
) -> None:
    for column, definition in columns:
        _add_column(cursor, table, column, definition)


def _m01_credit_card_detail_columns(cursor: sqlite3.Cursor) -> None:
    """Interest, expiry, minimum payment and the active flag on a card."""
    _add_columns(
        cursor,
        "credit_cards",
        (
            ("interest_rate_apr", "REAL DEFAULT NULL"),
            ("payment_due_day", "INTEGER DEFAULT 1"),
            ("card_expiry_month", "INTEGER DEFAULT NULL"),
            ("card_expiry_year", "INTEGER DEFAULT NULL"),
            ("minimum_payment_pence", "INTEGER DEFAULT NULL"),
            ("active", "INTEGER DEFAULT 1"),
        ),
    )


def _m02_bill_target_card(cursor: sqlite3.Cursor) -> None:
    """Link a credit_payment bill to the card it pays off."""
    _add_column(cursor, "bills", "target_card_id", "INTEGER DEFAULT NULL")


def _m03_bill_override_day(cursor: sqlite3.Cursor) -> None:
    """Allow a month override to move the day as well as the amount."""
    _add_column(cursor, "bill_month_overrides", "day_of_month", "INTEGER DEFAULT NULL")


def _m04_card_minimum_payment_percent(cursor: sqlite3.Cursor) -> None:
    """Per-card minimum payment expressed as a percentage."""
    _add_column(cursor, "credit_cards", "minimum_payment_percent", "REAL DEFAULT NULL")


def _m05_card_balance_applied_anchor(cursor: sqlite3.Cursor) -> None:
    """Track the month (and the day within it) a balance was last folded in."""
    _add_columns(
        cursor,
        "credit_cards",
        (
            ("balance_applied_year", "INTEGER DEFAULT NULL"),
            ("balance_applied_month", "INTEGER DEFAULT NULL"),
            ("balance_applied_day", "INTEGER DEFAULT NULL"),
        ),
    )


def _m06_income_extra_received(cursor: sqlite3.Cursor) -> None:
    """Received flag on one-off income rows."""
    _add_column(cursor, "income_month_extras", "received", "INTEGER NOT NULL DEFAULT 0")


def _m07_retire_one_time_category(cursor: sqlite3.Cursor) -> None:
    """Fold the retired one_time category into discretionary.

    "This month only" on Add covers the one-off case now. Archived month
    snapshots keep their historical label and are not touched.
    """
    cursor.execute(
        "UPDATE bills SET category = 'discretionary' WHERE category = 'one_time'"
    )


def _m08_bill_amount_changes(cursor: sqlite3.Cursor) -> None:
    """A bill's amount changing from a month onward (the rent increase).

    One row per change rather than an edit in place, so an earlier month keeps
    the amount it actually had.
    """
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS bill_amount_changes ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " bill_id INTEGER NOT NULL,"
        " effective_year INTEGER NOT NULL,"
        " effective_month INTEGER NOT NULL,"
        " amount_pence INTEGER NOT NULL,"
        " UNIQUE(bill_id, effective_year, effective_month),"
        " FOREIGN KEY (bill_id) REFERENCES bills(id)"
        ")"
    )


def _m09_income_start_and_end_month(cursor: sqlite3.Cursor) -> None:
    """First and last month an income appears, mirroring a bill's.

    Nullable; left NULL on every existing row. An income that stops is
    then recorded by naming its final month rather than by deleting it, which
    would have removed it from the months it really did arrive in. NULL reads
    as unbounded, so an upgraded database behaves exactly as it did before.
    """
    _add_columns(
        cursor,
        "income_sources",
        (
            ("start_year", "INTEGER DEFAULT NULL"),
            ("start_month", "INTEGER DEFAULT NULL"),
            ("end_year", "INTEGER DEFAULT NULL"),
            ("end_month", "INTEGER DEFAULT NULL"),
        ),
    )


def _m10_day_fixed_flags(cursor: sqlite3.Cursor) -> None:
    """Whether an item's day of month is fixed in the real world.

    Consulted by the Recommendations page, which proposes retiming only what
    can actually be retimed. The flag records the EXCEPTION: most bills and
    incomes can be moved by asking, while a Universal Credit date or a
    provider's fixed collection day cannot, so the default 0 (movable) is the
    honest reading of every row written before the concept existed.
    """
    _add_columns(cursor, "bills", (("day_fixed", "INTEGER NOT NULL DEFAULT 0"),))
    _add_columns(
        cursor, "income_sources", (("day_fixed", "INTEGER NOT NULL DEFAULT 0"),)
    )


def _m11_commitments(cursor: sqlite3.Cursor) -> None:
    """Money owed later that a month's own table cannot see.

    An annual premium is invisible to a two-month projection until the month
    it lands in, so the figure above it counts money that is already spoken
    for. A commitment is held back across the months BEFORE its due day
    instead, which makes the distant bill honest without lengthening the
    projection.

    A database that predates this gets the empty table and nothing else: with
    no rows, the floor is the emergency buffer on every day, so every figure
    an existing budget already showed is unchanged.
    """
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS commitments ("
        " id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " name TEXT NOT NULL,"
        " amount_pence INTEGER NOT NULL,"
        " due_year INTEGER NOT NULL,"
        " due_month INTEGER NOT NULL,"
        " due_day INTEGER NOT NULL,"
        " recurrence TEXT NOT NULL,"
        " already_held_pence INTEGER NOT NULL DEFAULT 0,"
        " category TEXT,"
        " active INTEGER NOT NULL DEFAULT 1,"
        " created_year INTEGER NOT NULL,"
        " created_month INTEGER NOT NULL,"
        " final_year INTEGER,"
        " final_month INTEGER"
        ")"
    )


CREATE_CARD_BALANCE_INCLUDED_BILLS = (
    "CREATE TABLE IF NOT EXISTS card_balance_included_bills ("
    " card_id INTEGER NOT NULL,"
    " bill_id INTEGER NOT NULL,"
    " PRIMARY KEY (card_id, bill_id)"
    ")"
)


def _m12_card_balance_included_bills(cursor: sqlite3.Cursor) -> None:
    """Which ticked bills a typed card balance already contains.

    Paid says a bill happened, never when: one ticked before the balance was
    typed is inside it, while one ticked afterwards (the midnight fold ticks a
    card payment on its own day) is not. A save now records the first kind.

    An existing budget is seeded once from what it holds: for each card whose
    balance was typed on a day, the bills ticked by hand in that month. The
    fold logs every tick it makes in `balance_applied`, so a bill with no log
    row was ticked by hand, which is the case of a payment made and then
    reflected in the figure typed. Each typed balance replaces the seed.
    """
    cursor.execute(CREATE_CARD_BALANCE_INCLUDED_BILLS)
    cursor.execute(
        "INSERT OR IGNORE INTO card_balance_included_bills (card_id, bill_id)"
        " SELECT c.id, b.id FROM credit_cards c"
        " JOIN bill_month_paid p ON p.year = c.balance_applied_year"
        "  AND p.month = c.balance_applied_month"
        " JOIN bills b ON b.id = p.bill_id"
        " LEFT JOIN bill_month_overrides o ON o.bill_id = b.id"
        "  AND o.year = p.year AND o.month = p.month"
        " WHERE c.balance_applied_day IS NOT NULL"
        "  AND (COALESCE(o.payment_method_id, b.payment_method_id) = c.id"
        "   OR (b.category = 'credit_payment' AND b.target_card_id = c.id))"
        "  AND NOT EXISTS (SELECT 1 FROM balance_applied a"
        "   WHERE a.item_type = 'bill' AND a.item_id = b.id"
        "   AND a.year = p.year AND a.month = p.month)"
    )


_CARD_DRAW_COLUMNS = (
    ("source_card_id", "INTEGER DEFAULT NULL"),
    ("card_fee_pence", "INTEGER NOT NULL DEFAULT 0"),
)


def _m13_emergency_card_draws(cursor: sqlite3.Cursor) -> None:
    """Income drawn from a credit card, on both kinds of income row.

    NULL card and a nil fee on every existing row, which is exactly what an
    ordinary income is, so an upgraded budget reads as it did before.
    """
    _add_columns(cursor, "income_sources", _CARD_DRAW_COLUMNS)
    _add_columns(cursor, "income_month_extras", _CARD_DRAW_COLUMNS)


_MIGRATIONS: tuple[Migration, ...] = (
    _m01_credit_card_detail_columns,
    _m02_bill_target_card,
    _m03_bill_override_day,
    _m04_card_minimum_payment_percent,
    _m05_card_balance_applied_anchor,
    _m06_income_extra_received,
    _m07_retire_one_time_category,
    _m08_bill_amount_changes,
    _m09_income_start_and_end_month,
    _m10_day_fixed_flags,
    _m11_commitments,
    _m12_card_balance_included_bills,
    _m13_emergency_card_draws,
)

# Derived from the list so the two cannot drift apart.
LATEST_VERSION = len(_MIGRATIONS)


def apply_pending(cursor: sqlite3.Cursor) -> int:
    """Apply every migration the database has not yet had, in order.

    Returns the version the database now sits at.
    """
    _ensure_version_table(cursor)
    current = read_version(cursor)
    first_migration_number = 1
    for number, migration in enumerate(_MIGRATIONS, start=first_migration_number):
        if number <= current:
            continue
        migration(cursor)
        _write_version(cursor, number)
    return read_version(cursor)
