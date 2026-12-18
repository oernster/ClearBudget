"""The words an emergency card draw is shown with, in one place."""

from clear_budget.application.card_draw_text import (
    REMOVED_CARD,
    card_draw_display_name,
    card_draw_label,
    card_draw_lines,
    refused_draw_name,
    refused_draw_tip,
)
from clear_budget.domain.entities.income_source import IncomeSource
from clear_budget.domain.value_objects.amount import Amount

_NAMES = {3: "Jaja"}


def _income(day: int, *, card: int | None = 3, fee: int = 0) -> IncomeSource:
    return IncomeSource(
        id=day,
        name=f"Cash {day}",
        amount=Amount(pence=1000),
        is_reliable=True,
        day_of_month=day,
        source_card_id=card,
        card_fee=Amount(pence=fee),
    )


def test_a_draw_without_a_fee_names_only_its_card() -> None:
    assert card_draw_label(_income(1), _NAMES) == "emergency draw from Jaja"


def test_a_removed_card_is_still_called_something() -> None:
    assert card_draw_label(_income(1, card=99), _NAMES) == (
        f"emergency draw from {REMOVED_CARD}"
    )


def test_the_display_name_carries_the_label() -> None:
    assert card_draw_display_name(_income(1, fee=250), _NAMES) == (
        "Cash 1 (emergency draw from Jaja, fee £2.50)"
    )


def test_a_refused_draw_says_so() -> None:
    assert refused_draw_name(_income(12), _NAMES) == (
        "Cash 12 (emergency draw from Jaja), refused: over the limit"
    )


def test_a_refused_draw_explains_itself() -> None:
    tip = refused_draw_tip(_income(12), _NAMES)
    assert tip.startswith("Jaja would not have the credit to cover this draw on day 12")
    assert "pays nothing into the bank and charges nothing to the card" in tip


def test_lines_list_only_draws_in_day_order() -> None:
    salary = _income(1, card=None)
    lines = card_draw_lines([_income(20), salary, _income(4)], _NAMES)
    assert lines == (
        "Day 4: Cash 4 (emergency draw from Jaja), £10.00",
        "Day 20: Cash 20 (emergency draw from Jaja), £10.00",
    )
