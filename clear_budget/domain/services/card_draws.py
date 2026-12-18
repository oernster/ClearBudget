"""Emergency card draws: income to the bank, a charge on the card.

The single statement of how a draw reaches a card, read by every card
calculation (the monthly state, the live balance, the anchored opening and the
graph), so no two of them can disagree about when or how much it lands.
"""

from collections.abc import Iterable

from clear_budget.domain.entities.income_source import IncomeSource
from clear_budget.domain.value_objects.card_draw import CardDraw


def drawing_incomes(incomes: Iterable[IncomeSource]) -> tuple[IncomeSource, ...]:
    """The incomes among `incomes` that draw on a card, in the order given."""
    return tuple(
        income
        for income in incomes
        if income.source_card_id is not None and income.day_of_month is not None
    )


def card_draws_from_income(incomes: Iterable[IncomeSource]) -> tuple[CardDraw, ...]:
    """The card side of every card draw among a month's income.

    Reads the income a month actually contains, so a skipped or ended draw
    charges no card, exactly as it pays nothing into the bank. Position for
    position it matches `drawing_incomes` of the same incomes.
    """
    return tuple(
        CardDraw(
            card_id=income.source_card_id,
            charge_pence=income.card_charge.pence,
            day=income.day_of_month,
        )
        for income in drawing_incomes(incomes)
    )


def draw_charges_pence(
    draws: Iterable[CardDraw], *, card_id: int, through_day: int | None = None
) -> int:
    """Total drawn on one card, in pence.

    With `through_day` only the draws made on or before that day count, which
    is how a dated bill counts once its day has passed; without it, the whole
    month's draws count.
    """
    return sum(
        draw.charge_pence
        for draw in draws
        if draw.card_id == card_id and (through_day is None or draw.day <= through_day)
    )


def draw_shortfall_pence(*, charge_pence: int, available_pence: int) -> int:
    """How far a draw would exceed the card's available credit; 0 if it fits.

    A card machine refuses a draw the card cannot cover, so the budget refuses
    to plan one.
    """
    return max(0, charge_pence - available_pence)
