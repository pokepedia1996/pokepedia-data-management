from __future__ import annotations

import re

from bs4 import BeautifulSoup


def parse_card_list(html: str) -> dict:
    """Parse a card list page to extract card detail URLs and pagination info.

    Structure:
    - Cards are in <ul> with <li class="card"><a href="/id/card-search/detail/XXXXX/">
    - Total count is in a <div class="searchResultPage"> containing "22buah"
    - Pagination: <p class="resultTotalPages"> contains "/ Total 2 halaman"
    """
    soup = BeautifulSoup(html, "lxml")

    # Extract card IDs and URLs
    cards: list[dict[str, int | str]] = []
    card_links = soup.find_all("a", href=lambda h: h and "/detail/" in h)
    for link in card_links:
        href = link["href"]
        match = re.search(r"/detail/(\d+)/", href)
        if match:
            card_id = int(match.group(1))
            cards.append({"id": card_id, "url": href})

    # Extract total card count
    total_cards = 0
    result_div = soup.find("div", class_="searchResultPage")
    if result_div:
        count_match = re.search(r"(\d+)\s*buah", result_div.get_text())
        if count_match:
            total_cards = int(count_match.group(1))

    # Extract total pages
    total_pages = 1
    total_pages_el = soup.find("p", class_="resultTotalPages")
    if total_pages_el:
        pages_match = re.search(r"Total\s+(\d+)\s+halaman", total_pages_el.get_text())
        if pages_match:
            total_pages = int(pages_match.group(1))

    return {
        "cards": cards,
        "total_cards": total_cards,
        "total_pages": total_pages,
    }
