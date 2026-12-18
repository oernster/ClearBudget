"""An exported month names its emergency card draws, in red.

A draw is inside the plotted balance, where it cannot be told from wages, so
the page lists each one apart. A month with none carries no such section.
"""

from clear_budget.application.dto.projection_month import ProjectionMonth
from clear_budget.application.reporting.month_report import month_report_html
from clear_budget.application.reporting.package_report import (
    build_package,
    month_page_name,
)

_LINE = "Day 12: Cash (emergency draw from Jaja), £200.00"
_DAYS = 31


class _Series:
    def __init__(self) -> None:
        self.label = "Bank balance"
        self.values = tuple(range(100, 100 + _DAYS))


def _month() -> ProjectionMonth:
    return ProjectionMonth(
        year=2027,
        month=1,
        label="January 2027",
        opening_pence=100_000,
        closing_pence=120_000,
        low_pence=40_000,
        low_day=18,
        income_pence=200_000,
        bank_bills_pence=180_000,
        floor_pence=0,
    )


def test_a_month_with_draws_lists_them_in_the_red_section() -> None:
    html = month_report_html(
        title="T", subtitle="S", series=[_Series()], draw_lines=(_LINE,)
    )
    assert '<section class="card-draws">' in html
    assert "<li>Day 12: Cash (emergency draw from Jaja), £200.00</li>" in html


def test_a_month_without_draws_has_no_section() -> None:
    html = month_report_html(title="T", subtitle="S", series=[_Series()])
    assert 'class="card-draws"' not in html


def test_a_draw_line_cannot_inject_markup() -> None:
    html = month_report_html(
        title="T", subtitle="S", series=[_Series()], draw_lines=("<b>x</b>",)
    )
    assert "<b>x</b>" not in html


def test_a_package_page_lists_its_month_draws() -> None:
    files = build_package(
        title="T",
        months=[_month()],
        series_by_month={(2027, 1): [_Series()]},
        draw_lines_by_month={(2027, 1): (_LINE,)},
    )
    page = {f.name: f.html for f in files}[month_page_name(2027, 1)]
    assert 'class="card-draws"' in page
