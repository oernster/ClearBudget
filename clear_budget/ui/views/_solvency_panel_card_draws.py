"""Emergency card draws on the solvency page, marked red like everywhere else.

Two things, both split from the display mixin to keep it under the size cap:

* the month breakdown, rendered as rich text so a draw's own line can be red
  while the rest keep the breakdown's colour (every line is escaped, because
  names are typed by the user);
* the line under the card totals naming what the month's draws put on cards,
  which those totals leave out because they count bills.

The text builders are plain functions so they can be tested without a
QApplication.
"""

from html import escape

from clear_budget.domain.value_objects.amount import Amount


class DrawLine(str):
    """A breakdown line about an emergency card draw; drawn red.

    A `str`, so every caller that joins or compares the lines is unchanged;
    only the renderer asks which kind each one is.
    """

    __slots__ = ()


def breakdown_html(lines, *, danger: str) -> str:
    """The breakdown lines as rich text, each draw line in `danger`."""
    rendered = [
        (
            f"<span style='color:{danger};'>{escape(line)}</span>"
            if isinstance(line, DrawLine)
            else escape(line)
        )
        for line in lines
    ]
    return "<br>".join(rendered)


def card_draws_text(card_draws) -> str | None:
    """'Emergency card draws this month: £206.00'; None when there are none."""
    total = sum(draw.charge_pence for draw in card_draws)
    if not total:
        return None
    return f"Emergency card draws this month: {Amount(pence=total)}"


class SolvencyCardDrawsMixin:
    """Renders the breakdown and the draws line onto the solvency page."""

    def _set_breakdown(self, lines) -> None:
        """Show the breakdown; rich text so a draw line can be red."""
        from PySide6.QtCore import Qt

        from clear_budget.ui import theme

        self.month_breakdown_label.setTextFormat(Qt.TextFormat.RichText)
        self.month_breakdown_label.setText(
            breakdown_html(lines, danger=theme.colours()["danger"])
        )

    def _update_card_draws(self, summary) -> None:
        """Name the month's draws under the card totals; hidden when none."""
        text = card_draws_text(summary.card_draws) if summary else None
        self.card_draws_label.setVisible(text is not None)
        self.card_draws_label.setText(text or "")
