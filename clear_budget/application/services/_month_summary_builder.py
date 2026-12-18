"""Month summary construction for BudgetService - LOC limit split.

Owns one concern: turning a month's bills and income into the MonthSummary
every other calculation reads. The reliable/assumed split lives here because
this is the single place the counted income set is decided, so no downstream
projection can disagree about what it was built from.

The same holds for emergency card draws a card could not cover: a month from
the current one onward refuses them here, once, so the bank, the cards,
Solvency and the graph all read the same refusal.
"""

from clear_budget.application.dto.month_summary import MonthSummary
from clear_budget.domain.services._card_live_projection import (
    anchored_month_opening_pence,
)
from clear_budget.domain.services.card_draw_refusal import refused_draw_positions
from clear_budget.domain.services.card_draws import (
    card_draws_from_income,
    drawing_incomes,
)
from clear_budget.domain.services.card_monthly_calculator import (
    calculate_card_monthly_state,
)
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.year_month import YearMonth

# Bills paid from the bank account rather than from a card.
_BANK_PAYMENT_METHOD_ID = 1


def _excluding(items, refused) -> list:
    """`items` less the refused draws, matched by identity, order kept."""
    return [item for item in items if not any(item is r for r in refused)]


def _assemble(year_month, lists, include_assumed, refused=()) -> MonthSummary:
    """The MonthSummary for `lists`, with `refused` draws counted nowhere."""
    active_bills, all_bills, entered_income, all_income = lists
    income = _excluding(entered_income, refused)
    total_bills_pence = sum(bill.amount.pence for bill in active_bills)
    bank_bills_pence = sum(
        bill.amount.pence
        for bill in active_bills
        if bill.payment_method_id == _BANK_PAYMENT_METHOD_ID
    )
    assumed = [inc for inc in income if not inc.is_reliable]
    counted = income if include_assumed else [i for i in income if i.is_reliable]

    total_income_pence = sum(inc.amount.pence for inc in counted)
    balance_pence = total_income_pence - bank_bills_pence

    return MonthSummary(
        year_month=year_month,
        total_income=Amount(pence=total_income_pence),
        total_bills=Amount(pence=total_bills_pence),
        bank_bills=Amount(pence=bank_bills_pence),
        balance=(
            Amount(pence=balance_pence) if balance_pence >= 0 else Amount(pence=0)
        ),
        bills=tuple(active_bills),
        all_bills=tuple(all_bills),
        income_sources=tuple(counted),
        all_income_sources=tuple(all_income),
        assumed_income_sources=tuple(assumed),
        card_draws=card_draws_from_income(income),
        refused_draws=tuple(refused),
    )


def _standing_positions(draw_incomes, cards, year_month) -> frozenset[int]:
    """Draws that have already happened, so no card can refuse them.

    One ticked Received has happened. So has one dated on or before the day a
    balance was typed for its card this month: the typed figure contains it.
    """
    standing = set()
    for position, income in enumerate(draw_incomes):
        card = cards.get(income.source_card_id)
        typed_after = (
            card is not None
            and card.balance_applied_day is not None
            and (card.balance_applied_year, card.balance_applied_month)
            == (year_month.year, year_month.month)
            and income.day_of_month <= card.balance_applied_day
        )
        if income.received_for_month or typed_after:
            standing.add(position)
    return frozenset(standing)


class MonthSummaryBuilderMixin:
    """Builds the MonthSummary a month's figures are read from."""

    __slots__ = ()

    def get_month_summary(
        self, *, year_month: YearMonth, include_assumed: bool = False
    ) -> MonthSummary:
        """One month's figures, built from reliable income by default.

        Income marked NOT reliable is money the user expects rather than money
        they have. It is excluded from every figure unless `include_assumed`
        asks for it, so nothing in the app is quietly propped up by income
        that may not arrive. It is always carried separately on the summary as
        the gap specification.

        From the current month onward, an emergency draw its card could not
        cover on its day is refused: listed, counted nowhere. A month already
        gone is left as it was.
        """
        lists = self._month_lists(year_month)
        draw_incomes = drawing_incomes(lists[2])
        today = self.clock()
        today_ym = YearMonth(today.year, today.month)
        refused = ()
        if draw_incomes and not year_month < today_ym:
            refused = self._refused_draws(year_month, lists, today_ym)
        return _assemble(year_month, lists, include_assumed, refused)

    def _month_lists(self, year_month: YearMonth) -> tuple[list, list, list, list]:
        """(active bills, all bills, active income, all income) as entered."""
        active_bills = self.bill_repo.list_active_for_month(year_month=year_month)
        all_bills = self.bill_repo.list_active_for_month(
            year_month=year_month, include_inactive=True
        )
        extras = self.income_repo.list_extras_for_month(year_month=year_month)
        income = self.income_repo.list_active_for_month(year_month=year_month) + extras
        all_income = (
            self.income_repo.list_active_for_month(
                year_month=year_month, include_inactive=True
            )
            + extras
        )
        return active_bills, all_bills, income, all_income

    def _refused_draws(self, target: YearMonth, target_lists, today_ym: YearMonth):
        """The draws `target` refuses, judged from today's balances onward.

        Walks month by month from the current one, refusing in each what its
        cards cannot cover, so the opening `target` is judged from already
        leaves out every earlier refusal.
        """
        cards = {
            card.id: card
            for card in self.payment_method_repo.get_all_credit_cards(
                include_inactive=False
            )
        }
        cursor = today_ym
        openings = None
        while True:
            lists = target_lists if cursor == target else self._month_lists(cursor)
            draw_incomes = drawing_incomes(lists[2])
            draws = card_draws_from_income(draw_incomes)
            bills = list(lists[0])
            if openings is None:
                openings = {
                    card_id: anchored_month_opening_pence(
                        card=card,
                        bills=bills,
                        year=cursor.year,
                        month=cursor.month,
                        draws=draws,
                    )
                    for card_id, card in cards.items()
                }
            refused = refused_draw_positions(
                cards=cards,
                openings=openings,
                bills=bills,
                draws=draws,
                year=cursor.year,
                month=cursor.month,
                standing=_standing_positions(draw_incomes, cards, cursor),
            )
            if cursor == target:
                return tuple(draw_incomes[p] for p in sorted(refused))
            made = tuple(d for p, d in enumerate(draws) if p not in refused)
            openings = {
                card_id: calculate_card_monthly_state(
                    card=card,
                    opening_balance_pence=openings[card_id],
                    bills=bills,
                    draws=made,
                ).closing_balance.pence
                for card_id, card in cards.items()
            }
            cursor = cursor.next_month()
