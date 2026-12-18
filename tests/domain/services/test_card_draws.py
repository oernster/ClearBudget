"""Emergency card draws: income to the bank, a charge on the card.

Worked example the feature was specified against: card "Jaja" has 500.00 used
of a 1,000.00 limit. A 200.00 draw with a 6.00 fee on the 12th puts 206.00 on
the card from the 12th; the bank receives 200.00.
"""

from datetime import date

import pytest

from clear_budget.domain.entities.credit_card import CreditCard
from clear_budget.domain.entities.income_source import IncomeSource
from clear_budget.domain.services._card_live_projection import (
    anchored_month_opening_pence,
    calculate_live_card_balance,
    month_to_date_net_pence,
)
from clear_budget.domain.services.card_draws import (
    card_draws_from_income,
    draw_charges_pence,
    draw_shortfall_pence,
)
from clear_budget.domain.services.card_monthly_calculator import (
    calculate_card_monthly_state,
)
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.card_draw import CardDraw
from clear_budget.shared.errors import InvalidCardDrawError, InvalidDueDayError

_JAJA = 7
_DRAW_DAY = 12
_DRAW_PENCE = 20000
_FEE_PENCE = 600
_CHARGE_PENCE = _DRAW_PENCE + _FEE_PENCE


def _card(**overrides) -> CreditCard:
    fields = {
        "id": _JAJA,
        "name": "Jaja",
        "credit_limit": Amount(pence=100000),
        "current_balance_used": Amount(pence=50000),
    }
    fields.update(overrides)
    return CreditCard(**fields)


def _draw_income(**overrides) -> IncomeSource:
    fields = {
        "id": 1,
        "name": "Cash",
        "amount": Amount(pence=_DRAW_PENCE),
        "is_reliable": True,
        "day_of_month": _DRAW_DAY,
        "source_card_id": _JAJA,
        "card_fee": Amount(pence=_FEE_PENCE),
    }
    fields.update(overrides)
    return IncomeSource(**fields)


_DRAWS = (CardDraw(card_id=_JAJA, charge_pence=_CHARGE_PENCE, day=_DRAW_DAY),)


class TestTheIncomeSide:
    def test_a_draw_charges_the_amount_plus_the_fee(self) -> None:
        income = _draw_income()
        assert income.is_card_draw
        assert income.card_charge == Amount(pence=_CHARGE_PENCE)

    def test_ordinary_income_is_no_draw(self) -> None:
        income = _draw_income(source_card_id=None, card_fee=Amount.zero())
        assert not income.is_card_draw

    def test_a_draw_must_name_its_day(self) -> None:
        with pytest.raises(InvalidCardDrawError):
            _draw_income(day_of_month=None)

    def test_only_a_draw_can_carry_a_fee(self) -> None:
        with pytest.raises(InvalidCardDrawError):
            _draw_income(source_card_id=None)


class TestCardDraw:
    def test_needs_a_day(self) -> None:
        with pytest.raises(InvalidCardDrawError):
            CardDraw(card_id=_JAJA, charge_pence=1, day=None)

    def test_refuses_an_impossible_day(self) -> None:
        with pytest.raises(InvalidDueDayError):
            CardDraw(card_id=_JAJA, charge_pence=1, day=40)

    def test_refuses_a_negative_charge(self) -> None:
        with pytest.raises(InvalidCardDrawError):
            CardDraw(card_id=_JAJA, charge_pence=-1, day=1)


class TestDrawArithmetic:
    def test_only_draws_among_the_income_become_card_draws(self) -> None:
        salary = _draw_income(id=2, source_card_id=None, card_fee=Amount.zero())
        assert card_draws_from_income([salary, _draw_income()]) == _DRAWS

    def test_a_whole_month_counts_every_draw_on_the_card(self) -> None:
        other_card = CardDraw(card_id=_JAJA + 1, charge_pence=999, day=1)
        assert draw_charges_pence((*_DRAWS, other_card), card_id=_JAJA) == (
            _CHARGE_PENCE
        )

    def test_a_draw_counts_from_its_day(self) -> None:
        before = draw_charges_pence(_DRAWS, card_id=_JAJA, through_day=_DRAW_DAY - 1)
        on = draw_charges_pence(_DRAWS, card_id=_JAJA, through_day=_DRAW_DAY)
        assert (before, on) == (0, _CHARGE_PENCE)

    def test_shortfall_is_what_the_card_cannot_cover(self) -> None:
        assert draw_shortfall_pence(charge_pence=60600, available_pence=50000) == (
            10600
        )
        assert draw_shortfall_pence(charge_pence=20600, available_pence=50000) == 0


class TestTheCardSide:
    def test_the_month_charges_the_draw_and_names_it(self) -> None:
        state = calculate_card_monthly_state(
            card=_card(), opening_balance_pence=50000, bills=[], draws=_DRAWS
        )
        assert state.charges == Amount(pence=_CHARGE_PENCE)
        assert state.emergency_draws == Amount(pence=_CHARGE_PENCE)
        assert state.closing_balance == Amount(pence=50000 + _CHARGE_PENCE)

    def test_the_live_balance_rises_on_the_draw_day(self) -> None:
        def on(day: int) -> Amount:
            return calculate_live_card_balance(
                card=_card(),
                opening_balance_pence=50000,
                bills=[],
                today=date(2027, 1, day),
                draws=_DRAWS,
            )

        assert on(_DRAW_DAY - 1) == Amount(pence=50000)
        assert on(_DRAW_DAY) == Amount(pence=50000 + _CHARGE_PENCE)

    def test_a_balance_typed_after_the_draw_already_holds_it(self) -> None:
        typed_after = _card(
            current_balance_used=Amount(pence=50000 + _CHARGE_PENCE),
            balance_applied_year=2027,
            balance_applied_month=1,
            balance_applied_day=_DRAW_DAY + 1,
        )
        opening = anchored_month_opening_pence(
            card=typed_after, bills=[], year=2027, month=1, draws=_DRAWS
        )
        assert opening == 50000

    def test_net_movement_counts_the_draw(self) -> None:
        net = month_to_date_net_pence(
            card=_card(), bills=[], today=date(2027, 1, 31), draws=_DRAWS
        )
        assert net == _CHARGE_PENCE
