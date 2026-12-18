"""A month refuses an emergency draw its card can no longer cover.

Worked example: card "Jaja" has 500.00 used of a 1,000.00 limit and charges
no interest. Today is 5 December 2026. A recurring 200.00 draw with a 6.00 fee
lands on the 12th.

* December opens at 500.00 with 500.00 left: the draw is made (706.00).
* January opens at 706.00 with 294.00 left: the draw is made (912.00).
* February opens at 912.00 with 88.00 left: a card machine refuses 206.00.
  Nothing reaches the bank, nothing reaches the card, so March opens at
  912.00 again and refuses it again.

A draw that has already happened is never refused: one inside a typed card
balance, one already ticked Received or one in a month already gone.
"""

from dataclasses import replace
from datetime import date

import pytest

from clear_budget.application.services._card_projection import card_openings_at
from clear_budget.domain.entities.bill import Bill
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.year_month import YearMonth
from tests.application.test_card_draws import _add_jaja, _draw

_TODAY = date(2026, 12, 5)
_DECEMBER = YearMonth(2026, 12)
_JANUARY = YearMonth(2027, 1)
_FEBRUARY = YearMonth(2027, 2)
_MARCH = YearMonth(2027, 3)
_NOVEMBER = YearMonth(2026, 11)
_DRAW_PENCE = 20000
_CHARGE_PENCE = 20600
_OPENED_JANUARY = 70600
_OPENED_FEBRUARY = 91200


@pytest.fixture
def svc(budget_service):
    """The shared service with today pinned, so the months stay put."""
    return replace(budget_service, clock=lambda: _TODAY)


def _jaja_drawing_monthly(svc, **card):
    card_id = _add_jaja(svc, interest_rate_apr=0.0, **card)
    draw = svc.add_income(income=_draw(card_id, _DRAW_PENCE))
    return card_id, draw


def _opening(svc, card_id: int, month: YearMonth) -> int:
    return card_openings_at(
        svc.payment_method_repo,
        svc.get_month_summary,
        month=month,
        today_ym=_DECEMBER,
    )[card_id]


class TestTheCardMachineRefuses:
    def test_months_with_credit_left_still_draw(self, svc) -> None:
        _, draw = _jaja_drawing_monthly(svc)
        for month in (_DECEMBER, _JANUARY):
            summary = svc.get_month_summary(year_month=month)
            assert summary.total_income == Amount(pence=_DRAW_PENCE)
            assert summary.refused_draws == ()

    def test_the_month_past_the_limit_refuses_the_draw(self, svc) -> None:
        _, draw = _jaja_drawing_monthly(svc)
        summary = svc.get_month_summary(year_month=_FEBRUARY)
        assert summary.total_income == Amount.zero()
        assert summary.income_sources == ()
        assert summary.card_draws == ()
        assert summary.refused_draws == (draw,)

    def test_a_refused_draw_is_still_listed(self, svc) -> None:
        _, draw = _jaja_drawing_monthly(svc)
        summary = svc.get_month_summary(year_month=_FEBRUARY)
        assert summary.all_income_sources == (draw,)

    def test_the_card_stops_climbing(self, svc) -> None:
        card_id, _ = _jaja_drawing_monthly(svc)
        assert _opening(svc, card_id, _JANUARY) == _OPENED_JANUARY
        assert _opening(svc, card_id, _FEBRUARY) == _OPENED_FEBRUARY
        assert _opening(svc, card_id, _MARCH) == _OPENED_FEBRUARY
        assert _opening(svc, card_id, _MARCH.next_month()) == _OPENED_FEBRUARY

    def test_a_payment_before_the_draw_makes_room(self, svc) -> None:
        card_id = _add_jaja(
            svc, interest_rate_apr=0.0, current_balance_used=Amount(pence=90000)
        )
        draw = svc.add_income(income=_draw(card_id, _DRAW_PENCE))
        assert svc.get_month_summary(year_month=_DECEMBER).refused_draws == (draw,)
        svc.add_bill(
            bill=Bill(
                id=0,
                name="Pay Jaja",
                amount=Amount(pence=30000),
                payment_method_id=1,
                category="credit_payment",
                bill_type="fixed",
                day_of_month=5,
                start_ym=_DECEMBER,
                end_ym=None,
                target_card_id=card_id,
            )
        )
        assert svc.get_month_summary(year_month=_DECEMBER).refused_draws == ()

    def test_a_second_draw_the_same_month_meets_the_first(self, svc) -> None:
        card_id = _add_jaja(svc, interest_rate_apr=0.0)
        first = svc.add_income(income=_draw(card_id, 30000, day_of_month=10))
        second = svc.add_income(income=_draw(card_id, 30000, name="More"))
        summary = svc.get_month_summary(year_month=_DECEMBER)
        assert summary.income_sources == (first,)
        assert summary.refused_draws == (second,)

    def test_a_closed_card_refuses_nothing(self, svc) -> None:
        card_id = _add_jaja(svc, active=0, current_balance_used=Amount(pence=100000))
        draw = svc.add_income(income=_draw(card_id, _DRAW_PENCE))
        assert svc.get_month_summary(year_month=_DECEMBER).income_sources == (draw,)


class TestWhatHasHappenedStands:
    def test_a_draw_inside_a_typed_balance_stands(self, svc) -> None:
        card_id = _add_jaja(svc, current_balance_used=Amount(pence=110000))
        svc.payment_method_repo.set_balance_applied(
            card_id=card_id, year=2026, month=12, day=15
        )
        draw = svc.add_income(income=_draw(card_id, _DRAW_PENCE))
        assert svc.get_month_summary(year_month=_DECEMBER).income_sources == (draw,)

    def test_a_draw_after_a_typed_balance_is_judged(self, svc) -> None:
        card_id = _add_jaja(svc, current_balance_used=Amount(pence=110000))
        svc.payment_method_repo.set_balance_applied(
            card_id=card_id, year=2026, month=12, day=3
        )
        draw = svc.add_income(income=_draw(card_id, _DRAW_PENCE))
        assert svc.get_month_summary(year_month=_DECEMBER).refused_draws == (draw,)

    def test_a_received_draw_stands(self, svc) -> None:
        card_id = _add_jaja(svc, current_balance_used=Amount(pence=100000))
        draw = svc.add_income(income=_draw(card_id, _DRAW_PENCE))
        svc.mark_income_received_for_month(income_id=draw.id, year_month=_DECEMBER)
        (counted,) = svc.get_month_summary(year_month=_DECEMBER).income_sources
        assert counted.id == draw.id

    def test_a_month_already_gone_is_left_as_it_was(self, svc) -> None:
        card_id = _add_jaja(svc, current_balance_used=Amount(pence=100000))
        draw = svc.add_income(income=_draw(card_id, _DRAW_PENCE))
        summary = svc.get_month_summary(year_month=_NOVEMBER)
        assert (summary.income_sources, summary.refused_draws) == ((draw,), ())


class TestTheSaveCheckAgrees:
    def test_a_refused_draw_is_not_taken_back_twice(self, svc) -> None:
        card_id, draw = _jaja_drawing_monthly(svc)
        check = svc.check_card_draw(
            income=draw, year_month=_FEBRUARY, today=_TODAY, replacing=draw
        )
        available = 100000 - _OPENED_FEBRUARY
        assert (check.available_pence, check.fits) == (available, False)
