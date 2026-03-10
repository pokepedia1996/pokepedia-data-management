from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class Attack:
    name: str
    energy_cost: list[str] = field(default_factory=list)
    damage: str | None = None
    description: str | None = None


@dataclass
class Ability:
    name: str
    ability_type: str = ""
    description: str = ""


@dataclass
class Card:
    id: int
    category: str  # "Pokemon" | "Trainer" | "Energy"
    name: str
    image_url: str
    expansion_code: str
    expansion_name: str
    detail_url: str
    regulation_mark: str = ""    # e.g. "H", "I", "J"
    collector_number: str = ""   # e.g. "001/021", "FIG"
    expansion_mark: str = ""     # e.g. "MAAL" (from expansion symbol image)
    hp: int | None = None
    card_type: str | None = None
    evolution_stage: str | None = None
    evolves_from: str | None = None
    abilities: list[Ability] = field(default_factory=list)
    attacks: list[Attack] = field(default_factory=list)
    weakness: dict[str, str] | None = None
    resistance: dict[str, str] | None = None
    retreat_cost: int | None = None
    rarity: str | None = None
    illustrator: str | None = None
    pokedex: dict[str, Any] | None = None
    trainer_subtype: str | None = None
    effect_text: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        # Remove None values for cleaner JSON
        return {k: v for k, v in d.items() if v is not None}


@dataclass
class Expansion:
    code: str
    name: str
    total_cards: int = 0
    cards: list[Card] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "total_cards": self.total_cards,
            "cards": [c.to_dict() for c in self.cards],
        }
