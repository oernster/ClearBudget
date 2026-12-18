"""Live pro-rated credit card balance projection - extracted for LOC limit."""

import calendar
from collections.abc import Iterable
from datetime import date

from clear_budget.domain.entities.bill import Bill
from clear_budget.domain.entities.credit_card import CreditCard
from clear_budget.domain.services._prorating import prorate_elapsed_pence
from clear_budget.domain.services.card_draws import draw_charges_pence
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.card_draw import CardDraw


def _touches_card(bill: Bill, card_id: int) -> bool:
    """Whether the bill is a charge on the card or a payment towards it."""
    return bill.payment_method_id == card_id or (
        bill.category == "credit_payment" and bill.target_card_id == card_id
    )


def bills_inside_entered_balance(*, card_id: int, bills: list[Bill]) -> tuple[int, ...]:
    """Ids of the card's bills already ticked paid, sorted.

    Read at the moment a balance is typed: whatever is ticked then has
    happened, so the typed figure already contains it.
    """
    return tuple(
        sorted(b.id for b in bills if b.paid_for_month and _touches_card(b, card_id))
    )


def month_to_date_net_pence(
    *,
    card: CreditCard,
    bills: list[Bill],
    today: date,
    posted_bill_ids: frozenset[int] | None = None,
    draws: Iterable[CardDraw] = (),
) -> int:
    """Signed month-to-date movement on the card as of `today`, in pence.

    Returns the charges already posted minus the payments already made this
    month. A bill counted as posted has happened, so it counts fully whatever
    day it was due: by default that is any bill ticked paid, while
    `posted_bill_ids` narrows it to the named bills. Otherwise dated bills
    count fully once their day has passed (`<= today.day`) and undated bills
    accrue evenly across the days of the month that have elapsed. An emergency
    card draw is a charge from the day it is made (`<= today.day`), whatever
    else is ticked. The result is negative when payments so far exceed
    charges so far.
    """
    days_in_month = calendar.monthrange(today.year, today.month)[1]
    accrued_charges_pence = 0
    accrued_payments_pence = 0

    for bill in bills:
        posted = (
            bill.paid_for_month
            if posted_bill_ids is None
            else bill.id in posted_bill_ids
        )
        if posted:
            amount_pence = bill.amount.pence
        elif bill.day_of_month is not None:
            if bill.day_of_month > today.day:
                continue
            amount_pence = bill.amount.pence
        else:
            amount_pence = prorate_elapsed_pence(
                bill.amount.pence, today.day, days_in_month
            )

        if bill.payment_method_id == card.id:
            accrued_charges_pence += amount_pence
        elif bill.category == "credit_payment" and bill.target_card_id == card.id:
            accrued_payments_pence += amount_pence

    accrued_charges_pence += draw_charges_pence(
        draws, card_id=card.id, through_day=today.day
    )
    return accrued_charges_pence - accrued_payments_pence


def calculate_live_card_balance(
    *,
    card: CreditCard,
    opening_balance_pence: int,
    bills: list[Bill],
    today: date,
    draws: Iterable[CardDraw] = (),
) -> Amount:
    """Calculate a card's live balance as of `today`, pro-rating undated bills.

    Bills with a `day_of_month` count fully once that day has passed (`<=
    today.day`). Bills with `day_of_month is None` accrue evenly across the
    month, based on how many of the month's days have elapsed. Emergency
    card draws count from their day.
    """
    net_pence = month_to_date_net_pence(
        card=card, bills=bills, today=today, draws=draws
    )
    return Amount(pence=max(0, opening_balance_pence + net_pence))


def anchored_month_opening_pence(
    *,
    card: CreditCard,
    bills: list[Bill],
    year: int,
    month: int,
    draws: Iterable[CardDraw] = (),
) -> int:
    """Start-of-month opening balance for (year, month), in pence.

    `current_balance_used` holds the figure the user entered, which is their
    balance as of the day they set it (`balance_applied_day`). That figure
    already contains the charges and payments posted between the 1st and that
    day, plus any bill already ticked paid when it was typed (recorded on the
    card as `balance_included_bill_ids`), so when this month needs a
    start-of-month opening to project from, that movement is backed out. A
    bill ticked paid only afterwards is not inside the figure and is not
    backed out. For any other month or for a card with
    no manual anchor day (the balance was folded at a month rollover or is
    legacy data), the stored figure is already a start-of-month opening and is
    returned unchanged.
    """
    anchor_day = card.balance_applied_day
    is_anchor_month = (
        anchor_day is not None
        and card.balance_applied_year == year
        and card.balance_applied_month == month
    )
    if not is_anchor_month:
        return card.current_balance_used.pence
    pre_anchor_net = month_to_date_net_pence(
        card=card,
        bills=bills,
        today=date(year, month, anchor_day),
        posted_bill_ids=frozenset(card.balance_included_bill_ids),
        draws=draws,
    )
    return card.current_balance_used.pence - pre_anchor_net
