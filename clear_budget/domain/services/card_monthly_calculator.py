"""CardMonthlyCalculator - computes per-card monthly charges, payments and interest."""

from collections.abc import Iterable
from dataclasses import dataclass

from clear_budget.domain.entities.bill import Bill
from clear_budget.domain.entities.credit_card import CreditCard
from clear_budget.domain.services.card_draws import draw_charges_pence
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.card_draw import CardDraw

_MIN_PAYMENT_FLOOR_PENCE = 2500  # £25 minimum floor
_APR_TO_MONTHLY_DIVISOR = 1200  # 12 months x 100 (the APR is a percentage)


def monthly_interest_pence(
    *, card: CreditCard, opening_balance_pence: int, month_net_pence: int
) -> int:
    """One month's interest on the opening balance, in pence.

    `month_net_pence` is the month's charges less its payments. A month that
    clears the card (the opening plus that movement comes to nothing) is
    charged no interest, as a balance paid off in full is not; otherwise a
    whole month is charged on the opening balance.

    The single statement of the interest rule, read by the monthly state
    below and by the month graph, so the two can never charge a different
    month's interest for the same card.
    """
    if opening_balance_pence + month_net_pence <= 0:
        return 0
    apr = card.interest_rate_apr or 0.0
    return int(opening_balance_pence * apr / _APR_TO_MONTHLY_DIVISOR)


@dataclass(frozen=True, slots=True)
class CardMonthlyState:
    """Financial state of a credit card for one month."""

    card: CreditCard
    opening_balance: Amount
    charges: Amount
    payment_received: Amount
    monthly_interest: Amount
    closing_balance: Amount
    minimum_payment: Amount  # max(£25, interest + 1% of balance)
    payment_date: int | None
    # The part of `charges` that is emergency cash drawn into the bank.
    emergency_draws: Amount = Amount(pence=0)


def calculate_card_monthly_state(
    *,
    card: CreditCard,
    opening_balance_pence: int,
    bills: list[Bill],
    draws: Iterable[CardDraw] = (),
) -> CardMonthlyState:
    """Calculate one month's financial state for a card.

    Args:
        card: The credit card entity (contains APR)
        opening_balance_pence: Balance at start of month in pence
        bills: All bills for the month (used to find charges and payments)
        draws: The month's emergency card draws; each is a charge on its card
    """
    draws_pence = draw_charges_pence(draws, card_id=card.id)
    charges_pence = (
        sum(b.amount.pence for b in bills if b.payment_method_id == card.id)
        + draws_pence
    )
    payment_pence = sum(
        b.amount.pence
        for b in bills
        if b.category == "credit_payment" and b.target_card_id == card.id
    )
    interest_pence = monthly_interest_pence(
        card=card,
        opening_balance_pence=opening_balance_pence,
        month_net_pence=charges_pence - payment_pence,
    )

    closing_pence = (
        opening_balance_pence + charges_pence - payment_pence + interest_pence
    )

    if opening_balance_pence > 0:
        if card.minimum_payment_pence is not None:
            minimum_pence = card.minimum_payment_pence
        elif card.minimum_payment_percent:
            # Per-card calibrated percentage (no fixed floor - some cards sit below £25)
            minimum_pence = max(
                1, int(opening_balance_pence * card.minimum_payment_percent / 100)
            )
        else:
            # Generic fallback: max(£25, interest + 1% of balance)
            one_percent_pence = int(opening_balance_pence * 0.01)
            minimum_pence = max(
                _MIN_PAYMENT_FLOOR_PENCE, interest_pence + one_percent_pence
            )
    else:
        minimum_pence = 0

    payment_bill = next(
        (
            b
            for b in bills
            if b.category == "credit_payment" and b.target_card_id == card.id
        ),
        None,
    )

    return CardMonthlyState(
        card=card,
        opening_balance=Amount(pence=opening_balance_pence),
        charges=Amount(pence=charges_pence),
        payment_received=Amount(pence=payment_pence),
        monthly_interest=Amount(pence=interest_pence),
        closing_balance=Amount(pence=max(0, closing_pence)),
        minimum_payment=Amount(pence=minimum_pence),
        payment_date=payment_bill.day_of_month if payment_bill else None,
        emergency_draws=Amount(pence=draws_pence),
    )
