"""What the income dialog says when it refuses an emergency card draw.

Worked example: Jaja has 500.00 left; a 600.00 draw with a 6.00 fee is
106.00 over, as a card machine would refuse it.
"""

from clear_budget.application.dto.card_draw_check import CardDrawCheck
from clear_budget.ui.widgets._income_card_draw import (
    NO_CARD_TEXT,
    NO_DAY_TEXT,
    draw_refusal_text,
)


def test_a_draw_needs_a_card() -> None:
    assert draw_refusal_text(card_id=None, day=12, check=None, card_name="") == (
        NO_CARD_TEXT
    )


def test_a_draw_needs_a_day() -> None:
    assert draw_refusal_text(card_id=3, day=None, check=None, card_name="Jaja") == (
        NO_DAY_TEXT
    )


def test_a_draw_over_the_credit_left_names_the_shortfall() -> None:
    check = CardDrawCheck(available_pence=50000, shortfall_pence=10600)
    text = draw_refusal_text(card_id=3, day=12, check=check, card_name="Jaja")
    assert text == (
        "This draw is £106.00 over the £500.00 credit Jaja has left on that"
        " day. A card machine would refuse it."
    )


def test_a_draw_that_fits_is_not_refused() -> None:
    check = CardDrawCheck(available_pence=50000, shortfall_pence=0)
    assert draw_refusal_text(card_id=3, day=12, check=check, card_name="Jaja") is None


def test_nothing_to_check_against_is_not_refused() -> None:
    assert draw_refusal_text(card_id=3, day=12, check=None, card_name="Jaja") is None
