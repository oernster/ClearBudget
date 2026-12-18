"""The solvency page marks emergency card draws red, as everywhere else.

Worked example: a 200.00 draw from Jaja with a 6.00 fee on the 12th. The
breakdown's line for it names the card and is drawn red; under the card
totals, which count bills, a red line says the draws put 206.00 on cards.

Qt-free: the builders are plain functions over plain data.
"""

from clear_budget.domain.entities.income_source import IncomeSource
from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.card_draw import CardDraw
from clear_budget.ui.views._solvency_panel_card_draws import (
    DrawLine,
    breakdown_html,
    card_draws_text,
)
from clear_budget.ui.views._solvency_panel_narratives import (
    SolvencyPanelNarrativeMixin,
)

_RED = "#f87171"


def _income(name: str, *, card: int | None, day: int) -> IncomeSource:
    return IncomeSource(
        id=day,
        name=name,
        amount=Amount(pence=20000),
        is_reliable=True,
        day_of_month=day,
        source_card_id=card,
        card_fee=Amount(pence=600 if card else 0),
    )


def _timeline():
    return SolvencyPanelNarrativeMixin._build_income_timeline(
        0,
        [_income("Wages", card=None, day=1), _income("Cash", card=3, day=12)],
        [],
        {3: "Jaja"},
    )


def test_the_draw_line_names_its_card_and_is_marked() -> None:
    wages, cash = _timeline()[:2]
    assert not isinstance(wages, DrawLine)
    assert isinstance(cash, DrawLine)
    assert cash.startswith("Day 12: Cash (emergency draw from Jaja, fee £6.00) +")


def test_only_the_draw_line_is_red() -> None:
    html = breakdown_html(_timeline(), danger=_RED)
    assert html.count(f"color:{_RED}") == 1
    assert f"<span style='color:{_RED};'>Day 12: Cash" in html


def test_every_line_is_escaped() -> None:
    html = breakdown_html(["a <b> -> c", DrawLine("<i>")], danger=_RED)
    assert "<b>" not in html and "<i>" not in html
    assert "a &lt;b&gt; -&gt; c" in html


def test_the_draws_line_totals_what_cards_were_charged() -> None:
    draws = (
        CardDraw(card_id=3, charge_pence=20600, day=12),
        CardDraw(card_id=4, charge_pence=1000, day=20),
    )
    assert card_draws_text(draws) == "Emergency card draws this month: £216.00"


def test_a_month_without_draws_has_no_line() -> None:
    assert card_draws_text(()) is None
