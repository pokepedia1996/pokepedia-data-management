"""Parser for individual Bulbapedia card detail pages.

Extracts detailed card data (HP, attacks, abilities, weakness, resistance,
retreat cost, illustrator, Pokédex data) from wiki card pages like:
  https://bulbapedia.bulbagarden.net/wiki/Meditite_(Stellar_Crown_77)
"""

from __future__ import annotations

import logging
import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from src.bulbapedia.models import Ability, Attack, BulbapediaCard

logger = logging.getLogger(__name__)

_ENERGY_TYPES = frozenset({
    "Colorless", "Darkness", "Dragon", "Fairy", "Fighting", "Fire",
    "Grass", "Lightning", "Metal", "Psychic", "Water",
})

# Japanese/CJK character ranges for filtering
_CJK_RE = re.compile(r"[\u3000-\u9fff\uff00-\uffef]")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_english_text(tag: Tag) -> str:
    """Get text from a tag, excluding Japanese text in div[lang='ja']."""
    ja_div = tag.find("div", lang="ja")
    if ja_div:
        full = tag.get_text(strip=True)
        ja = ja_div.get_text(strip=True)
        return full.replace(ja, "").strip()
    return tag.get_text(strip=True)


def _find_next_roundy(element: Tag) -> Tag | None:
    """Find the next element with class 'roundy' after a heading element."""
    parent = element.find_parent()
    if parent is None:
        return None
    sibling = parent.find_next_sibling()
    while sibling:
        if isinstance(sibling, Tag):
            if sibling.name in ("h2", "h3"):
                break
            if "roundy" in (sibling.get("class") or []):
                return sibling
        sibling = sibling.find_next_sibling()
    return None


def _normalize(text: str) -> str:
    """Normalize whitespace (collapse non-breaking spaces, etc.)."""
    return re.sub(r"\s+", " ", text).strip()


def _find_infobox_value(soup: BeautifulSoup, label: str) -> Tag | None:
    """Find a table cell whose left neighbour matches *label* (case-insensitive).

    Returns the value cell Tag so callers can inspect images, links, etc.
    Handles non-breaking spaces (\\xa0) in cell text.
    """
    label_lower = _normalize(label).lower()
    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])
            if len(cells) >= 2:
                cell_text = _normalize(cells[0].get_text(strip=True)).lower()
                if cell_text == label_lower:
                    return cells[1]
    return None


# ---------------------------------------------------------------------------
# Section parsers
# ---------------------------------------------------------------------------

def _parse_hp(soup: BeautifulSoup) -> int | None:
    cell = _find_infobox_value(soup, "HP")
    if cell:
        text = cell.get_text(strip=True)
        if text.isdigit():
            return int(text)
    return None


def _parse_evolution(
    soup: BeautifulSoup,
) -> tuple[str | None, str | None]:
    """Return (evolution_stage, evolves_from)."""
    evolution_stage: str | None = None
    evolves_from: str | None = None

    cell = _find_infobox_value(soup, "Evolution stage")
    if cell:
        text = cell.get_text(strip=True)
        if "Basic" in text:
            evolution_stage = "Basic"
        elif "Stage 1" in text:
            evolution_stage = "Stage 1"
        elif "Stage 2" in text:
            evolution_stage = "Stage 2"
        elif "MEGA" in text or "Mega" in text:
            evolution_stage = "Mega"

    # Separate infobox row
    evolves_cell = _find_infobox_value(soup, "Evolves from")
    if evolves_cell:
        link = evolves_cell.find("a")
        evolves_from = (
            link.get_text(strip=True) if link
            else evolves_cell.get_text(strip=True)
        )

    # Fallback: "Evolves from X" inside a <small> tag in the evolution cell
    if not evolves_from:
        for small in soup.find_all("small"):
            small_text = small.get_text(strip=True)
            if "evolves from" in small_text.lower():
                link = small.find("a")
                if link:
                    evolves_from = link.get_text(strip=True)
                else:
                    m = re.search(
                        r"Evolves?\s+from\s+(.+)", small_text, re.IGNORECASE,
                    )
                    if m:
                        evolves_from = m.group(1).strip()
                break

    return evolution_stage, evolves_from


# -- Attacks & Abilities ----------------------------------------------------

def _parse_attacks_and_abilities(
    soup: BeautifulSoup,
) -> tuple[list[Attack], list[Ability]]:
    attacks: list[Attack] = []
    abilities: list[Ability] = []

    heading = soup.find("span", id="Card_text")
    if not heading:
        return attacks, abilities

    container = _find_next_roundy(heading)
    if not container or container.name != "div":
        return attacks, abilities

    # Each skill block is a direct child div with "margin" in its style
    blocks = [
        div for div in container.find_all("div", recursive=False)
        if "margin" in (div.get("style") or "")
    ]

    for block in blocks:
        # Skip Pokemon rule boxes (ex rule, V rule, VSTAR Power, etc.)
        smalls = block.find_all("small")
        if smalls and any("rule" in s.get_text().lower() for s in smalls):
            continue

        if block.find("img", alt="Ability") or block.find("a", title="Ability"):
            _parse_single_ability(block, abilities)
        else:
            _parse_single_attack(block, attacks)

    return attacks, abilities


def _parse_single_ability(block: Tag, abilities: list[Ability]) -> None:
    name = ""
    description = ""

    inner_divs = block.find_all("div", recursive=False)
    for div in inner_divs:
        if div.find("img", alt="Ability") or div.find("a", title="Ability"):
            # Header row — extract ability name from a styled sub-div
            for sub in div.find_all("div"):
                if sub.find("img", alt="Ability") or sub.find("a", title="Ability"):
                    continue
                if sub.get("lang") == "ja":
                    continue
                text = _get_english_text(sub)
                if text and len(text) > 0:
                    name = text
                    break
        else:
            text = div.get_text(strip=True)
            if text and len(text) > 3:
                description = text

    if name:
        abilities.append(Ability(
            name=name,
            ability_type="Ability",
            description=description,
        ))


def _parse_single_attack(block: Tag, attacks: list[Attack]) -> None:
    energy_cost: list[str] = []
    name = ""
    damage: str | None = None
    description: str | None = None

    inner_divs = block.find_all("div", recursive=False)
    for div in inner_divs:
        style = div.get("style") or ""

        if "display" in style and "flex" in style:
            # Flex row: energy | name | damage
            children = div.find_all("div", recursive=False)
            for child in children:
                cs = child.get("style") or ""

                if "flex: 0 0 60px" in cs:
                    for img in child.find_all("img"):
                        alt = img.get("alt", "")
                        if alt in _ENERGY_TYPES:
                            energy_cost.append(alt)

                elif "flex: 1" in cs:
                    name = _get_english_text(child)

                elif "flex: 0 0 50px" in cs or "font-size" in cs:
                    text = child.get_text(strip=True)
                    if text:
                        damage = text

        elif "background" in style and "flex" not in style:
            text = div.get_text(strip=True)
            if text:
                description = text

    if name or energy_cost:
        attacks.append(Attack(
            name=name,
            energy_cost=energy_cost,
            damage=damage,
            description=description,
        ))


# -- Trainer info -----------------------------------------------------------

def _parse_trainer_info(
    soup: BeautifulSoup,
) -> tuple[str | None, str | None]:
    """Return (trainer_subtype, effect_text)."""
    trainer_subtype: str | None = None
    effect_text: str | None = None

    # Subtype from infobox link
    for link in soup.find_all("a"):
        href = link.get("href", "")
        text = link.get_text(strip=True)
        if "_card_(TCG)" in href and text in (
            "Item", "Supporter", "Stadium", "Pokémon Tool",
        ):
            trainer_subtype = text
            break

    # Effect text from Card_text section
    heading = soup.find("span", id="Card_text")
    if not heading:
        return trainer_subtype, effect_text

    container = _find_next_roundy(heading)
    if not container:
        return trainer_subtype, effect_text

    texts: list[str] = []
    if container.name == "table":
        for row in container.find_all("tr"):
            row_style = row.get("style") or ""
            if "display:none" in row_style or "display: none" in row_style:
                continue
            for cell in row.find_all("td"):
                text = cell.get_text(strip=True)
                if text and len(text) > 15:
                    # Skip era header labels
                    if re.match(
                        r"(Black\s*&|Sun\s*&|Sword\s*&|Scarlet\s*&|Diamond\s*&|"
                        r"Ruby\s*&|XY|BW|SM|SS|SV).*(print|series)",
                        text, re.IGNORECASE,
                    ):
                        continue
                    texts.append(text)
    elif container.name == "div":
        for div in container.find_all("div", recursive=False):
            text = div.get_text(strip=True)
            if text and len(text) > 15:
                texts.append(text)

    if texts:
        # Deduplicate while preserving order
        seen: set[str] = set()
        unique: list[str] = []
        for t in texts:
            if t not in seen:
                seen.add(t)
                unique.append(t)

        # Filter out conditional template texts (ACE SPEC, Team Plasma, etc.)
        _skip = (
            "ACE SPEC", "Team Plasma", "Prism Star", "{{{",
            "display:none", "flip a coin. If heads, you can do nothing",
        )
        filtered = [
            t for t in unique if not any(s in t for s in _skip)
        ]

        if filtered:
            effect_text = "\n".join(filtered[-2:])

    return trainer_subtype, effect_text


# -- Weakness / Resistance / Retreat ----------------------------------------

def _parse_weakness_resistance_retreat(
    soup: BeautifulSoup,
) -> tuple[dict[str, str] | None, dict[str, str] | None, int | None]:
    """Parse the single-row weakness/resistance/retreat table.

    Bulbapedia uses a single <tr> with 3 <th> cells, each containing:
      <small>label</small><br/> value (images + text)
    """
    weakness: dict[str, str] | None = None
    resistance: dict[str, str] | None = None
    retreat_cost: int | None = None

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all(["td", "th"])
            if len(cells) < 3:
                continue

            # Identify cells by their <small> label text
            label_map: dict[str, Tag] = {}
            for cell in cells:
                small = cell.find("small")
                if small:
                    label = small.get_text(strip=True).lower()
                    label_map[label] = cell

            if "weakness" not in label_map:
                continue

            # Weakness
            weak_cell = label_map["weakness"]
            for img in weak_cell.find_all("img"):
                alt = img.get("alt", "").strip()
                if alt and alt in _ENERGY_TYPES:
                    w_text = weak_cell.get_text(strip=True)
                    mod = re.search(r"[×x](\d+)", w_text)
                    weakness = {
                        "type": alt,
                        "modifier": f"×{mod.group(1)}" if mod else "×2",
                    }
                    break

            # Resistance
            if "resistance" in label_map:
                resist_cell = label_map["resistance"]
                r_text = resist_cell.get_text(strip=True)
                # Remove the "resistance" label from the text
                r_text_clean = r_text.replace(
                    resist_cell.find("small").get_text(strip=True), "",
                ).strip()
                if r_text_clean.lower() not in ("none", "—", "-", ""):
                    for img in resist_cell.find_all("img"):
                        alt = img.get("alt", "").strip()
                        if alt and alt in _ENERGY_TYPES:
                            mod = re.search(r"-(\d+)", r_text)
                            resistance = {
                                "type": alt,
                                "modifier": (
                                    f"-{mod.group(1)}" if mod else "-30"
                                ),
                            }
                            break

            # Retreat cost — count energy images in the cell
            retreat_key = next(
                (k for k in label_map if "retreat" in k), None,
            )
            if retreat_key:
                retreat_cell = label_map[retreat_key]
                imgs = retreat_cell.find_all("img")
                retreat_cost = len(imgs) if imgs else 0

            return weakness, resistance, retreat_cost

    return weakness, resistance, retreat_cost


# -- Illustrator ------------------------------------------------------------

def _parse_illustrator(soup: BeautifulSoup) -> str | None:
    for cell in soup.find_all(["td", "th"]):
        text = cell.get_text()
        if "Illus." not in text or len(text) > 200:
            continue
        # Extract the name that comes right after "Illus."
        m = re.search(r"Illus\.\s*(.+)", text)
        if m:
            name = m.group(1).strip()
            if name:
                return name
    return None


# -- Pokédex ----------------------------------------------------------------

def _parse_pokedex(soup: BeautifulSoup) -> dict[str, Any] | None:
    heading = (
        soup.find("span", id="Pokédex_data")
        or soup.find("span", id="Pok.C3.A9dex_data")
    )
    if not heading:
        for span in soup.find_all("span", class_="mw-headline"):
            if "dex" in span.get_text().lower():
                heading = span
                break
    if not heading:
        return None

    container = _find_next_roundy(heading)
    if not container:
        return None

    pokedex: dict[str, Any] = {}

    # Split text by separator to get labelled chunks
    text = container.get_text(separator="|")
    parts = [p.strip() for p in text.split("|") if p.strip()]

    for i, part in enumerate(parts):
        next_val = parts[i + 1] if i + 1 < len(parts) else ""
        if part == "No." and next_val.isdigit():
            pokedex["number"] = int(next_val)
        elif part == "Height":
            pokedex["height"] = next_val
        elif part == "Weight":
            pokedex["weight"] = next_val

    # Species from "Meditite - Meditate Pokémon"
    for part in parts:
        m = re.search(r"-\s*(.+?)\s*Pok[eé]mon", part)
        if m:
            pokedex["species"] = m.group(1).strip()
            break

    # Pokédex entry — longest English text that isn't a label
    skip_words = {"No.", "Height", "Weight", "Pokémon", "Pok\u00e9mon"}
    for part in parts:
        if len(part) < 40:
            continue
        if any(w in part[:20] for w in skip_words):
            continue
        if _CJK_RE.search(part):
            continue
        pokedex["description"] = part
        break

    return pokedex if pokedex else None


def _parse_japanese_rarity(soup: BeautifulSoup) -> str | None:
    """Extract Japanese rarity from the card infobox (e.g. 'C', 'U', 'R')."""
    cell = _find_infobox_value(soup, "Japanese rarity")
    if cell is None:
        return None
    # Prefer image alt text (e.g. alt="C Rarity" or alt="C")
    img = cell.find("img")
    if img:
        alt = img.get("alt", "").strip()
        if alt:
            # Strip trailing descriptive words if present (e.g. "C Rarity" → "C")
            return alt.split()[0]
    # Fall back to raw text
    text = cell.get_text(strip=True)
    return text if text and text not in {"—", "–", "-", ""} else None


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def parse_card_detail(html: str, card: BulbapediaCard) -> BulbapediaCard:
    """Enrich a BulbapediaCard with data scraped from its detail wiki page.

    Fills in: hp, evolution_stage, evolves_from, attacks, abilities,
    weakness, resistance, retreat_cost, rarity (Japanese fallback),
    illustrator, pokedex, trainer_subtype, effect_text.
    """
    soup = BeautifulSoup(html, "lxml")

    # HP
    hp = _parse_hp(soup)
    if hp is not None:
        card.hp = hp

    # Evolution
    evolution_stage, evolves_from = _parse_evolution(soup)
    if evolution_stage:
        card.evolution_stage = evolution_stage
    if evolves_from:
        card.evolves_from = evolves_from

    # Pokemon: attacks, abilities, weakness/resistance/retreat, Pokédex
    if card.category == "Pokemon":
        attacks, abilities = _parse_attacks_and_abilities(soup)
        if attacks:
            card.attacks = attacks
        if abilities:
            card.abilities = abilities

        weakness, resistance, retreat_cost = (
            _parse_weakness_resistance_retreat(soup)
        )
        if weakness:
            card.weakness = weakness
        if resistance:
            card.resistance = resistance
        if retreat_cost is not None:
            card.retreat_cost = retreat_cost

        pokedex = _parse_pokedex(soup)
        if pokedex:
            card.pokedex = pokedex

    # Trainer: subtype and effect text
    if card.category == "Trainer":
        trainer_subtype, effect_text = _parse_trainer_info(soup)
        if trainer_subtype:
            card.trainer_subtype = trainer_subtype
        if effect_text:
            card.effect_text = effect_text

    # Illustrator (all card types)
    illustrator = _parse_illustrator(soup)
    if illustrator:
        card.illustrator = illustrator

    # Rarity fallback: if no English rarity from the expansion table, use Japanese rarity
    if not card.rarity or card.rarity in {"—", "–"}:
        jp_rarity = _parse_japanese_rarity(soup)
        if jp_rarity:
            card.rarity = jp_rarity

    return card
