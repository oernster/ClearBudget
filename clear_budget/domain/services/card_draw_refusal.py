"""Which of a month's emergency draws a card machine would refuse.

A draw is checked when it is saved; a recurring one repeats into months
nobody checked. This is the rule every month applies instead: walking the
month's draws in day order, each is made only if the card has the credit to
cover it on its day, counting the bills and the draws already made by then. A
refused draw pays nothing into the bank and charges nothing to the card, so a
card past its limit stops climbing rather than being drawn on month after
month.
"""

from collections.abc import Mapping, Sequence
from datetime import date

from clear_budget.domain.entities.bill import Bill
from clear_budget.domain.entities.credit_card import CreditCard
from clear_budget.domain.services._card_live_projection import (
    month_to_date_net_pence,
)
from clear_budget.domain.services._prorating import days_in_month
from clear_budget.domain.services.card_draws import draw_shortfall_pence
from clear_budget.domain.services.credit_limit_schedule import (
    effective_credit_limit_pence,
)
from clear_budget.domain.value_objects.card_draw import CardDraw


def credit_left_pence(*, card: CreditCard, balance_pence: int, on_day: date) -> int:
    """What a card can still lend on `on_day`; never below nothing."""
    limit = effective_credit_limit_pence(card=card, as_of=on_day)
    return max(0, limit - max(0, balance_pence))


def refused_draw_positions(
    *,
    cards: Mapping[int, CreditCard],
    openings: Mapping[int, int],
    bills: Sequence[Bill],
    draws: Sequence[CardDraw],
    year: int,
    month: int,
    standing: frozenset[int] = frozenset(),
) -> frozenset[int]:
    """Positions in `draws` of the draws refused for want of credit.

    `cards` and `openings` cover the active cards; a draw on any other card is
    not judged. `standing` names positions that have already happened (inside
    a typed balance or ticked Received) and so are made whatever the card
    holds. Draws on one day are judged in the order given.
    """
    last_day = days_in_month(year, month)
    made: list[CardDraw] = []
    refused: set[int] = set()
    for position in sorted(range(len(draws)), key=lambda p: draws[p].day):
        draw = draws[position]
        card = cards.get(draw.card_id)
        if card is None or position in standing:
            made.append(draw)
            continue
        on_day = date(year, month, min(draw.day, last_day))
        balance = openings[card.id] + month_to_date_net_pence(
            card=card, bills=list(bills), today=on_day, draws=made
        )
        left = credit_left_pence(card=card, balance_pence=balance, on_day=on_day)
        if draw_shortfall_pence(charge_pence=draw.charge_pence, available_pence=left):
            refused.add(position)
        else:
            made.append(draw)
    return frozenset(refused)
