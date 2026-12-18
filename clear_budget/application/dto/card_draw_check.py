"""CardDrawCheck DTO: whether a card can cover an emergency draw."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CardDrawCheck:
    """The card's credit on the draw day, against what the draw needs.

    Attributes:
        available_pence: Credit left on the card at the end of the draw day,
            before this draw
        shortfall_pence: How far the draw exceeds it; 0 when the card covers it
    """

    available_pence: int
    shortfall_pence: int

    @property
    def fits(self) -> bool:
        """Whether the card covers the draw, as a card machine would allow."""
        return self.shortfall_pence == 0
