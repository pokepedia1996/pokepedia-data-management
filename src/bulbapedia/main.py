from __future__ import annotations

import argparse
import logging
import signal
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from src.bulbapedia import config
from src.bulbapedia.client import ScraperClient
from src.bulbapedia.models import BulbapediaExpansion
from src.bulbapedia.parsers.card_detail import parse_card_detail
from src.bulbapedia.parsers.expansion_page import parse_card_table, parse_card_table_grouped
from src.bulbapedia.parsers.index_page import parse_index_page
from src.bulbapedia.storage import ProgressTracker, save_expansion

logger = logging.getLogger(__name__)


def setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def list_expansions(client: ScraperClient) -> list[dict[str, str]]:
    """Fetch and display all available expansions."""
    html = client.get_wiki_page(config.INDEX_PAGE_PATH)
    expansions = parse_index_page(html)
    print(f"\nFound {len(expansions)} expansions:\n")
    print(f"{'Type':<14} {'Name':<50} {'Series':<22} {'Mark':<16} {'Release'}")
    print("-" * 120)
    for exp in expansions:
        print(
            f"{exp['product_type']:<14} {exp['name']:<50} "
            f"{exp['series']:<22} {exp['mark']:<16} {exp['release_date']}"
        )
    return expansions


def _code_from_path(wiki_path: str) -> str:
    """Extract expansion code from wiki path. /wiki/Black_%26_White_(ATCG) -> Black_%26_White_(ATCG)"""
    return wiki_path.split("/wiki/", 1)[1] if "/wiki/" in wiki_path else wiki_path


def _scrape_card_details(
    client: ScraperClient,
    cards: list,
    progress: ProgressTracker,
) -> None:
    """Fetch and parse individual card detail pages to enrich card data."""
    total = len(cards)
    session_cache: dict[str, str | None] = {}  # url -> illustrator for this run

    for i, card in enumerate(cards, 1):
        if not card.detail_url:
            continue

        url = card.detail_url

        # URL already fetched this run — copy cached illustrator (handles SR variants
        # that share a detail_url with their base card)
        if url in session_cache:
            if card.illustrator is None:
                card.illustrator = session_cache[url]
            continue

        if progress.is_card_done(url):
            logger.debug("  Skipping already-scraped card %s", card.name)
            session_cache[url] = None
            continue

        try:
            html = client.get_wiki_page(url)
            parse_card_detail(html, card)
            session_cache[url] = card.illustrator
            progress.mark_card_done(url)
            logger.info("  [%d/%d] Scraped: %s", i, total, card.name)
        except Exception:
            session_cache[url] = None
            logger.exception("  [%d/%d] Failed to scrape %s", i, total, card.name)


def scrape_expansion_page(
    client: ScraperClient,
    exp_info: dict[str, str],
    progress: ProgressTracker,
) -> list[BulbapediaExpansion]:
    """Scrape a single expansion page and all card details.

    Returns a list of expansions — one per mark code.
    Combined packs (e.g. AS1a/AS1b) produce multiple expansions.
    """
    wiki_slug = _code_from_path(exp_info["wiki_path"])
    name = exp_info["name"]
    marks = exp_info.get("marks", [])

    # Fallback: use wiki slug as single mark if no marks parsed
    if not marks:
        marks = [wiki_slug]

    logger.info("Scraping expansion: %s (%s)", name, ", ".join(marks))

    html = client.get_wiki_page(exp_info["wiki_path"])

    if len(marks) > 1:
        grouped = parse_card_table_grouped(html, wiki_slug, name, marks)
    else:
        cards = parse_card_table(html, marks[0], name)
        grouped = {marks[0]: cards}

    expansions: list[BulbapediaExpansion] = []

    for mark, cards in grouped.items():
        logger.info("  %s: %d cards, scraping details...", mark, len(cards))
        _scrape_card_details(client, cards, progress)

        expansion = BulbapediaExpansion(
            code=mark,
            name=name,
            product_type=exp_info["product_type"],
            url=config.BASE_URL + exp_info["wiki_path"],
            total_cards=len(cards),
            cards=cards,
        )

        save_expansion(expansion)
        progress.mark_expansion_done(mark)
        logger.info("Completed expansion %s: %d cards scraped", mark, len(cards))
        expansions.append(expansion)

    return expansions


def _expansion_worker(exp_info: dict, progress: ProgressTracker) -> list[BulbapediaExpansion]:
    """Scrape one expansion in its own thread with a dedicated HTTP client."""
    with ScraperClient() as client:
        return scrape_expansion_page(client, exp_info, progress)


def scrape_all(client: ScraperClient, resume: bool = False, workers: int = 1) -> None:
    """Scrape all expansions from the index page."""
    progress = ProgressTracker()
    if not resume:
        progress.reset()

    html = client.get_wiki_page(config.INDEX_PAGE_PATH)
    expansion_list = parse_index_page(html)
    logger.info("Found %d expansions total", len(expansion_list))

    # Build list of expansions to scrape (skip completed ones when resuming)
    todo: list[dict] = []
    for exp_info in expansion_list:
        marks = exp_info.get("marks", [])
        if resume and marks and all(progress.is_expansion_done(m) for m in marks):
            logger.info("Skipping completed expansion: %s (%s)", exp_info["name"], ", ".join(marks))
        else:
            todo.append(exp_info)

    if workers <= 1:
        # Sequential (original behaviour)
        scraped_count = 0
        for exp_info in todo:
            try:
                expansions = scrape_expansion_page(client, exp_info, progress)
                scraped_count += len(expansions)
            except Exception:
                logger.exception("Failed to scrape %s", exp_info["name"])
        logger.info("Done! Scraped %d expansions", scraped_count)
    else:
        # Parallel: each worker creates its own ScraperClient
        logger.info("Scraping %d expansions with %d workers", len(todo), workers)
        scraped_count = 0
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_expansion_worker, exp_info, progress): exp_info for exp_info in todo}
            for future in as_completed(futures):
                exp_info = futures[future]
                try:
                    expansions = future.result()
                    scraped_count += len(expansions)
                    logger.info("Completed: %s", exp_info["name"])
                except Exception:
                    logger.exception("Failed to scrape %s", exp_info["name"])
        logger.info("Done! Scraped %d expansions", scraped_count)


def scrape_single(client: ScraperClient, code: str) -> None:
    """Scrape a single expansion by code (wiki slug)."""
    # Look up expansion info from index page
    html = client.get_wiki_page(config.INDEX_PAGE_PATH)
    expansion_list = parse_index_page(html)

    wiki_path = f"/wiki/{code}"
    exp_info = next(
        (e for e in expansion_list if e["wiki_path"] == wiki_path),
        None,
    )

    if not exp_info:
        # Fallback: scrape directly without index page metadata
        logger.warning("Code '%s' not found in index. Scraping directly.", code)
        exp_info = {
            "name": code.replace("_", " "),
            "wiki_path": wiki_path,
            "product_type": "booster",
            "series": "",
            "mark": "",
            "marks": [],
            "release_date": "",
            "name_indonesian": "",
        }

    progress = ProgressTracker()
    progress.reset()

    expansions = scrape_expansion_page(client, exp_info, progress)
    total = sum(len(e.cards) for e in expansions)
    marks = [e.code for e in expansions]
    logger.info("Done! Scraped %d cards from %s (%s)", total, exp_info["name"], ", ".join(marks))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Bulbapedia Indonesian Pokemon TCG Card Scraper",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
examples:
  python -m src.bulbapedia -l                          List all expansions
  python -m src.bulbapedia -e 'First_Impact_(ATCG)'    Scrape one expansion
  python -m src.bulbapedia                             Scrape all expansions (sequential)
  python -m src.bulbapedia --workers 10                Scrape all with 10 parallel workers
  python -m src.bulbapedia --workers 10 --resume       Resume with 10 parallel workers
""",
    )
    parser.add_argument(
        "--expansion", "-e",
        help="Scrape a single expansion by wiki slug (e.g. Black_%%26_White_(ATCG))",
    )
    parser.add_argument(
        "--list-expansions", "-l",
        action="store_true",
        help="List all available expansions",
    )
    parser.add_argument(
        "--resume", "-r",
        action="store_true",
        help="Resume a previous interrupted scrape",
    )
    parser.add_argument(
        "--workers", "-w",
        type=int,
        default=1,
        metavar="N",
        help="Number of parallel workers for scraping expansions (default: 1)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )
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
            scrape_single(client, args.expansion)
        else:
            scrape_all(client, resume=args.resume, workers=args.workers)


if __name__ == "__main__":
    main()
