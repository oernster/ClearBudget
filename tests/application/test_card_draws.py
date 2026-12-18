"""Emergency card draws through the budget service, on a real database.

Worked example: card "Jaja" has 500.00 used of a 1,000.00 limit. A 200.00 draw
with a 6.00 fee on the 12th fits (206.00 of 500.00 available); a 600.00 draw
with the same fee is refused, 106.00 over.
"""

from datetime import date

from clear_budget.application.services._card_balance_updates import (
    get_live_card_balance,
    update_card_balances_for_elapsed_dates,
)
from clear_budget.domain.entities.credit_card import CreditCard
from clear_budget.domain.entities.income_source import IncomeSource
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.card_draw import CardDraw
from clear_budget.domain.value_objects.year_month import YearMonth

_JANUARY = YearMonth(2027, 1)
_IN_JANUARY = date(2027, 1, 5)
_BEFORE_JANUARY = date(2026, 12, 18)
_DRAW_DAY = 12
_FEE = Amount(pence=600)


def _add_jaja(svc, **overrides) -> int:
    fields = {
        "id": 0,
        "name": "Jaja",
        "credit_limit": Amount(pence=100000),
        "current_balance_used": Amount(pence=50000),
        "payment_due_day": 28,
    }
    fields.update(overrides)
    return svc.payment_method_repo.add_credit_card(card=CreditCard(**fields)).id


def _draw(card_id: int, pence: int, **overrides) -> IncomeSource:
    fields = {
        "id": 0,
        "name": "Cash",
        "amount": Amount(pence=pence),
        "is_reliable": True,
        "day_of_month": _DRAW_DAY,
        "source_card_id": card_id,
        "card_fee": _FEE,
    }
    fields.update(overrides)
    return IncomeSource(**fields)


class TestTheMonthCarriesItsDraws:
    def test_a_draw_is_income_and_a_card_draw(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        budget_service.add_income(income=_draw(card_id, 20000))
        summary = budget_service.get_month_summary(year_month=_JANUARY)
        assert summary.total_income == Amount(pence=20000)
        assert summary.card_draws == (
            CardDraw(card_id=card_id, charge_pence=20600, day=_DRAW_DAY),
        )

    def test_a_one_off_draw_keeps_its_card_and_fee(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        budget_service.add_income_month_extra(
            income=_draw(card_id, 20000), year_month=_JANUARY
        )
        (extra,) = budget_service.get_month_summary(year_month=_JANUARY).income_sources
        assert (extra.source_card_id, extra.card_fee) == (card_id, _FEE)

    def test_a_skipped_draw_charges_no_card(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        draw = budget_service.add_income(income=_draw(card_id, 20000))
        budget_service.skip_income_for_month(income_id=draw.id, year_month=_JANUARY)
        assert budget_service.get_month_summary(year_month=_JANUARY).card_draws == ()


class TestTheCardIsCharged:
    def test_the_live_balance_rises_from_the_draw_day(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        budget_service.add_income(income=_draw(card_id, 20000))
        (card,) = budget_service.get_credit_cards()

        def on(day: int) -> Amount:
            return get_live_card_balance(
                budget_service.payment_method_repo,
                budget_service.get_month_summary,
                card=card,
                today=date(2027, 1, day),
            )

        assert on(_DRAW_DAY - 1) == Amount(pence=50000)
        assert on(_DRAW_DAY) == Amount(pence=70600)

    def test_the_month_end_fold_keeps_the_draw(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        budget_service.add_income(income=_draw(card_id, 20000))
        update_card_balances_for_elapsed_dates(
            budget_service.payment_method_repo,
            budget_service.get_month_summary,
            today=date(2027, 1, 28),
        )
        (card,) = budget_service.get_credit_cards()
        assert card.current_balance_used == Amount(pence=70600)


class TestTheCardMustCoverTheDraw:
    def test_a_draw_within_the_credit_left_fits(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        check = budget_service.check_card_draw(
            income=_draw(card_id, 20000), year_month=_JANUARY, today=_IN_JANUARY
        )
        assert (check.available_pence, check.shortfall_pence, check.fits) == (
            50000,
            0,
            True,
        )

    def test_a_draw_beyond_the_credit_left_is_refused(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        check = budget_service.check_card_draw(
            income=_draw(card_id, 60000), year_month=_JANUARY, today=_IN_JANUARY
        )
        assert (check.shortfall_pence, check.fits) == (10600, False)

    def test_a_future_month_is_checked_from_the_chained_balance(
        self, budget_service
    ) -> None:
        card_id = _add_jaja(budget_service)
        check = budget_service.check_card_draw(
            income=_draw(card_id, 60000), year_month=_JANUARY, today=_BEFORE_JANUARY
        )
        assert check.shortfall_pence == 10600

    def test_an_edit_is_not_charged_twice(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        saved = budget_service.add_income(income=_draw(card_id, 20000))
        bigger = _draw(card_id, 40000, id=saved.id)
        alone = budget_service.check_card_draw(
            income=bigger, year_month=_JANUARY, today=_IN_JANUARY
        )
        replacing = budget_service.check_card_draw(
            income=bigger, year_month=_JANUARY, today=_IN_JANUARY, replacing=saved
        )
        assert (alone.fits, replacing.fits) == (False, True)

    def test_a_replaced_draw_on_another_card_is_not_taken_back(
        self, budget_service
    ) -> None:
        card_id = _add_jaja(budget_service)
        other = _add_jaja(budget_service, name="Other")
        saved = budget_service.add_income(income=_draw(other, 20000))
        check = budget_service.check_card_draw(
            income=_draw(card_id, 20000),
            year_month=_JANUARY,
            today=_IN_JANUARY,
            replacing=saved,
        )
        assert check.available_pence == 50000

    def test_a_day_past_the_month_end_falls_on_its_last_day(
        self, budget_service
    ) -> None:
        card_id = _add_jaja(budget_service)
        check = budget_service.check_card_draw(
            income=_draw(card_id, 20000, day_of_month=31),
            year_month=YearMonth(2027, 2),
            today=_IN_JANUARY,
        )
        assert check.fits

    def test_ordinary_income_has_nothing_to_check(self, budget_service) -> None:
        income = _draw(0, 20000, source_card_id=None, card_fee=Amount.zero())
        assert (
            budget_service.check_card_draw(
                income=income, year_month=_JANUARY, today=_IN_JANUARY
            )
            is None
        )

    def test_a_closed_card_has_nothing_to_check(self, budget_service) -> None:
        card_id = _add_jaja(budget_service, active=0)
        assert (
            budget_service.check_card_draw(
                income=_draw(card_id, 20000), year_month=_JANUARY, today=_IN_JANUARY
            )
            is None
        )


class TestTheDrawIsNamed:
    def test_closed_cards_still_answer_by_name(self, budget_service) -> None:
        card_id = _add_jaja(budget_service, active=0)
        assert budget_service.card_names() == {card_id: "Jaja"}

    def test_the_month_words_each_draw(self, budget_service) -> None:
        card_id = _add_jaja(budget_service)
        budget_service.add_income(income=_draw(card_id, 20000))
        assert budget_service.card_draw_lines(year_month=_JANUARY) == (
            "Day 12: Cash (emergency draw from Jaja, fee £6.00), £200.00",
        )
