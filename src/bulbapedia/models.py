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
class BulbapediaCard:
    """A card entry from a Bulbapedia expansion table.

    Schema aligned with asiapokemon Card. Fields not available from
    Bulbapedia are left as None (omitted from JSON).
    """

    # --- Fields matching asiapokemon schema ---
    category: str                               # "Pokemon" | "Trainer" | "Energy"
    name: str                                   # English card name
    expansion_code: str                         # URL slug, e.g. "First_Impact_(ATCG)"
    expansion_name: str                         # English expansion name
    detail_url: str = ""                        # Relative wiki URL for card page
    regulation_mark: str = ""                   # "I", "H", "G", etc.
    collector_number: str = ""                  # "001/172"
    id: int | None = None                       # Not available from Bulbapedia
    image_url: str | None = None                # Not available
    expansion_mark: str | None = None           # Not available
    hp: int | None = None                       # Not available from table
    card_type: str | None = None                # "Grass", "Fire", etc. (Pokemon only)
    evolution_stage: str | None = None          # Not available
    evolves_from: str | None = None             # Not available
    abilities: list[Ability] = field(default_factory=list)
    attacks: list[Attack] = field(default_factory=list)
    weakness: dict[str, str] | None = None      # Not available
    resistance: dict[str, str] | None = None    # Not available
    retreat_cost: int | None = None             # Not available
    rarity: str | None = None                   # "C", "U", "R", "RR", etc. (booster packs)
    illustrator: str | None = None              # Not available
    pokedex: dict[str, Any] | None = None       # Not available
    trainer_subtype: str | None = None          # Inferred: "Item", "Supporter", "Stadium", etc.
    effect_text: str | None = None              # Not available

    # --- Bulbapedia-specific extras ---
    quantity: int | None = None                 # Only for starter/tactics decks
    distribution: str | None = None            # Promotion/event text for promo cards

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return {k: v for k, v in d.items() if v is not None}


@dataclass
class BulbapediaExpansion:
    """A complete expansion with card list."""

    code: str               # URL slug identifier (was "slug")
    name: str               # English name
    product_type: str       # "booster", "starter_deck", "promo", etc.
    url: str                # Full wiki URL
    total_cards: int = 0
    cards: list[BulbapediaCard] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "product_type": self.product_type,
            "url": self.url,
            "total_cards": self.total_cards,
            "cards": [c.to_dict() for c in self.cards],
        }
