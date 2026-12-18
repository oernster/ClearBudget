"""Dialog for adding/editing bills."""

from typing import ClassVar

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from clear_budget.domain.entities.bill import Bill
from clear_budget.domain.value_objects.bill_amount_change import BillAmountChange
from clear_budget.domain.value_objects.year_month import YearMonth
from clear_budget.shared.errors import InvalidAmountError
from clear_budget.ui import label_roles
from clear_budget.ui.widgets._bill_amount_changes_section import (
    BillAmountChangesSectionMixin,
)
from clear_budget.ui.widgets._entry_dialog_rules import (
    EntryDialogRulesMixin,
    entry_start_month,
)
from clear_budget.ui.widgets._start_month_section import StartMonthMixin
from clear_budget.ui.widgets.themed_combo_box import ThemedComboBox

# Opened wide enough for the amount-change row (a full month name, an amount
# and the Add button) to sit on one line without anything being squeezed.
_DIALOG_WIDTH_PX = 620
_DIALOG_HEIGHT_PX = 560


class BillDialog(
    StartMonthMixin, EntryDialogRulesMixin, BillAmountChangesSectionMixin, QDialog
):
    """Dialog for creating/editing a bill."""

    CATEGORIES: ClassVar[list[str]] = [
        "housing",
        "utilities",
        "subscriptions",
        "credit_payment",
        "groceries",
        "discretionary",
    ]

    @staticmethod
    def _display_category(internal_name: str) -> str:
        """Convert internal category name to display format (title case)."""
        return internal_name.replace("_", " ").title()

    @staticmethod
    def _internal_category(display_name: str) -> str:
        """Convert display category name to internal format (lowercase, underscores)."""
        return display_name.lower().replace(" ", "_")

    BILL_TYPES: ClassVar[list[str]] = ["fixed", "variable", "expiring"]

    def __init__(
        self,
        parent=None,
        bill: Bill | None = None,
        payment_method_repo=None,
        current_month: YearMonth | None = None,
    ) -> None:
        """Initialize bill dialog."""
        super().__init__(parent)
        self.bill = bill
        self.payment_method_repo = payment_method_repo
        self.current_month = current_month or YearMonth.today()
        # Built before init_ui, which renders the section from this list.
        self._amount_changes: list[BillAmountChange] = []
        self.setWindowTitle("Add Bill" if bill is None else "Edit Bill")
        self.setModal(True)
        # Size only, never position: (100, 100) is a fixed point in the
        # virtual desktop, so it pinned the dialog to one monitor wherever the
        # window that opened it was. Sized alone, Qt centres it on its parent.
        self.resize(_DIALOG_WIDTH_PX, _DIALOG_HEIGHT_PX)
        self.init_ui()
        if bill is not None:
            self.load_bill(bill)
        else:
            self.month_only_check.setToolTip(
                "Add as a one-off bill for this month only; it will not recur"
            )

    def init_ui(self) -> None:
        """Build dialog layout."""
        layout = QVBoxLayout()

        layout.addWidget(QLabel("Bill Name:"))
        self.name_edit = QLineEdit()
        layout.addWidget(self.name_edit)

        from clear_budget.shared.currency import get_symbol

        layout.addWidget(QLabel(f"Amount ({get_symbol()}):"))
        self.amount_edit = QLineEdit()
        layout.addWidget(self.amount_edit)

        layout.addWidget(QLabel("Payment Method:"))
        self.payment_method_combo = ThemedComboBox()
        self._populate_payment_methods()
        layout.addWidget(self.payment_method_combo)

        layout.addWidget(QLabel("Category:"))
        self.category_combo = ThemedComboBox()
        display_categories = [self._display_category(cat) for cat in self.CATEGORIES]
        self.category_combo.addItems(display_categories)
        layout.addWidget(self.category_combo)

        layout.addWidget(QLabel("Type:"))
        self.type_combo = ThemedComboBox()
        self.type_combo.addItems(self.BILL_TYPES)
        layout.addWidget(self.type_combo)

        layout.addWidget(QLabel("Day of Month (0 = N/A):"))
        self.day_spin = QSpinBox()
        self.day_spin.setMinimum(0)
        self.day_spin.setMaximum(31)
        self.day_spin.setValue(0)
        layout.addWidget(self.day_spin)

        # Ticked means the day is fixed in the real world, so Recommendations
        # will never propose retiming this bill. The tick is a warning rather
        # than a setting, which is why it fills red (see theme_qss).
        self.day_fixed_check = QCheckBox("Payment day cannot be moved")
        self.day_fixed_check.setObjectName("DayFixedCheck")
        self.day_fixed_check.setToolTip(
            "Tick when the provider will not move this bill's collection day."
            " The Recommendations page then never suggests retiming it. Most"
            " bills can be moved by asking, so leave this unticked unless you"
            " know the day is fixed."
        )
        layout.addWidget(self.day_fixed_check)

        self.pays_card_label = QLabel("Pays Card:")
        layout.addWidget(self.pays_card_label)
        self.pays_card_combo = ThemedComboBox()
        self.pays_card_combo.addItem("(none)", None)
        if self.payment_method_repo:
            for card in self.payment_method_repo.get_all_credit_cards(
                include_inactive=False
            ):
                self.pays_card_combo.addItem(card.name, card.id)
        layout.addWidget(self.pays_card_combo)

        self._build_start_month(layout, noun="bill")

        self.ends_check = QCheckBox("This bill ends (set a final month)")
        self.ends_check.setToolTip(
            "For subscriptions or credit payments with a final payment. The bill"
            " stops after the chosen month; earlier months stay unchanged."
        )
        layout.addWidget(self.ends_check)
        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("MMMM yyyy")
        self.end_date_edit.setDate(
            QDate(self.current_month.year, self.current_month.month, 1)
        )
        self.end_date_edit.setEnabled(False)
        layout.addWidget(self.end_date_edit)
        self.ends_check.toggled.connect(self.end_date_edit.setEnabled)

        self.month_only_check = QCheckBox("This month only")
        self.month_only_check.setToolTip(
            "Override amount/date for this month; other months unchanged"
        )
        layout.addWidget(self.month_only_check)

        self.month_only_status = QLabel("")
        self.month_only_status.setObjectName(label_roles.NOTE)
        layout.addWidget(self.month_only_status)
        self.month_only_check.stateChanged.connect(self._on_month_only_changed)

        layout.addWidget(self._build_amount_changes_section())

        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("OK")
        cancel_btn = QPushButton("Cancel")
        btn_layout.addWidget(ok_btn)
        btn_layout.addWidget(cancel_btn)
        layout.addLayout(btn_layout)

        self.setLayout(layout)

        ok_btn.clicked.connect(self.accept)
        cancel_btn.clicked.connect(self.reject)
        self.category_combo.currentTextChanged.connect(
            lambda _: self._update_pays_card_visibility()
        )
        self._update_pays_card_visibility()

    def _on_month_only_changed(self) -> None:
        checked = self.month_only_check.isChecked()
        month_str = f"{self.current_month.month}/{self.current_month.year}"
        if not checked:
            self.month_only_status.setText("")
        elif self.bill is None:
            self.month_only_status.setText(
                f"One-off bill for {month_str} only - it will not recur"
            )
        else:
            self.month_only_status.setText(
                f"Changes saved for {month_str} only - template unchanged"
            )
        if self.bill is None:
            # A one-off already ends this month; the end-month row is implied.
            self.ends_check.setEnabled(not checked)
            self.end_date_edit.setEnabled(not checked and self.ends_check.isChecked())
        # A one-off starts in this month and a this-month-only edit leaves the
        # start alone, so in either case a first month has nothing to say.
        self._show_start_month(not checked)

    def _update_pays_card_visibility(self) -> None:
        visible = (
            self._internal_category(self.category_combo.currentText())
            == "credit_payment"
        )
        self.pays_card_label.setVisible(visible)
        self.pays_card_combo.setVisible(visible)

    def _populate_payment_methods(self) -> None:
        self.payment_method_combo.clear()
        self.payment_method_combo.addItem("Bank Account")
        self.payment_method_combo.setItemData(0, 1)
        if self.payment_method_repo:
            for i, card in enumerate(
                self.payment_method_repo.get_all_credit_cards(), start=1
            ):
                self.payment_method_combo.addItem(card.name)
                self.payment_method_combo.setItemData(i, card.id)

    def load_bill(self, bill: Bill) -> None:
        """Load bill data into form."""
        self.name_edit.setText(bill.name)
        # The bill's own amount, not what this month happens to cost: editing a
        # bill viewed after an increase must not write the increased figure back
        # as the base. The increase is shown in the Amount changes section.
        editable_amount = bill.base_amount or bill.amount
        self.amount_edit.setText(f"{editable_amount.pounds:.2f}")

        # Find payment method by ID
        for i in range(self.payment_method_combo.count()):
            if self.payment_method_combo.itemData(i) == bill.payment_method_id:
                self.payment_method_combo.setCurrentIndex(i)
                break

        self.category_combo.setCurrentText(self._display_category(bill.category))
        self.type_combo.setCurrentText(bill.bill_type)
        if bill.day_of_month:
            self.day_spin.setValue(bill.day_of_month)
        self.day_fixed_check.setChecked(bill.day_fixed)
        if bill.target_card_id is not None:
            for i in range(self.pays_card_combo.count()):
                if self.pays_card_combo.itemData(i) == bill.target_card_id:
                    self.pays_card_combo.setCurrentIndex(i)
                    break
        self._update_pays_card_visibility()
        if bill.end_ym is not None:
            self.ends_check.setChecked(True)
            self.end_date_edit.setDate(QDate(bill.end_ym.year, bill.end_ym.month, 1))
        self._load_start_month(bill.start_ym)
        if bill.has_month_override:
            self.month_only_check.setChecked(True)
        self._amount_changes = list(bill.amount_changes)
        self._rebuild_amount_changes_list()

    def accept(self) -> None:
        """Commit a pending amount change, then close.

        An amount typed into the "costs" box and left there was silently
        dropped: the entry only counted once Add had been pressed; nothing
        said so. That reads as the feature not working at all, because the
        figure was on screen when OK was pressed. Pressing OK now means the
        same as pressing Add and then OK.

        A pending entry that will not parse asks whether to save without it.
        It must never just refuse: an OK button that does nothing costs the
        whole edit, not only the change, because the way out of a dialog that
        will not close is to cancel it.
        """
        if self._refuse_unreadable_amount():
            return
        if self._refuse_month_range(
            self._chosen_start_month(), self._chosen_end_month(), noun="bill"
        ):
            return
        if not self._commit_pending_amount_change():
            return
        super().accept()

    def _chosen_end_month(self) -> YearMonth | None:
        """The final month the user named; None when the bill continues."""
        if not self.ends_check.isChecked():
            return None
        end_date = self.end_date_edit.date()
        return YearMonth(end_date.year(), end_date.month())

    def get_bill(self) -> Bill | None:
        """Get bill from form (returns None if invalid)."""
        try:
            name = self.name_edit.text().strip()
            if not name:
                return None

            amount = self._typed_amount()

            # Convert display category back to internal format
            display_category = self.category_combo.currentText()
            category = self._internal_category(display_category)
            bill_type = self.type_combo.currentText()
            day = self.day_spin.value() if self.day_spin.value() > 0 else None

            # Payment method ID
            selected_text = self.payment_method_combo.currentText()
            if selected_text == "Bank Account":
                payment_method_id = 1
            else:
                payment_method_id = self.payment_method_combo.currentData()
                if payment_method_id is None and self.payment_method_repo:
                    cards = self.payment_method_repo.get_all_credit_cards()
                    match = next((c for c in cards if c.name == selected_text), None)
                    payment_method_id = match.id if match else 1

            target_card_id = self.pays_card_combo.currentData()

            # A new bill exists from the month it was created onward unless a
            # first month was chosen. Editing one moves its start only when
            # asked, since that restates what earlier months already reported.
            start_ym = entry_start_month(
                self.bill, self.current_month, self._chosen_start_month()
            )
            end_ym = self._chosen_end_month()
            if self.bill is None and self.month_only_check.isChecked():
                # One-off: scoped to exactly the viewed month.
                start_ym = self.current_month
                end_ym = self.current_month

            return Bill(
                id=self.bill.id if self.bill else 0,
                name=name,
                amount=amount,
                payment_method_id=payment_method_id,
                category=category,
                bill_type=bill_type,
                day_of_month=day,
                start_ym=start_ym,
                end_ym=end_ym,
                active=True,
                target_card_id=target_card_id,
                day_fixed=self.day_fixed_check.isChecked(),
            )
        except (InvalidAmountError, ValueError, AttributeError):
            return None
