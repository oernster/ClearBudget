"""How an emergency card draw is named wherever it is shown.

One home for the words, so the month table, the archive, the card page and
the exported report cannot describe the same draw differently.
"""

from collections.abc import Iterable, Mapping

from clear_budget.domain.entities.income_source import IncomeSource

# What a draw names its card as once that card is no longer on the books.
REMOVED_CARD = "a removed card"

# Shown on a draw's row in place of letting it be typed over: a typed edit
# would skip the check that the card can cover the draw.
EDIT_IN_DIALOG_TIP = (
    "An emergency card draw is edited in its dialog (click the row header),"
    " where the card's available credit is checked."
)


def card_draw_label(income: IncomeSource, card_names: Mapping[int, str]) -> str:
    """'emergency draw from Jaja', with the fee when there is one."""
    card = card_names.get(income.source_card_id, REMOVED_CARD)
    label = f"emergency draw from {card}"
    if income.card_fee.pence:
        label += f", fee {income.card_fee}"
    return label


def card_draw_lines(
    incomes: Iterable[IncomeSource], card_names: Mapping[int, str]
) -> tuple[str, ...]:
    """One line per draw among a month's income, in day order.

    'Day 12: Cash (emergency draw from Jaja), £200.00', for a report that
    lists what a month drew rather than showing it in a table.
    """
    draws = sorted(
        (income for income in incomes if income.is_card_draw),
        key=lambda income: income.day_of_month,
    )
    return tuple(
        f"Day {income.day_of_month}: "
        f"{card_draw_display_name(income, card_names)}, {income.amount}"
        for income in draws
    )


def card_draw_display_name(income: IncomeSource, card_names: Mapping[int, str]) -> str:
    """The income's name with its draw label, for a row that shows it red."""
    return f"{income.name} ({card_draw_label(income, card_names)})"
