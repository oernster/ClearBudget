"""What the Bill and Income dialogs do with a typed amount; where a new income
starts.

The dialogs read amounts with `float()`: 2.675 was stored as 268p, `inf`
raised an OverflowError out of the OK handler and "1,500" (as the app itself
prints it) was refused silently. They now read through `pence_from_text` and
refuse, with the parser's own message, anything it will not read exactly.

A new income was saved with no start month, so it appeared in every month
before it was added (measured in January 2019). It now starts at the month
being viewed, as a new bill does.

Qt-free: the dialogs' real methods are borrowed onto a plain stand-in whose
"widgets" answer the few calls those methods make (see this package's
docstring), so no QApplication is needed.
"""

from types import SimpleNamespace

import pytest

from clear_budget.domain.value_objects.amount import Amount
from clear_budget.domain.value_objects.year_month import YearMonth
from clear_budget.ui.widgets._entry_dialog_rules import (
    EntryDialogRulesMixin,
    month_range_refusal,
)
from clear_budget.ui.widgets._income_card_draw import IncomeCardDrawMixin
from clear_budget.ui.widgets._start_month_section import StartMonthMixin
from clear_budget.ui.widgets.bill_dialog import BillDialog
from clear_budget.ui.widgets.income_dialog import IncomeDialog

_VIEWED = YearMonth(2019, 1)
_REFUSED = ["", "abc", "nan", "inf", "-5", "0.125", "2.675", "1e19"]


def _text(value: str):
    return SimpleNamespace(text=lambda: value)


def _check(ticked: bool = False):
    return SimpleNamespace(isChecked=lambda: ticked)


def _spin(value: int = 0):
    return SimpleNamespace(value=lambda: value)


def _combo(text: str, data=None):
    return SimpleNamespace(currentText=lambda: text, currentData=lambda: data)


def _starts(chosen: YearMonth | None):
    """A first-month box: ticked on `chosen`; clear when None."""
    return SimpleNamespace(isChecked=lambda: chosen is not None, isHidden=lambda: False)


def _month_picker(chosen: YearMonth | None):
    month = chosen or _VIEWED
    picked = SimpleNamespace(year=lambda: month.year, month=lambda: month.month)
    return SimpleNamespace(date=lambda: picked)


class _IncomeForm(IncomeCardDrawMixin, StartMonthMixin, EntryDialogRulesMixin):
    get_income = IncomeDialog.get_income
    _chosen_end_month = IncomeDialog._chosen_end_month

    def __init__(self, amount: str, income=None, start=None) -> None:
        self.income = income
        self.current_month = _VIEWED
        self.name_edit = _text("New job")
        self.amount_edit = _text(amount)
        self.due_day_spinbox = _spin(25)
        self.ends_check = _check()
        self.one_off_check = _check()
        self.day_fixed_check = _check()
        self.card_draw_check = _check()
        self.card_combo = _combo("")
        self.fee_edit = _text("")
        self.starts_check = _starts(start)
        self.start_month_edit = _month_picker(start)


class _BillForm(StartMonthMixin, EntryDialogRulesMixin):
    get_bill = BillDialog.get_bill
    _chosen_end_month = BillDialog._chosen_end_month
    _internal_category = staticmethod(BillDialog._internal_category)

    def __init__(self, amount: str, start=None) -> None:
        self.bill = None
        self.current_month = _VIEWED
        self.starts_check = _starts(start)
        self.start_month_edit = _month_picker(start)
        self.payment_method_repo = None
        self.name_edit = _text("Rent")
        self.amount_edit = _text(amount)
        self.category_combo = _combo("Housing")
        self.type_combo = _combo("fixed")
        self.day_spin = _spin(1)
        self.payment_method_combo = _combo("Bank Account", 1)
        self.pays_card_combo = _combo("(none)")
        self.month_only_check = _check()
        self.ends_check = _check()
        self.day_fixed_check = _check()


class TestTheAmountIsReadExactly:
    @pytest.mark.parametrize(("typed", "pence"), [("1,500", 150000), ("12.34", 1234)])
    def test_an_income(self, typed: str, pence: int) -> None:
        assert _IncomeForm(typed).get_income().amount == Amount(pence=pence)

    @pytest.mark.parametrize(("typed", "pence"), [("£1,500", 150000), ("0.10", 10)])
    def test_a_bill(self, typed: str, pence: int) -> None:
        assert _BillForm(typed).get_bill().amount == Amount(pence=pence)


class TestARefusedAmountNeverEscapesTheDialog:
    @pytest.mark.parametrize("typed", _REFUSED)
    def test_it_comes_back_as_a_message_to_show(self, typed: str) -> None:
        assert _IncomeForm(typed)._amount_refusal()
        assert _BillForm(typed)._amount_refusal()

    @pytest.mark.parametrize("typed", _REFUSED)
    def test_nothing_is_built_from_it(self, typed: str) -> None:
        assert _IncomeForm(typed).get_income() is None
        assert _BillForm(typed).get_bill() is None

    def test_a_readable_amount_has_no_refusal(self) -> None:
        assert _IncomeForm("1,500")._amount_refusal() is None


class TestWhereANewIncomeStarts:
    def test_at_the_month_being_viewed(self) -> None:
        assert _IncomeForm("10").get_income().start_ym == _VIEWED

    def test_an_edit_keeps_the_start_it_had(self) -> None:
        for start in (None, YearMonth(2018, 6)):
            existing = SimpleNamespace(id=4, start_ym=start)
            assert _IncomeForm("10", existing).get_income().start_ym == start

    def test_a_new_bill_still_starts_there_too(self) -> None:
        assert _BillForm("10").get_bill().start_ym == _VIEWED


class TestAChosenFirstMonth:
    """Ticking "starts in a chosen month" sets the start, either way in time."""

    @pytest.mark.parametrize("chosen", [YearMonth(2019, 4), YearMonth(2018, 11)])
    def test_a_new_income_starts_there(self, chosen: YearMonth) -> None:
        assert _IncomeForm("10", start=chosen).get_income().start_ym == chosen

    def test_an_edited_income_moves_to_it(self) -> None:
        existing = SimpleNamespace(id=4, start_ym=None)
        chosen = YearMonth(2019, 3)
        form = _IncomeForm("10", existing, start=chosen)
        assert form.get_income().start_ym == chosen

    def test_a_new_bill_starts_there(self) -> None:
        chosen = YearMonth(2019, 6)
        assert _BillForm("10", start=chosen).get_bill().start_ym == chosen

    def test_a_hidden_box_chooses_nothing(self) -> None:
        form = _IncomeForm("10", start=YearMonth(2019, 6))
        form.starts_check = SimpleNamespace(
            isChecked=lambda: True, isHidden=lambda: True
        )
        assert form.get_income().start_ym == _VIEWED


class TestTheMonthsMustBeInOrder:
    def test_an_end_before_the_start_is_refused(self) -> None:
        refusal = month_range_refusal(
            YearMonth(2019, 5), YearMonth(2019, 4), noun="bill"
        )
        assert refusal and "bill cannot end before it starts" in refusal

    @pytest.mark.parametrize(
        ("start", "end"),
        [
            (YearMonth(2019, 4), YearMonth(2019, 4)),
            (None, YearMonth(2019, 4)),
            (YearMonth(2019, 4), None),
        ],
    )
    def test_any_other_pair_stands(self, start, end) -> None:
        assert month_range_refusal(start, end, noun="income") is None
