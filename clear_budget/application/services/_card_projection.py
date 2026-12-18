"""Card projection helpers - extracted from BudgetService to stay under LOC limit."""

from datetime import date, datetime

from clear_budget.domain.services._prorating import days_in_month
from clear_budget.domain.services._card_live_projection import (
    anchored_month_opening_pence,
    month_to_date_net_pence,
)
from clear_budget.domain.services.card_monthly_calculator import (
    calculate_card_monthly_state,
)
from clear_budget.domain.services.credit_limit_schedule import (
    effective_credit_limit_pence,
)
from clear_budget.domain.value_objects.year_month import YearMonth


def card_openings_at(
    payment_method_repo, get_month_summary, *, month: YearMonth, today_ym: YearMonth
) -> dict[int, int]:
    """Opening balance per active card at the start of ``month``, in pence.

    Chains calculate_card_monthly_state month by month from today's anchored
    opening, so the per-card panels, the projection strip and the month graph
    all start a month from the SAME figure. Reading the stored balance for a
    future month instead is the bug this exists to prevent: the stored figure
    is as-of the day it was entered, so a month years ahead opened as though
    no intervening payment or interest had ever happened. A month at or
    before the current one returns the anchored opening unchained, since
    there is nothing recorded to chain it from.
    """
    cards = payment_method_repo.get_all_credit_cards(include_inactive=False)
    today_summary = get_month_summary(year_month=today_ym)
    today_bills = list(today_summary.bills)
    balances = {
        card.id: anchored_month_opening_pence(
            card=card,
            bills=today_bills,
            year=today_ym.year,
            month=today_ym.month,
            draws=today_summary.card_draws,
        )
        for card in cards
    }
    cursor = today_ym
    while cursor < month:
        summary = get_month_summary(year_month=cursor)
        bills = list(summary.bills)
        for card in cards:
            state = calculate_card_monthly_state(
                card=card,
                opening_balance_pence=balances[card.id],
                bills=bills,
                draws=summary.card_draws,
            )
            balances[card.id] = state.closing_balance.pence
        cursor = cursor.next_month()
    return balances


def card_available_on_day_pence(
    payment_method_repo,
    get_month_summary,
    *,
    card_id: int,
    year_month: YearMonth,
    day: int,
    today_ym: YearMonth,
    drop_draws: int = 0,
) -> int | None:
    """The credit left on a card at the end of ``day`` in ``year_month``.

    The projected balance that day (the month's opening plus everything that
    has landed by then, emergency draws included) against the limit in force
    that day. ``drop_draws`` takes that many pence of draws back off the
    figure, so an edit to a draw is checked without counting its old self.
    None when the card is not an active card. Never below nothing: a card
    already over its limit has nothing left.
    """
    cards = {
        c.id: c
        for c in payment_method_repo.get_all_credit_cards(include_inactive=False)
    }
    card = cards.get(card_id)
    if card is None:
        return None
    summary = get_month_summary(year_month=year_month)
    bills = list(summary.bills)
    if year_month > today_ym:
        opening = card_openings_at(
            payment_method_repo,
            get_month_summary,
            month=year_month,
            today_ym=today_ym,
        )[card_id]
    else:
        opening = anchored_month_opening_pence(
            card=card,
            bills=bills,
            year=year_month.year,
            month=year_month.month,
            draws=summary.card_draws,
        )
    # A day past the month's end falls on its last day, as everywhere else.
    on_day = date(
        year_month.year,
        year_month.month,
        min(day, days_in_month(year_month.year, year_month.month)),
    )
    balance = (
        opening
        + month_to_date_net_pence(
            card=card, bills=bills, today=on_day, draws=summary.card_draws
        )
        - drop_draws
    )
    limit = effective_credit_limit_pence(card=card, as_of=on_day)
    return max(0, limit - max(0, balance))


def get_card_monthly_states(
    payment_method_repo, get_month_summary, year_month: YearMonth
) -> list:  # pragma: no cover
    """Return CardMonthlyState for each active card for year_month."""
    cards = payment_method_repo.get_all_credit_cards(include_inactive=False)
    now = datetime.now()  # noqa: DTZ005 (app runs on naive local time)
    balances = card_openings_at(
        payment_method_repo,
        get_month_summary,
        month=year_month,
        today_ym=YearMonth(now.year, now.month),
    )
    summary = get_month_summary(year_month=year_month)
    bills = list(summary.bills)
    return [
        calculate_card_monthly_state(
            card=card,
            opening_balance_pence=balances[card.id],
            bills=bills,
            draws=summary.card_draws,
        )
        for card in cards
    ]


def get_card_projection_months(
    payment_method_repo,
    get_month_summary,
    *,
    start_month: YearMonth,
    n_months: int,
) -> list[list]:  # pragma: no cover
    """Return n_months of CardMonthlyState lists starting from start_month.

    Each element is a list of CardMonthlyState (one per active card).
    Balances chain forward correctly.
    """
    cards = payment_method_repo.get_all_credit_cards(include_inactive=False)
    now = datetime.now()  # noqa: DTZ005 (app runs on naive local time)
    balances = card_openings_at(
        payment_method_repo,
        get_month_summary,
        month=start_month,
        today_ym=YearMonth(now.year, now.month),
    )
    results = []
    cursor = start_month
    for _ in range(n_months):
        s = get_month_summary(year_month=cursor)
        bills = list(s.bills)
        month_states = []
        for card in cards:
            state = calculate_card_monthly_state(
                card=card,
                opening_balance_pence=balances[card.id],
                bills=bills,
                draws=s.card_draws,
            )
            balances[card.id] = state.closing_balance.pence
            month_states.append(state)
        results.append(month_states)
        cursor = cursor.next_month()
    return results
