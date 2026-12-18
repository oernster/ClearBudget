"""The first-month control the Bill and Income dialogs share.

The mirror of each dialog's "ends (set a final month)" box. Unticked, nothing
changes from before: a new entry starts in the month being viewed and an
edit keeps the start it has. Ticked, the entry starts in the month chosen,
earlier or later than the one on screen. One home, so the two dialogs word
and behave alike.
"""

from clear_budget.domain.value_objects.year_month import YearMonth

MONTH_RANGE_REFUSED_TITLE = "Months not accepted"


class StartMonthMixin:
    """Builds, loads and reads `starts_check` with `start_month_edit`.

    The dialog provides `current_month`.
    """

    def _build_start_month(self, layout, *, noun: str) -> None:
        """The box and its month picker, in the dialog's layout."""
        from PySide6.QtCore import QDate
        from PySide6.QtWidgets import QCheckBox, QDateEdit

        self.starts_check = QCheckBox(f"This {noun} starts in a chosen month")
        self.starts_check.setToolTip(
            f"Tick to choose the first month this {noun} appears in. Unticked,"
            f" a new {noun} starts in the month on screen and an edited one"
            " keeps the first month it has."
        )
        layout.addWidget(self.starts_check)
        self.start_month_edit = QDateEdit()
        self.start_month_edit.setCalendarPopup(True)
        self.start_month_edit.setDisplayFormat("MMMM yyyy")
        self.start_month_edit.setDate(
            QDate(self.current_month.year, self.current_month.month, 1)
        )
        self.start_month_edit.setEnabled(False)
        layout.addWidget(self.start_month_edit)
        self.starts_check.toggled.connect(self.start_month_edit.setEnabled)

    def _load_start_month(self, start_ym: YearMonth | None) -> None:
        """Show an entry's first month; an unbounded one leaves the box clear."""
        if start_ym is None:
            return
        from PySide6.QtCore import QDate

        self.starts_check.setChecked(True)
        self.start_month_edit.setDate(QDate(start_ym.year, start_ym.month, 1))

    def _show_start_month(self, visible: bool) -> None:
        """Offer the first month only where it means something."""
        self.starts_check.setVisible(visible)
        self.start_month_edit.setVisible(visible)

    def _chosen_start_month(self) -> YearMonth | None:
        """The first month the user chose; None when the box is clear.

        Reads `isHidden`, never `isVisible`: the form is read after the dialog
        has closed, when every child reports itself invisible.
        """
        if not self.starts_check.isChecked() or self.starts_check.isHidden():
            return None
        chosen = self.start_month_edit.date()
        return YearMonth(year=chosen.year(), month=chosen.month())

    def _refuse_month_range(self, start, end, *, noun: str) -> bool:
        """Refuse a final month before the first; the dialog stays open."""
        from clear_budget.ui.widgets._entry_dialog_rules import month_range_refusal

        refusal = month_range_refusal(start, end, noun=noun)
        if refusal is None:
            return False
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.warning(self, MONTH_RANGE_REFUSED_TITLE, refusal)
        return True
