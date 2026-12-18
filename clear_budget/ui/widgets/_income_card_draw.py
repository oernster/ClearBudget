"""The emergency card draw section of the income dialog.

Cash taken out on a credit card and paid into the bank is income to the bank
and a charge on the card. This section names the card, takes the optional fee
the provider charges and refuses a draw the card could not cover on its day,
as a card machine would. Split from the dialog to keep it under the size cap.

The refusal wording is a plain function so it can be tested without a
QApplication.
"""

from clear_budget.domain.value_objects.amount import Amount
from clear_budget.ui.utils.amount_fields import field_pence

DRAW_REFUSED_TITLE = "Card draw not accepted"
FEE_LABEL = "Card fee"
NO_CARD_TEXT = "Choose the credit card the cash is drawn from."
NO_DAY_TEXT = (
    "A card draw needs the day the cash is drawn, because the card is"
    " charged on that day."
)
NO_ACTIVE_CARDS_TIP = "Add a credit card on the Credit Cards page first."


def draw_refusal_text(*, card_id, day, check, card_name: str) -> str | None:
    """Why the draw cannot be saved, worded for the user; None when it can.

    `check` is the application's CardDrawCheck for the draw; None when there
    was nothing to check against.
    """
    if card_id is None:
        return NO_CARD_TEXT
    if day is None:
        return NO_DAY_TEXT
    if check is not None and not check.fits:
        return (
            f"This draw is {Amount(pence=check.shortfall_pence)} over the"
            f" {Amount(pence=check.available_pence)} credit {card_name} has"
            " left on that day. A card machine would refuse it."
        )
    return None


class IncomeCardDrawMixin:
    """Builds, loads and checks the card draw controls of IncomeDialog.

    The dialog provides `cards` (the active cards), `check_draw` (a callable
    taking the candidate income, answering a CardDrawCheck or None) and the
    usual `amount_edit` and `due_day_spinbox`.
    """

    def _build_card_draw_section(self, layout) -> None:
        """The box, the card list and the fee, in the dialog's layout."""
        from PySide6.QtWidgets import QCheckBox, QLabel, QLineEdit

        from clear_budget.shared.currency import get_symbol
        from clear_budget.ui.widgets.themed_combo_box import ThemedComboBox

        # Its tick fills red, like the day-fixed box: an emergency source of
        # funds is a warning rather than a setting (theme_qss).
        self.card_draw_check = QCheckBox("Drawn from a credit card (emergency funds)")
        self.card_draw_check.setObjectName("CardDrawCheck")
        self.card_draw_check.setToolTip(
            "Tick for cash taken out on a credit card and paid into the bank."
            " The bank receives the amount; the card is charged the amount"
            " plus any fee, on the arrival day."
        )
        layout.addWidget(self.card_draw_check)
        self.card_combo = ThemedComboBox()
        for card in self.cards:
            self.card_combo.addItem(card.name, card.id)
        layout.addWidget(self.card_combo)
        self.fee_label = QLabel(f"{FEE_LABEL} ({get_symbol()}, optional):")
        layout.addWidget(self.fee_label)
        self.fee_edit = QLineEdit()
        layout.addWidget(self.fee_edit)
        if not self.cards:
            self.card_draw_check.setEnabled(False)
            self.card_draw_check.setToolTip(NO_ACTIVE_CARDS_TIP)
        self.card_draw_check.stateChanged.connect(self._apply_card_draw_context)

    def _load_card_draw(self, income) -> None:
        """Show an existing draw's card and fee; a closed card is still named."""
        if not income.is_card_draw:
            return
        self.card_draw_check.setEnabled(True)
        self.card_draw_check.setChecked(True)
        index = self.card_combo.findData(income.source_card_id)
        if index < 0:
            from clear_budget.application.card_draw_text import REMOVED_CARD

            self.card_combo.addItem(REMOVED_CARD.capitalize(), income.source_card_id)
            index = self.card_combo.count() - 1
        self.card_combo.setCurrentIndex(index)
        if income.card_fee.pence:
            self.fee_edit.setText(f"{income.card_fee.pounds:.2f}")

    def _apply_card_draw_context(self) -> None:
        """The card list and the fee appear only for a draw."""
        drawn = self.card_draw_check.isChecked()
        self.card_combo.setVisible(drawn)
        self.fee_label.setVisible(drawn)
        self.fee_edit.setVisible(drawn)

    def _chosen_card_id(self) -> int | None:
        """The card the draw comes from; None when this is not a draw."""
        if not self.card_draw_check.isChecked():
            return None
        return self.card_combo.currentData()

    def _typed_fee(self) -> Amount:
        """The fee box as exact pence, nothing when blank or not a draw."""
        if self._chosen_card_id() is None:
            return Amount.zero()
        return Amount(pence=field_pence(self.fee_edit, label=FEE_LABEL, when_empty=0))

    def _refuse_unreadable_fee(self) -> bool:
        """Say why the fee was refused and keep the dialog open."""
        from clear_budget.shared.errors import InvalidAmountError

        try:
            self._typed_fee()
        except InvalidAmountError as refusal:
            self._refuse_amount(self.fee_edit, refusal)
            return True
        return False

    def _refuse_uncoverable_draw(self, candidate) -> bool:
        """Refuse a draw with no card, no day or more than the card can cover.

        True when it was refused; the dialog stays open as typed.
        """
        if not self.card_draw_check.isChecked():
            return False
        from PySide6.QtWidgets import QMessageBox

        card_id = self._chosen_card_id()
        day = self.due_day_spinbox.value() or None
        check = None
        if card_id is not None and day is not None and candidate is not None:
            check = self.check_draw(candidate)
        refusal = draw_refusal_text(
            card_id=card_id,
            day=day,
            check=check,
            card_name=self.card_combo.currentText(),
        )
        if refusal is None:
            return False
        QMessageBox.warning(self, DRAW_REFUSED_TITLE, refusal)
        return True
