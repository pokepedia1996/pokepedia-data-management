from __future__ import annotations

import re

from bs4 import BeautifulSoup

# Website uses incorrect codes without the "i" (Indonesian) suffix
_CODE_FIXES = {"AS2D": "AS2Di", "AS3D": "AS3Di", "AS4D": "AS4Di"}

# Sun & Moon era (AS*, AC*) and promos (*-P) don't use " I" suffix
_NO_I_PREFIXES = ("AS", "AC")


def _needs_i_suffix(code: str) -> bool:
    """Check if this expansion code should have the Indonesian ' I' suffix."""
    if any(code.startswith(p) for p in _NO_I_PREFIXES):
        return False
    if "-P" in code:
        return False
    return True


def _parse_max_page(soup: BeautifulSoup) -> int:
    """Extract the highest page number from pagination links."""
    max_page = 1
    for a in soup.find_all("a", href=lambda h: h and "pageNo=" in h):
        match = re.search(r"pageNo=(\d+)", a["href"])
        if match:
            max_page = max(max_page, int(match.group(1)))
    return max_page


def parse_expansions(html: str) -> dict:
    """Parse the card search page to extract expansion codes, names, and pagination.

    The expansion filter is a <ul class="expansionList"> containing <li class="expansion">
    elements, each wrapping an <a> tag with href like:
        /id/card-search/list/?expansionCodes=MAAL

    The link text contains: [series name, expansion name, "Tanggal Penjualan", date]

    Returns dict with keys: expansions (list of dicts), total_pages (int).
    """
    soup = BeautifulSoup(html, "lxml")
    expansions: list[dict[str, str]] = []

    links = soup.find_all("a", href=lambda h: h and "expansionCodes=" in h)
    for link in links:
        href = link["href"]
        code = href.split("expansionCodes=")[1].split("&")[0]
        code = _CODE_FIXES.get(code, code)
        if _needs_i_suffix(code):
            code = code + " I"
        texts = [t.strip() for t in link.stripped_strings]
        # texts = [series, name, "Tanggal Penjualan", date]
        name = texts[1] if len(texts) >= 2 else texts[0] if texts else code
        series = texts[0] if len(texts) >= 2 else ""
        release_date = texts[3] if len(texts) >= 4 else ""

        expansions.append({
            "code": code,
            "name": name,
            "series": series,
            "release_date": release_date,
        })

    total_pages = _parse_max_page(soup)

    return {
        "expansions": expansions,
        "total_pages": total_pages,
    }
