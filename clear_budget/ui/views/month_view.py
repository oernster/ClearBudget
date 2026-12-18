"""Month budget view widget - displays bills and income for selected month."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QVBoxLayout,
    QWidget,
)

from clear_budget.ui.utils.format_helpers import (
    MONTH_NAMES,
    apply_nav_label_color,
)
from clear_budget.ui.utils.table_sort import (
    SortState,
    show_sort_indicator,
    sorted_rows,
)
from clear_budget.ui.view_models.month_view_model import MonthViewModel
from clear_budget.ui.views._month_view_apply_prompt import MonthViewApplyPromptMixin
from clear_budget.ui.views._month_view_balance_mixin import MonthViewBalanceMixin
from clear_budget.ui.utils.view_buttons import ring_view_stops
from clear_budget.ui.views._month_view_builders import MonthViewBuilderMixin
from clear_budget.ui.views._month_view_delete_mixin import MonthViewDeleteMixin
from clear_budget.ui.views._month_view_edit_mixin import MonthViewEditMixin
from clear_budget.ui.views._month_view_income_convert import (
    MonthViewIncomeConvertMixin,
)
from clear_budget.ui.views._month_view_table_mixin import (
    _BANK_ACCOUNT_ID,
    COMMITMENT_ROLE,
    MonthViewTableMixin,
)
from clear_budget.ui.widgets.balance_dialog import BalanceDialog
from clear_budget.ui.widgets.bill_dialog import BillDialog
from clear_budget.ui.widgets.income_dialog import IncomeDialog

# What each column of the two tables is ordered by. EVERY column a user can
# click has a key: a heading with none would answer a click by sorting on
# some other column, which reads as the table ignoring the click.
#
# A ticked column reads as "the ticked ones first" when ascending, so the
# key is the negation of the flag rather than the flag.
_BILLS_SORT_KEYS = {
    0: lambda b: b.name.lower(),
    1: lambda b: b.amount.pence,
    2: lambda b: b.category.lower(),
    4: lambda b: b.day_of_month or _NO_DAY_LAST,
    5: lambda b: not b.active,
    6: lambda b: not b.skipped_for_month,
    7: lambda b: not b.paid_for_month,
}
# The payment method is the one column showing something the bill does not
# hold: it stores a method id and the table shows that method's NAME, so the
# ordering is built per sort from the same labels the rows are drawn with.
_BILLS_PAYMENT_METHOD_COLUMN = 3
_INCOME_SORT_KEYS = {
    0: lambda i: i.name.lower(),
    1: lambda i: i.amount.pence,
    2: lambda i: not i.is_reliable,
    3: lambda i: i.day_of_month or _NO_DAY_LAST,
    4: lambda i: not i.active,
    5: lambda i: not i.skipped_for_month,
    6: lambda i: not i.received_for_month,
}
# A row with no day of the month has nothing to order by, so it sits after
# every dated row rather than before the first of the month.
_NO_DAY_LAST = 99
# Bills open on the due day, which is the order the month is lived in;
# income opens on the name, there being no day worth leading with.
_BILLS_DEFAULT_SORT = SortState(column=4)
_INCOME_DEFAULT_SORT = SortState(column=0)


class MonthView(
    MonthViewBalanceMixin,
    MonthViewBuilderMixin,
    MonthViewTableMixin,
    MonthViewEditMixin,
    MonthViewDeleteMixin,
    MonthViewApplyPromptMixin,
    MonthViewIncomeConvertMixin,
    QWidget,
):
    """Displays bills and income for current month in tabular form."""

    def __init__(self, view_model: MonthViewModel) -> None:
        super().__init__()
        self.view_model = view_model
        self.add_bill_btn = self.delete_bill_btn = None
        self.add_income_btn = self.delete_income_btn = None
        self.month_label = self.prev_btn = None
        self.bills_sort = _BILLS_DEFAULT_SORT
        self.income_sort = _INCOME_DEFAULT_SORT
        self.init_ui()
        self.connect_signals()
        self.view_model.refresh_month_summary()

    def init_ui(self) -> None:
        layout = QVBoxLayout()
        prev_btn, next_btn = self._build_header_section(layout)
        self._build_bills_section(layout)
        self._build_income_section(layout)
        self.setLayout(layout)
        self._connect_button_signals(prev_btn, next_btn)

    def connect_signals(self) -> None:
        self.view_model.month_summary_updated.connect(self.update_bills_table)
        self.view_model.month_changed.connect(self._update_month_label)
        self.view_model.month_changed.connect(self._update_prev_btn_state)
        self.bills_table.cellClicked.connect(self._on_bill_cell_clicked)
        self.bills_table.itemChanged.connect(self._on_bill_item_changed)
        self.income_table.cellClicked.connect(self._on_income_cell_clicked)
        self.income_table.itemChanged.connect(self._on_income_item_changed)
        self._update_prev_btn_state(self.view_model.current_month)

    def _update_prev_btn_state(self, year_month) -> None:
        if self.prev_btn:
            self.prev_btn.setEnabled(year_month > self.view_model.base_month)

    def _update_month_label(self, year_month) -> None:
        self.month_label.setText(f"{MONTH_NAMES[year_month.month]} {year_month.year}")
        self.month_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def set_nav_label_color(self, color: str) -> None:
        """Recolour the nav month label to match the Solvency view."""
        apply_nav_label_color(self.month_label, color)

    def restyle(self) -> None:
        """Repaint the row colours set in code after a theme switch."""
        if self.view_model.month_summary:
            self.update_bills_table(self.view_model.month_summary)

    def on_bills_header_click(self, column: int) -> None:
        self.bills_sort = self.bills_sort.toggled(column)
        show_sort_indicator(self.bills_table.horizontalHeader(), self.bills_sort)
        self.view_model.refresh_month_summary()

    def on_income_header_click(self, column: int) -> None:
        self.income_sort = self.income_sort.toggled(column)
        show_sort_indicator(self.income_table.horizontalHeader(), self.income_sort)
        self.view_model.refresh_month_summary()

    def _bills_sort_keys(self, card_map: dict) -> dict:
        """The bill keys, with the payment method read as its shown label."""
        keys = dict(_BILLS_SORT_KEYS)
        keys[_BILLS_PAYMENT_METHOD_COLUMN] = (
            lambda bill: self._get_payment_method_label(
                bill.payment_method_id, card_map
            ).lower()
        )
        return keys

    def _sort_bills(self, bills, card_map: dict) -> list:
        return sorted_rows(bills, self.bills_sort, self._bills_sort_keys(card_map))

    def _sort_income(self, income_sources) -> list:
        return sorted_rows(income_sources, self.income_sort, _INCOME_SORT_KEYS)

    def _get_payment_method_label(self, mid: int, card_map: dict) -> str:
        return "Bank" if mid == _BANK_ACCOUNT_ID else card_map.get(mid, f"Card {mid}")

    def nav_targets(self) -> list:
        """Ordered keyboard-ring stops for this view.

        READING order, which with two stacked trays means the TOP tray first
        and the lower one after it, each left to right as drawn. A ring that
        disagrees with the drawing does not present as a wrong order, it
        presents as a SKIPPED control: the user views past where a button
        visibly is and lands somewhere else entirely.

        The button for the view being shown is not in the list. It is a stop
        that could do nothing, dropped here rather than disabled, because a
        disabled control paints the permanent red ring and would read as
        broken rather than as current.
        """
        # Archive was moved out of the button run to the right-hand group,
        # so the ring has to walk it there. A ring that disagrees with the
        # drawing reads as a SKIPPED control, not as a wrong order.
        others = ring_view_stops(self.view_btns[:-1])
        archive_stop = ring_view_stops(self.view_btns[-1:])
        return [
            self.prev_btn,
            self.next_btn,
            self.load_btn,
            self.save_btn,
            self.budgets_btn,
            self.bank_btn,
            *others,
            *archive_stop,
            self.theme_btn,
            self.info_btn,
            self.edit_balance_btn,
            self.bills_table,
            self.add_bill_btn,
            self.delete_bill_btn,
            self.income_table,
            self.add_income_btn,
            self.delete_income_btn,
        ]

    def on_edit_balance(self) -> None:
        dialog = BalanceDialog(
            self, self.view_model.budget_service.get_bank_balance_pence()
        )
        if (
            dialog.exec() == BalanceDialog.Accepted
            and (pence := dialog.get_balance_pence()) is not None
        ):
            self.view_model.budget_service.set_bank_balance_pence(pence=pence)
            self.view_model.month_summary = (
                self.view_model.budget_service.get_month_summary(
                    year_month=self.view_model.current_month
                )
            )
            self._update_balance_display()
            self.view_model.month_summary_updated.emit(self.view_model.month_summary)

    def on_add_bill(self) -> None:
        dialog = BillDialog(
            self,
            None,
            payment_method_repo=self.view_model.budget_service.payment_method_repo,
            current_month=self.view_model.current_month,
        )
        if dialog.exec() == BillDialog.Accepted and (bill := dialog.get_bill()):
            # The schedule travels with the bill so the view model writes both
            # before its one refresh; written here afterwards, the table was
            # drawn from a summary that did not yet hold the change.
            persisted = self.view_model.add_bill(
                bill=bill, amount_changes=dialog.get_amount_changes()
            )
            self._offer_apply_new_bill(persisted)

    def _get_bill_from_row(self, row: int):
        """The bill a table row stands for; None when the row is not one.

        Every edit and delete path starts here, so a row that is not a bill
        is refused once, in one place. The commitment reminders are the case
        that matters: they carry no bill id, so answering with a bill that
        merely shares an id would edit or delete the wrong thing entirely.
        """
        if row < 0 or not self.view_model.month_summary:
            return None
        item = self.bills_table.item(row, 0)
        if item is None or item.data(COMMITMENT_ROLE):
            return None
        bill_id = item.data(Qt.ItemDataRole.UserRole)
        return next(
            (b for b in self.view_model.month_summary.all_bills if b.id == bill_id),
            None,
        )

    def _get_income_from_row(self, row: int):
        if row < 0 or not self.view_model.month_summary:
            return None
        item = self.income_table.item(row, 0)
        if item is None:
            return None
        iid = item.data(Qt.ItemDataRole.UserRole)
        is_month_only = item.data(Qt.ItemDataRole.UserRole + 1)
        return next(
            (
                i
                for i in self.view_model.month_summary.all_income_sources
                if i.id == iid and i.is_month_only == is_month_only
            ),
            None,
        )

    def _on_bill_row_header_click(self, row: int) -> None:
        if bill := self._get_bill_from_row(row):
            self._edit_bill_dialog(bill)

    def _edit_bill_dialog(self, bill) -> None:
        had_override = bill.has_month_override
        dialog = BillDialog(
            self,
            bill,
            payment_method_repo=self.view_model.budget_service.payment_method_repo,
            current_month=self.view_model.current_month,
        )
        if dialog.exec() == BillDialog.Accepted and (eb := dialog.get_bill()):
            if dialog.month_only_check.isChecked():
                self.view_model.update_bill_for_month(bill=eb)
            else:
                if had_override:
                    self.view_model.delete_bill_month_override(bill_id=eb.id)
                self.view_model.update_bill(
                    bill=eb, amount_changes=dialog.get_amount_changes()
                )
            self._offer_apply_edited_bill(bill, eb)

    def _income_dialog(self, income) -> IncomeDialog:
        """The income dialog, with the cards a draw can come from."""
        return IncomeDialog(
            self,
            income,
            current_month=self.view_model.current_month,
            cards=self.view_model.active_cards(),
            check_draw=lambda candidate: self.view_model.check_card_draw(
                income=candidate, replacing=income
            ),
        )

    def on_add_income(self) -> None:
        dialog = self._income_dialog(None)
        if dialog.exec() == IncomeDialog.Accepted and (inc := dialog.get_income()):
            if dialog.one_off_check.isChecked():
                persisted = self.view_model.add_income_month_extra(income=inc)
            else:
                persisted = self.view_model.add_income(income=inc)
            self._offer_apply_new_income(persisted)

    def _on_income_row_header_click(self, row: int) -> None:
        if inc := self._get_income_from_row(row):
            self._edit_income_dialog(inc)

    def _edit_income_dialog(self, income) -> None:
        had_override = income.has_month_override
        dialog = self._income_dialog(income)
        if dialog.exec() != IncomeDialog.Accepted:
            return
        inc = dialog.get_income()
        if inc is None:
            return
        # The dialog reports the identity the box asks for. The box is only
        # offered on a one-off, so the single mismatch it can produce is a
        # request to promote; there is no demote direction to route.
        if income.is_month_only and not inc.is_month_only:
            if (promoted := self._promote_income(before=income, after=inc)) is None:
                return
            self._offer_apply_edited_income(income, promoted)
            return
        if income.is_month_only:
            self.view_model.update_income_month_extra(income=inc)
        elif dialog.scope_check.isChecked():
            self.view_model.update_income_for_month(income=inc)
        else:
            if had_override:
                self.view_model.delete_income_month_override(income_id=inc.id)
            self.view_model.update_income(income=inc)
        self._offer_apply_edited_income(income, inc)
