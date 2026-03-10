from __future__ import annotations

import logging
import re
from pathlib import PurePosixPath

from bs4 import BeautifulSoup, Tag

from src.bulbapedia.models import BulbapediaCard

logger = logging.getLogger(__name__)

# h2 section headings to exclude (deck composition tables, not the card list)
_EXCLUDED_H2 = frozenset({"deck structure", "deck list", "deck lists"})

# Pokemon energy types — when card_type is one of these, category is "Pokemon"
_POKEMON_TYPES = frozenset({
    "Colorless", "Darkness", "Dragon", "Fairy", "Fighting", "Fire",
    "Grass", "Lightning", "Metal", "Psychic", "Rainbow", "Water",
})

# Trainer type codes from Bulbapedia table images → (category, trainer_subtype)
_TRAINER_TYPE_MAP: dict[str, str] = {
    "T": "Item",
    "I": "Item",
    "T[Su]": "Supporter",
    "Su": "Supporter",
    "St": "Stadium",
    "PT": "Pokémon Tool",
}


def _infer_category(card_type: str, name: str) -> str:
    """Infer card category from the raw card_type value and card name."""
    if card_type in _TRAINER_TYPE_MAP:
        return "Trainer"
    if "energy" in name.lower():
        return "Energy"
    if card_type in _POKEMON_TYPES:
        return "Pokemon"
    # Fallback: if card_type looks like a trainer code, treat as Trainer
    if card_type and card_type not in _POKEMON_TYPES:
        return "Trainer"
    return "Pokemon"


def _infer_trainer_subtype(card_type: str) -> str | None:
    """Map trainer type codes to trainer subtypes."""
    return _TRAINER_TYPE_MAP.get(card_type)


def _extract_regulation_mark(cell: Tag) -> str:
    """Extract regulation mark letter from a table cell.

    The mark is typically an image with alt text like "I", "H", "G".
    """
    img = cell.find("img")
    if img:
        alt = img.get("alt", "").strip()
        if alt:
            return alt
        src = img.get("src", "") or img.get("data-src", "")
        match = re.search(r"RegMark(\w+)\.png", src)
        if match:
            return match.group(1)
    return cell.get_text(strip=True)


def _extract_card_type(cell: Tag) -> str:
    """Extract energy/card type from a table cell.

    Type is stored as an image with alt text like "Grass", "Fire", etc.
    """
    img = cell.find("img")
    if img:
        alt = img.get("alt", "").strip()
        if alt:
            return alt
        src = img.get("src", "") or img.get("data-src", "")
        stem = PurePosixPath(src).stem
        return stem.replace("-attack", "").replace("-", " ")
    return cell.get_text(strip=True)


def _extract_rarity(cell: Tag) -> str | None:
    """Extract rarity code from a table cell.

    Rarity is an image with alt text like "C", "U", "R", "RR", "AR", "SR".
    """
    img = cell.find("img")
    if img:
        alt = img.get("alt", "").strip()
        if alt:
            return alt
        src = img.get("src", "") or img.get("data-src", "")
        match = re.search(r"Rarity[_\s](\w+)\.png", src)
        if match:
            return match.group(1)
    text = cell.get_text(strip=True)
    return text if text and text != "--" else None


# Known Pokémon card title suffixes rendered as logo images on Bulbapedia expansion tables
_CARD_NAME_SUFFIXES = frozenset({
    "V", "VMAX", "VSTAR", "GX", "EX", "ex", "V-UNION", "Tag Team", "LEGEND",
})


def _extract_name_suffix(card_cell: Tag) -> str:
    """Return the suffix from a card name cell, or ''.

    Handles two cases:
    - Logo-image suffixes (V, VMAX, GX, EX …) rendered as <span typeof="mw:File">
    - Plain-text suffixes in <small><b> tags (e.g. [Champion], [Finalist], [Top 4])
    """
    span = card_cell.find("span", attrs={"typeof": lambda v: v and "mw:File" in v})
    if span:
        link = span.find("a")
        if link:
            title = link.get("title", "").strip()
            if title in _CARD_NAME_SUFFIXES:
                return title

    # Plain-text suffix in <small><b> (e.g. tournament promos: [Champion], [Finalist])
    small = card_cell.find("small")
    if small:
        b = small.find("b")
        if b:
            text = b.get_text(strip=True)
            if text:
                return text

    return ""


def _extract_quantity(cell: Tag) -> int | None:
    """Extract quantity from a table cell. E.g. '3x' -> 3."""
    text = cell.get_text(strip=True)
    match = re.search(r"(\d+)", text)
    return int(match.group(1)) if match else None


def _find_header_row(table: Tag) -> tuple[Tag | None, int]:
    """Find the header row in a table — a row of <th> cells
    containing 'No.' and 'Card'.

    Returns (header_row, row_index) or (None, -1).
    """
    rows = table.find_all("tr")
    for i, row in enumerate(rows):
        ths = row.find_all("th")
        if len(ths) < 3:
            continue
        headers = [th.get_text(strip=True).lower() for th in ths]
        has_number = any(h.startswith("no") for h in headers)
        has_card = any("card" in h for h in headers)
        if has_number and has_card:
            return row, i
    return None, -1


def _build_column_map(header_row: Tag) -> tuple[dict[str, int], str]:
    """Map column roles to indices and detect layout (booster/deck)."""
    ths = header_row.find_all("th")
    headers = [th.get_text(strip=True).lower() for th in ths]

    layout = "deck" if "quantity" in headers else "booster"

    mapping: dict[str, int] = {}
    for i, h in enumerate(headers):
        if h.startswith("no"):
            mapping["number"] = i
        elif "mark" in h:
            mapping["mark"] = i
        elif "card" in h:
            mapping["card"] = i
        elif "type" in h:
            mapping["type"] = i
        elif "rarity" in h:
            mapping["rarity"] = i
        elif "quantity" in h:
            mapping["quantity"] = i
        elif "promotion" in h:
            mapping["promotion"] = i
    return mapping, layout


def _find_parent_h2(table: Tag) -> str | None:
    """Find the h2 section heading that contains this table."""
    sibling = table.find_previous_sibling()
    while sibling:
        if isinstance(sibling, Tag) and sibling.name == "h2":
            span = sibling.find("span", class_="mw-headline")
            if span:
                return span.get_text(strip=True)
            return sibling.get_text(strip=True)
        sibling = sibling.find_previous_sibling()
    return None


def _find_section_heading(table: Tag) -> str | None:
    """Find the section heading that labels a card table.

    Checks two sources:
    1. h3 sibling — combined deck pages use h3 > span.mw-headline.
    2. <span id="Set_Name"> in a <td class="roundy"> ancestor or sibling cell —
       ATCG multicol pages embed a named anchor span next to each set symbol.
    """
    # 1. Look for h3 sibling (existing logic for combined deck pages)
    sibling = table.find_previous_sibling()
    while sibling:
        if isinstance(sibling, Tag):
            if sibling.name == "h3":
                span = sibling.find("span", class_="mw-headline")
                if span:
                    return span.get_text(strip=True)
            if sibling.name == "table" or sibling.name in ("h1", "h2"):
                break
        sibling = sibling.find_previous_sibling()

    # 2. Look for <span id="Set_Name"> in roundy ancestor or sibling td
    parent = table.parent
    while parent and isinstance(parent, Tag) and parent.name not in ("html", "body"):
        if parent.name in ("td", "table") and "roundy" in parent.get("class", []):
            span = parent.find("span", id=True)
            if span:
                span_id = span.get("id", "").strip()
                if span_id:
                    return span_id.replace("_", " ")
        elif parent.name == "tr":
            for td in parent.find_all("td", class_="roundy", recursive=False):
                span = td.find("span", id=True)
                if span:
                    span_id = span.get("id", "").strip()
                    if span_id:
                        return span_id.replace("_", " ")
        parent = parent.parent

    return None


def _section_matches_expansion(section_heading: str, expansion_name: str) -> bool:
    """Check if a section heading matches the expansion name."""
    section_lower = section_heading.lower()
    expansion_lower = expansion_name.lower()
    return expansion_lower in section_lower or section_lower in expansion_lower


def _is_header_row(row: Tag) -> bool:
    """Check if a row is a column header row (No., Card, Type, ...)."""
    ths = row.find_all("th")
    cells = row.find_all(["td", "th"])
    if len(ths) != len(cells) or len(ths) < 3:
        return False
    texts = [th.get_text(strip=True).lower() for th in ths]
    return any(t.startswith("no") for t in texts) and any("card" in t for t in texts)


def _find_all_header_indices(table: Tag) -> list[int]:
    """Find indices of all header rows in a table."""
    indices: list[int] = []
    for i, row in enumerate(table.find_all("tr")):
        if _is_header_row(row):
            indices.append(i)
    return indices


def _parse_card_rows(
    rows: list[Tag],
    col_map: dict[str, int],
    layout: str,
    expansion_code: str,
    expansion_name: str,
) -> list[BulbapediaCard]:
    """Parse card data rows using the given column mapping."""
    cards: list[BulbapediaCard] = []

    for row in rows:
        cells = row.find_all(["td", "th"])
        if len(cells) < 3:
            continue

        # Skip section label rows and header rows
        if _is_header_row(row):
            break
        ths_only = row.find_all("th")
        if len(ths_only) == len(cells):
            continue

        # Card number
        num_idx = col_map.get("number", 0)
        if num_idx >= len(cells):
            continue
        collector_number = cells[num_idx].get_text(strip=True)
        if not collector_number:
            continue

        # Card name and detail URL
        card_idx = col_map.get("card", 2)
        if card_idx >= len(cells):
            continue
        card_cell = cells[card_idx]
        link = card_cell.find("a")
        name = link.get_text(strip=True) if link else card_cell.get_text(strip=True)
        suffix = _extract_name_suffix(card_cell)
        if suffix:
            name = f"{name} {suffix}"
        detail_url = link.get("href", "") if link else ""

        # Regulation mark
        mark_idx = col_map.get("mark", 1)
        regulation_mark = ""
        if mark_idx < len(cells):
            regulation_mark = _extract_regulation_mark(cells[mark_idx])

        # Raw card type from table
        type_idx = col_map.get("type", 3)
        raw_card_type = ""
        if type_idx < len(cells):
            raw_card_type = _extract_card_type(cells[type_idx])

        # Infer category and trainer subtype
        category = _infer_category(raw_card_type, name)
        trainer_subtype = _infer_trainer_subtype(raw_card_type) if category == "Trainer" else None
        card_type = raw_card_type if category == "Pokemon" else None

        # Rarity or Quantity
        rarity: str | None = None
        quantity: int | None = None
        if layout == "booster":
            rarity_idx = col_map.get("rarity")
            if rarity_idx is not None and rarity_idx < len(cells):
                rarity = _extract_rarity(cells[rarity_idx])
        else:
            qty_idx = col_map.get("quantity")
            if qty_idx is not None and qty_idx < len(cells):
                quantity = _extract_quantity(cells[qty_idx])

        # Promotion/distribution text (promo sets only)
        distribution: str | None = None
        promo_idx = col_map.get("promotion")
        if promo_idx is not None and promo_idx < len(cells):
            text = cells[promo_idx].get_text(strip=True)
            distribution = text or None

        cards.append(BulbapediaCard(
            category=category,
            name=name,
            expansion_code=expansion_code,
            expansion_name=expansion_name,
            detail_url=detail_url,
            regulation_mark=regulation_mark,
            collector_number=collector_number,
            card_type=card_type,
            rarity=rarity,
            quantity=quantity,
            trainer_subtype=trainer_subtype,
            distribution=distribution,
        ))

    return cards


def _parse_single_table(
    table: Tag,
    expansion_code: str,
    expansion_name: str,
) -> list[BulbapediaCard]:
    """Parse cards from a single table (all sections combined)."""
    sections = _parse_table_sections(table, expansion_code, expansion_name)
    cards: list[BulbapediaCard] = []
    for section_cards in sections:
        cards.extend(section_cards)
    return cards


def _parse_table_sections(
    table: Tag,
    expansion_code: str,
    expansion_name: str,
) -> list[list[BulbapediaCard]]:
    """Parse cards from a table, grouped by section.

    Combined tables (e.g. Set A / Set B) have multiple header rows.
    Returns a list of card lists — one per section.
    """
    all_rows = table.find_all("tr")
    header_indices = _find_all_header_indices(table)

    if not header_indices:
        return []

    sections: list[list[BulbapediaCard]] = []

    for i, hdr_idx in enumerate(header_indices):
        header_row = all_rows[hdr_idx]
        col_map, layout = _build_column_map(header_row)
        if "number" not in col_map or "card" not in col_map:
            continue

        # Data rows: from after this header to before the next header (or end)
        start = hdr_idx + 1
        end = header_indices[i + 1] if i + 1 < len(header_indices) else len(all_rows)
        # Go back further to skip section label rows before next header
        data_rows = all_rows[start:end]

        cards = _parse_card_rows(
            data_rows, col_map, layout, expansion_code, expansion_name,
        )
        if cards:
            sections.append(cards)

    return sections


def _find_card_tables(soup: BeautifulSoup, expansion_name: str) -> list[Tag]:
    """Find the card tables on an expansion page, filtering nested tables."""
    candidates: list[Tag] = []
    for table in soup.find_all("table"):
        if _find_all_header_indices(table):
            candidates.append(table)

    if not candidates:
        return []

    # Filter out parent tables that contain child card tables
    filtered: list[Tag] = []
    for table in candidates:
        has_child = any(
            other is not table and other in table.descendants
            for other in candidates
        )
        if not has_child:
            filtered.append(table)

    tables = filtered if filtered else candidates

    # For combined deck pages with h3 section headings,
    # only keep tables matching the expansion name
    if len(tables) > 1:
        heading_map = [(table, _find_section_heading(table)) for table in tables]
        has_headings = any(h is not None for _, h in heading_map)
        if has_headings:
            matched = [
                table for table, heading in heading_map
                if heading and _section_matches_expansion(heading, expansion_name)
            ]
            if matched:
                tables = matched
                logger.info(
                    "Combined page: matched section '%s' (%d table(s))",
                    expansion_name, len(matched),
                )

    # Filter out tables under excluded h2 sections (e.g. "Deck structure")
    if len(tables) > 1:
        h2_map = [(t, _find_parent_h2(t)) for t in tables]
        non_excluded = [
            t for t, h in h2_map
            if not (h and h.lower() in _EXCLUDED_H2)
        ]
        if non_excluded:
            excluded_count = len(tables) - len(non_excluded)
            if excluded_count:
                logger.info(
                    "Excluded %d table(s) from deck structure sections",
                    excluded_count,
                )
            tables = non_excluded

    return tables


def _deduplicate_cards(cards: list[BulbapediaCard]) -> list[BulbapediaCard]:
    """Remove duplicate cards, keeping the first occurrence.

    Uses collector_number|name|distribution as a composite key so:
    - SR/alternate art cards (same name, different number) are kept distinct
    - Unnumbered promos with same name but different events are kept distinct
    """
    seen: set[str] = set()
    unique: list[BulbapediaCard] = []
    for card in cards:
        key = f"{card.collector_number}|{card.name}|{card.distribution or ''}" \
              if card.collector_number else card.detail_url
        if key not in seen:
            seen.add(key)
            unique.append(card)
    return unique


def parse_card_table(
    html: str,
    expansion_code: str,
    expansion_name: str,
) -> list[BulbapediaCard]:
    """Parse all card tables from an expansion page (flat list)."""
    soup = BeautifulSoup(html, "lxml")
    tables = _find_card_tables(soup, expansion_name)

    if not tables:
        logger.warning("No card table found on page for %s", expansion_code)
        return []

    cards: list[BulbapediaCard] = []
    for table in tables:
        cards.extend(_parse_single_table(table, expansion_code, expansion_name))

    cards = _deduplicate_cards(cards)
    logger.info("Parsed %d cards from %s", len(cards), expansion_code)
    return cards


def parse_card_table_grouped(
    html: str,
    expansion_code: str,
    expansion_name: str,
    marks: list[str],
) -> dict[str, list[BulbapediaCard]]:
    """Parse card tables and group cards by mark code.

    For combined expansions (e.g. AS1a/AS1b), the table has multiple
    sections (Set A / Set B) each with its own header row.
    Returns {mark_code: [cards]} mapping.
    """
    soup = BeautifulSoup(html, "lxml")
    tables = _find_card_tables(soup, expansion_name)

    if not tables:
        logger.warning("No card table found on page for %s", expansion_code)
        return {m: [] for m in marks}

    # Collect all sections across all tables
    all_sections: list[list[BulbapediaCard]] = []
    for table in tables:
        sections = _parse_table_sections(table, expansion_code, expansion_name)
        all_sections.extend(sections)

    # Map sections to marks by order
    result: dict[str, list[BulbapediaCard]] = {}
    for i, mark in enumerate(marks):
        if i < len(all_sections):
            # Update expansion_code on cards to use the mark
            for card in all_sections[i]:
                card.expansion_code = mark
            result[mark] = all_sections[i]
        else:
            result[mark] = []

    # If there are extra sections beyond the marks, append to last mark
    if len(all_sections) > len(marks) and marks:
        for extra in all_sections[len(marks):]:
            for card in extra:
                card.expansion_code = marks[-1]
            result[marks[-1]].extend(extra)

    for mark in result:
        result[mark] = _deduplicate_cards(result[mark])
        logger.info("Parsed %d cards for %s", len(result[mark]), mark)

    return result
