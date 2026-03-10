from __future__ import annotations

import logging
import re
from urllib.parse import unquote

from bs4 import BeautifulSoup, Tag

logger = logging.getLogger(__name__)


def _find_section_table(heading: Tag) -> Tag | None:
    """Find the first table after a heading element."""
    sibling = heading.find_next_sibling()
    while sibling:
        if isinstance(sibling, Tag):
            if sibling.name == "table":
                return sibling
            # Stop if we hit another heading of same or higher level
            if sibling.name in ("h2", "h3", "h4", "h5"):
                return None
        sibling = sibling.find_next_sibling()
    return None


def _parse_marks(raw_mark: str) -> list[str]:
    """Parse mark codes from the Mark column, stripping region suffix.

    E.g. "AS1a / AS1b" -> ["AS1a", "AS1b"]
         "SC1a I / SC1b I" -> ["SC1a", "SC1b"]
         "S5a I" -> ["S5a"]
         "AC3D" -> ["AC3D"]
    """
    # Split on " / " to handle combined marks
    parts = [p.strip() for p in raw_mark.split("/")]
    marks: list[str] = []
    for part in parts:
        code = part.strip()
        if code:
            marks.append(code)
    return marks


def _parse_table_rows(table: Tag, product_type: str) -> list[dict[str, str]]:
    """Parse rows from a wikitable into expansion entries."""
    entries: list[dict[str, str]] = []
    rows = table.find_all("tr")

    for row in rows[1:]:  # skip header row
        cells = row.find_all("td")
        if len(cells) < 4:
            continue

        # Column 0: Name with link
        link = cells[0].find("a")
        if not link:
            continue
        href = link.get("href", "")
        name = link.get_text(strip=True)

        # Column 1: Indonesian name
        name_id = cells[1].get_text(strip=True)

        # Column 2: Series
        series = cells[2].get_text(strip=True)

        # Column 3: Mark / code
        mark = cells[3].get_text(strip=True)

        # Column 4: Release date (if present)
        release_date = cells[4].get_text(strip=True) if len(cells) > 4 else ""

        # Extract slug from the wiki path
        wiki_path = href if href.startswith("/wiki/") else ""

        entries.append({
            "name": name,
            "name_indonesian": name_id,
            "series": series,
            "mark": mark,
            "marks": _parse_marks(mark),
            "release_date": release_date,
            "wiki_path": wiki_path,
            "product_type": product_type,
        })

    return entries


def parse_index_page(html: str) -> list[dict[str, str]]:
    """Parse the Pokemon in Indonesia wiki page to discover expansion entries.

    Returns a list of dicts with keys:
        name, name_indonesian, series, mark, release_date, wiki_path, product_type
    """
    soup = BeautifulSoup(html, "lxml")
    entries: list[dict[str, str]] = []

    # Find section headings — they're inside <span class="mw-headline">
    # under h4 or h5 tags
    section_map = {
        "Booster Packs": "booster",
        "Starter Decks": "starter_deck",
    }

    for headline_span in soup.find_all("span", class_="mw-headline"):
        text = headline_span.get_text(strip=True)
        if text not in section_map:
            continue

        product_type = section_map[text]
        heading = headline_span.parent  # the h4/h5 element
        if not heading:
            continue

        table = _find_section_table(heading)
        if not table:
            logger.warning("No table found for section: %s", text)
            continue

        rows = _parse_table_rows(table, product_type)
        entries.extend(rows)
        logger.info("Found %d entries in '%s' section", len(rows), text)

    # Promotional cards — listed as "Main article: <link>" rather than a table
    for headline_span in soup.find_all("span", class_="mw-headline"):
        if headline_span.get_text(strip=True) != "Promotional cards":
            continue
        heading = headline_span.parent
        if not heading:
            break
        # Scan siblings until next heading, collecting wiki links
        sibling = heading.find_next_sibling()
        while sibling:
            if isinstance(sibling, Tag):
                if sibling.name in ("h2", "h3", "h4", "h5"):
                    break
                for link in sibling.find_all("a"):
                    href = link.get("href", "")
                    if href.startswith("/wiki/") and "Main_Page" not in href:
                        link_text = link.get_text(strip=True)
                        # Extract promo code from name, e.g. "SM-P Promotional..." -> "SM-P"
                        promo_code = link_text.split(" ")[0] if link_text else ""
                        # Map generic promo names to actual set codes
                        _PROMO_CODE_MAP = {"Promo": "S8a-P"}
                        promo_code = _PROMO_CODE_MAP.get(promo_code, promo_code)
                        entries.append({
                            "name": link_text,
                            "name_indonesian": "",
                            "series": "",
                            "mark": promo_code,
                            "marks": [promo_code] if promo_code else [],
                            "release_date": "",
                            "wiki_path": href,
                            "product_type": "promo",
                        })
            sibling = sibling.find_next_sibling()
        logger.info("Found %d entries in 'Promotional cards' section", sum(1 for e in entries if e["product_type"] == "promo"))
        break

    # Deduplicate by wiki_path — merge marks from duplicate entries
    # (e.g. SVAM, SVAL, SVAW share one wiki page → marks: ["SVAM", "SVAL", "SVAW"])
    seen: dict[str, int] = {}  # wiki_path -> index in unique list
    unique: list[dict[str, str]] = []
    for entry in entries:
        path = entry["wiki_path"]
        if path and path in seen:
            existing = unique[seen[path]]
            for m in entry.get("marks", []):
                if m not in existing["marks"]:
                    existing["marks"].append(m)
        elif path:
            seen[path] = len(unique)
            unique.append(entry)
        else:
            unique.append(entry)

    logger.info("Total unique expansion entries: %d", len(unique))
    return unique
