"""ViewModel for month budget view - manages UI state and signals."""

from PySide6.QtCore import QObject, Signal

from clear_budget.application.dto.month_summary import MonthSummary
from clear_budget.application.services.budget_service import BudgetService
from clear_budget.domain.entities.bill import Bill
from clear_budget.domain.value_objects.bill_amount_change import BillAmountChange
from clear_budget.domain.value_objects.year_month import YearMonth


class MonthViewModel(QObject):
    """Manages state and signals for month budget display."""

    month_changed = Signal(YearMonth)
    month_summary_updated = Signal(MonthSummary)

    def __init__(
        self,
        budget_service: BudgetService,
        current_month: YearMonth | None = None,
    ) -> None:
        """Initialize month view model."""
        from datetime import datetime

        super().__init__()
        self.budget_service = budget_service
        self.current_month = current_month or YearMonth.today()
        # One clock read, so base_month and today cannot straddle midnight.
        now = datetime.now()  # noqa: DTZ005 (app runs on naive local time)
        self.base_month = YearMonth(now.year, now.month)
        self.today = now.date()
        self.month_summary: MonthSummary | None = None
        self.refresh_month_summary()

    def set_month(self, year_month: YearMonth) -> None:
        """Change current month and refresh summary."""
        self.current_month = year_month
        self.month_changed.emit(year_month)
        self.refresh_month_summary()

    def next_month(self) -> None:
        """Move to next month."""
        next_ym = self.current_month.next_month()
        self.set_month(next_ym)

    def previous_month(self) -> None:
        """Move to previous month."""
        prev_ym = self.current_month.previous_month()
        self.set_month(prev_ym)

    def refresh_month_summary(self) -> None:
        """Fetch and emit updated month summary."""
        summary = self.budget_service.get_month_summary(year_month=self.current_month)
        self.month_summary = summary
        self.month_summary_updated.emit(summary)

    def add_bill(
        self,
        *,
        bill: Bill,
        amount_changes: tuple[BillAmountChange, ...] | None = None,
    ) -> Bill:
        """Create a new bill and refresh summary. Returns the persisted bill.

        `amount_changes` is the schedule the bill dialog holds. It is written
        here, before the one refresh, because the schedule is part of what
        this month shows: a change effective from the current month decides
        the figure in the table. None means the caller holds no schedule
        (an inline edit, say) and the stored one is left as it is.
        """
        persisted = self.budget_service.add_bill(bill=bill)
        self._store_amount_changes(persisted.id, amount_changes)
        self.refresh_month_summary()
        return persisted

    def update_bill(
        self,
        *,
        bill: Bill,
        amount_changes: tuple[BillAmountChange, ...] | None = None,
    ) -> None:
        """Update an existing bill and refresh summary.

        The schedule goes in BEFORE the refresh. It used to be written by the
        view after this returned, so the table was drawn from a summary that
        predated it: a change effective from the current month was saved and
        the old amount stayed on screen until something else refreshed.
        """
        self.budget_service.update_bill(bill=bill)
        self._store_amount_changes(bill.id, amount_changes)
        self.refresh_month_summary()

    def _store_amount_changes(
        self, bill_id: int, changes: tuple[BillAmountChange, ...] | None
    ) -> None:
        if changes is not None:
            self.budget_service.set_bill_amount_changes(
                bill_id=bill_id, changes=changes
            )

    def update_bill_for_month(self, *, bill: Bill) -> None:
        """Store per-month override for a bill and refresh summary."""
        self.budget_service.update_bill_for_month(
            bill=bill, year_month=self.current_month
        )
        self.refresh_month_summary()

    def delete_bill(self, *, bill_id: int) -> None:
        """Delete a bill and refresh summary."""
        self.budget_service.delete_bill(bill_id=bill_id)
        self.refresh_month_summary()

    def delete_bills(self, *, bill_ids: list[int]) -> None:
        """Delete multiple bills in one batch then refresh once."""
        for bill_id in bill_ids:
            self.budget_service.delete_bill(bill_id=bill_id)
        self.refresh_month_summary()

    def end_bills(self, *, bill_ids: list[int], last_active_month) -> None:
        """End multiple bills at last_active_month (history-safe delete)."""
        for bill_id in bill_ids:
            self.budget_service.end_bill(
                bill_id=bill_id, last_active_month=last_active_month
            )
        self.refresh_month_summary()

    def set_bill_active(self, *, bill_id: int, active: bool) -> None:
        """Toggle bill active state and refresh summary."""
        self.budget_service.set_bill_active(bill_id=bill_id, active=active)
        self.refresh_month_summary()

    def delete_bill_month_override(self, *, bill_id: int) -> None:
        """Remove the month-only override for a bill, reverting to template."""
        self.budget_service.delete_bill_month_override(
            bill_id=bill_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def skip_bill_for_month(self, *, bill_id: int) -> None:
        """Exclude a bill from the current month's calculations only."""
        self.budget_service.skip_bill_for_month(
            bill_id=bill_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def unskip_bill_for_month(self, *, bill_id: int) -> None:
        """Restore a bill to the current month's calculations."""
        self.budget_service.unskip_bill_for_month(
            bill_id=bill_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def mark_bill_paid_for_month(self, *, bill_id: int) -> None:
        """Mark a bill as paid for the current month and refresh summary."""
        self.budget_service.mark_bill_paid_for_month(
            bill_id=bill_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def unmark_bill_paid_for_month(self, *, bill_id: int) -> None:
        """Unmark a bill as paid for the current month and refresh summary."""
        self.budget_service.unmark_bill_paid_for_month(
            bill_id=bill_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def card_names(self) -> dict[int, str]:
        """Every card's name by id, closed cards included, for draw labels."""
        return self.budget_service.card_names()

    def active_cards(self) -> list:
        """The cards an emergency draw can be taken from."""
        return self.budget_service.get_credit_cards()

    def check_card_draw(self, *, income, replacing=None):
        """Whether the draw's card covers it on its day in the viewed month."""
        return self.budget_service.check_card_draw(
            income=income,
            year_month=self.current_month,
            today=self.today,
            replacing=replacing,
        )

    def add_income(self, *, income):
        """Create a new income source and refresh summary. Returns it persisted."""
        persisted = self.budget_service.add_income(income=income)
        self.refresh_month_summary()
        return persisted

    def update_income(self, *, income) -> None:
        """Update an existing income source and refresh summary."""
        self.budget_service.update_income(income=income)
        self.refresh_month_summary()

    def delete_income(self, *, income_id: int) -> None:
        """Delete an income source and refresh summary."""
        self.budget_service.delete_income(income_id=income_id)
        self.refresh_month_summary()

    def delete_incomes(self, *, income_ids: list[int]) -> None:
        """Delete multiple income sources in one batch then refresh once."""
        for income_id in income_ids:
            self.budget_service.delete_income(income_id=income_id)
        self.refresh_month_summary()

    def end_incomes(self, *, income_ids: list[int], last_active_month) -> None:
        """End multiple income sources at last_active_month (history-safe delete)."""
        for income_id in income_ids:
            self.budget_service.end_income(
                income_id=income_id, last_active_month=last_active_month
            )
        self.refresh_month_summary()

    def add_income_month_extra(self, *, income):
        """Create a one-off income entry for the current month and refresh.

        Returns the persisted entry.
        """
        persisted = self.budget_service.add_income_month_extra(
            income=income, year_month=self.current_month
        )
        self.refresh_month_summary()
        return persisted

    def update_income_month_extra(self, *, income) -> None:
        """Update a one-off income entry for the current month and refresh."""
        self.budget_service.update_income_month_extra(
            income=income, year_month=self.current_month
        )
        self.refresh_month_summary()

    def delete_income_month_extra(self, *, extra_id: int) -> None:
        """Delete a one-off income entry and refresh summary."""
        self.budget_service.delete_income_month_extra(extra_id=extra_id)
        self.refresh_month_summary()

    def convert_income_extra_to_source(self, *, extra_id: int, income):
        """Turn a one-off entry into a recurring income source.

        The two live in different tables, so a conversion is a delete plus an
        add rather than an update. One refresh covers both halves. Returns the
        persisted source.
        """
        self.budget_service.delete_income_month_extra(extra_id=extra_id)
        persisted = self.budget_service.add_income(income=income)
        self.refresh_month_summary()
        return persisted

    def update_income_for_month(self, *, income) -> None:
        """Store per-month override for an income source and refresh summary."""
        self.budget_service.update_income_for_month(
            income=income, year_month=self.current_month
        )
        self.refresh_month_summary()

    def delete_income_month_override(self, *, income_id: int) -> None:
        """Remove an income source's month-only override, back to template."""
        self.budget_service.delete_income_month_override(
            income_id=income_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def skip_income_for_month(self, *, income_id: int) -> None:
        """Exclude an income source from the current month's calculations only."""
        self.budget_service.skip_income_for_month(
            income_id=income_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def unskip_income_for_month(self, *, income_id: int) -> None:
        """Restore an income source to the current month's calculations."""
        self.budget_service.unskip_income_for_month(
            income_id=income_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def mark_income_received_for_month(self, *, income_id: int) -> None:
        """Mark an income source as received for the current month and refresh."""
        self.budget_service.mark_income_received_for_month(
            income_id=income_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def unmark_income_received_for_month(self, *, income_id: int) -> None:
        """Unmark an income source as received for the current month and refresh."""
        self.budget_service.unmark_income_received_for_month(
            income_id=income_id, year_month=self.current_month
        )
        self.refresh_month_summary()

    def mark_income_extra_received(self, *, extra_id: int) -> None:
        """Mark a one-off income entry as received and refresh summary."""
        self.budget_service.mark_income_extra_received(extra_id=extra_id)
        self.refresh_month_summary()

    def unmark_income_extra_received(self, *, extra_id: int) -> None:
        """Unmark a one-off income entry as received and refresh summary."""
        self.budget_service.unmark_income_extra_received(extra_id=extra_id)
        self.refresh_month_summary()
