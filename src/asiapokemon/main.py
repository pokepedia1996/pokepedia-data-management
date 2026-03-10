from __future__ import annotations

import argparse
import logging
import signal
import sys

from src.asiapokemon import config
from src.asiapokemon.client import ScraperClient
from src.asiapokemon.models import Card, Expansion
from src.asiapokemon.parsers.card_detail import parse_card_detail
from src.asiapokemon.parsers.card_list import parse_card_list
from src.asiapokemon.parsers.expansion_list import parse_expansions
from src.asiapokemon.storage import ProgressTracker, save_expansion

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def _fetch_all_expansions(client: ScraperClient) -> list[dict[str, str]]:
    """Fetch all expansions across all pagination pages."""
    all_expansions: list[dict[str, str]] = []
    page = 1
    while True:
        html = client.get_page(config.SEARCH_PAGE_PATH, pageNo=str(page))
        result = parse_expansions(html)
        all_expansions.extend(result["expansions"])
        total_pages = result["total_pages"]
        logger.info(
            "Expansion page %d/%d: found %d expansions",
            page, total_pages, len(result["expansions"]),
        )
        if page >= total_pages:
            break
        page += 1
    return all_expansions


def list_expansions(client: ScraperClient) -> list[dict[str, str]]:
    """Fetch and display all available expansions."""
    expansions = _fetch_all_expansions(client)
    print(f"\nFound {len(expansions)} expansions:\n")
    print(f"{'Code':<10} {'Name':<55} {'Series':<20} {'Release'}")
    print("-" * 100)
    for exp in expansions:
        print(f"{exp['code']:<10} {exp['name']:<55} {exp['series']:<20} {exp['release_date']}")
    return expansions


def scrape_card(client: ScraperClient, card_id: int, expansion_code: str, expansion_name: str) -> Card | None:
    """Scrape a single card detail page."""
    url = f"{config.BASE_URL}{config.DETAIL_PAGE_PATH}{card_id}/"
    try:
        html = client.get(url)
        card = parse_card_detail(html, card_id, expansion_code, expansion_name)
        return card
    except Exception:
        logger.exception("Failed to scrape card %d", card_id)
        return None


def scrape_expansion(
    client: ScraperClient,
    code: str,
    name: str,
    progress: ProgressTracker,
) -> Expansion:
    """Scrape all cards from a single expansion."""
    logger.info("Scraping expansion: %s (%s)", name, code)

    # Collect all card IDs across all pages
    all_card_refs: list[dict] = []
    page = 1

    while True:
        html = client.get_page(config.LIST_PAGE_PATH, expansionCodes=code, pageNo=str(page))
        result = parse_card_list(html)

        all_card_refs.extend(result["cards"])
        total_pages = result["total_pages"]
        total_cards = result["total_cards"]

        logger.info(
            "  Page %d/%d: found %d cards (total so far: %d)",
            page, total_pages, len(result["cards"]), len(all_card_refs),
        )

        if page >= total_pages:
            break
        page += 1

    logger.info("  Collected %d card URLs (expected %d)", len(all_card_refs), total_cards)

    # Scrape each card detail
    cards: list[Card] = []
    for i, card_ref in enumerate(all_card_refs, 1):
        card_id = card_ref["id"]

        if progress.is_card_done(card_id):
            logger.debug("  Skipping already-scraped card %d", card_id)
            continue

        card = scrape_card(client, card_id, code, name)
        if card:
            cards.append(card)
            progress.mark_card_done(card_id)
            logger.info("  [%d/%d] Scraped: %s (ID: %d)", i, len(all_card_refs), card.name, card_id)

        # Save progress periodically
        if i % 10 == 0:
            progress.save()

    expansion = Expansion(code=code, name=name, total_cards=total_cards, cards=cards)
    save_expansion(expansion)
    progress.mark_expansion_done(code)

    logger.info("Completed expansion %s: %d cards scraped", code, len(cards))
    return expansion


def scrape_all(client: ScraperClient, resume: bool = False) -> None:
    """Scrape all available expansions."""
    progress = ProgressTracker()
    if not resume:
        progress.reset()

    # Discover expansions across all pages
    expansion_list = _fetch_all_expansions(client)
    logger.info("Found %d expansions total", len(expansion_list))

    scraped_count = 0

    for exp_info in expansion_list:
        code = exp_info["code"]
        name = exp_info["name"]

        if resume and progress.is_expansion_done(code):
            logger.info("Skipping completed expansion: %s (%s)", name, code)
            continue

        scrape_expansion(client, code, name, progress)
        scraped_count += 1

    logger.info("Done! Scraped %d expansions", scraped_count)


def scrape_single_expansion(client: ScraperClient, code: str) -> None:
    """Scrape a single expansion by code."""
    # Look up expansion name across all pages
    expansion_list = _fetch_all_expansions(client)
    exp_info = next((e for e in expansion_list if e["code"] == code), None)
    name = exp_info["name"] if exp_info else code

    progress = ProgressTracker()
    progress.reset()

    expansion = scrape_expansion(client, code, name, progress)
    logger.info("Done! Scraped %d cards from %s", len(expansion.cards), name)


def main() -> None:
    parser = argparse.ArgumentParser(description="Pokemon TCG Indonesia Card Scraper")
    parser.add_argument("--expansion", "-e", help="Scrape a single expansion by code (e.g. MAAL)")
    parser.add_argument("--list-expansions", "-l", action="store_true", help="List all available expansions")
    parser.add_argument("--resume", "-r", action="store_true", help="Resume a previous interrupted scrape")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")
    args = parser.parse_args()

    setup_logging(args.verbose)

    # Graceful shutdown
    def signal_handler(sig: int, frame: object) -> None:
        logger.info("\nInterrupted! Progress has been saved. Use --resume to continue.")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

    with ScraperClient() as client:
        if args.list_expansions:
            list_expansions(client)
        elif args.expansion:
            scrape_single_expansion(client, args.expansion)
        else:
            scrape_all(client, resume=args.resume)


if __name__ == "__main__":
    main()
