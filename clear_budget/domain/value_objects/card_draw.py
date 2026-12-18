"""CardDraw value object: one emergency draw as the card sees it."""

from dataclasses import dataclass

from clear_budget.domain.value_objects.due_day import check_due_day
from clear_budget.shared.errors import InvalidCardDrawError


@dataclass(frozen=True, slots=True)
class CardDraw:
    """Cash drawn from a credit card into the bank, from the card's side.

    The bank side of the same event is an ordinary income; this is the charge
    it puts on the card, which lands on the day the cash is drawn.

    Attributes:
        card_id: The card the cash came from
        charge_pence: What lands on the card (the amount plus any fee)
        day: Day of the month the draw is made, which is when it lands
    """

    card_id: int
    charge_pence: int
    day: int

    def __post_init__(self) -> None:
        """Refuse a missing or impossible day and a charge below nothing."""
        if self.day is None:
            raise InvalidCardDrawError("A card draw needs the day it is drawn.")
        check_due_day(self.day)
        if self.charge_pence < 0:
            raise InvalidCardDrawError("A card draw cannot charge less than nothing.")
