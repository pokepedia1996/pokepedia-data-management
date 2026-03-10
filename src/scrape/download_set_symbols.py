"""Download set symbol/logo images from Bulbapedia expansion pages.

Usage:
    python -m src.scrape.download_set_symbols
    python -m src.scrape.download_set_symbols --workers 5
    python -m src.scrape.download_set_symbols --code AS1a -v
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.bulbapedia.client import ScraperClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
EXPANSIONS_DIR = PROJECT_ROOT / "data" / "bulbapedia" / "expansions"
OUTPUT_DIR = PROJECT_ROOT / "images" / "set_symbols"

USER_AGENT = "PokemonTCG-ID-Scraper/1.0 (Educational/Research)"


class DownloadTask:
    __slots__ = ("url", "output_path", "label")

    def __init__(self, url: str, output_path: Path, label: str) -> None:
        self.url = url
        self.output_path = output_path
        self.label = label


def _build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    retry = Retry(total=3, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _clean_code(code: str) -> str:
    """Strip the region suffix (e.g. ' I') from an expansion code."""
    return re.sub(r"\s+[A-Z]$", "", code)


def load_expansions(code_filter: str | None = None) -> dict[str, list[str]]:
    """Read expansion JSONs and build a URL -> [codes] mapping.

    Returns a dict mapping wiki page URLs to the list of expansion codes
    (cleaned, without region suffix) that share that page.
    """
    url_to_codes: dict[str, list[str]] = {}

    json_files = sorted(EXPANSIONS_DIR.glob("*.json"))
    if not json_files:
        logger.error("No JSON files found in %s", EXPANSIONS_DIR)
        return url_to_codes

    for json_path in json_files:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)

        raw_code = data.get("code", json_path.stem)
        code = _clean_code(raw_code)
        url = data.get("url", "")

        if not url:
            continue
        if code_filter and code != code_filter:
            continue

        url_to_codes.setdefault(url, []).append(code)

    logger.info(
        "Loaded %d expansion code(s) across %d unique page(s)",
        sum(len(codes) for codes in url_to_codes.values()),
        len(url_to_codes),
    )
    return url_to_codes


def thumbnail_to_full_url(thumb_url: str) -> str:
    """Transform a MediaWiki thumbnail URL to full-resolution.

    Input:  //archives.bulbagarden.net/media/upload/thumb/b/b3/File.png/30px-File.png
    Output: https://archives.bulbagarden.net/media/upload/b/b3/File.png
    """
    url = thumb_url
    # Handle protocol-relative URLs
    if url.startswith("//"):
        url = "https:" + url

    # If it's a thumbnail, strip /thumb/ and trailing /NNpx-Filename
    if "/thumb/" in url:
        url = url.replace("/thumb/", "/", 1)
        url = re.sub(r"/\d+px-[^/]+$", "", url)

    return url


def parse_set_symbols(html: str) -> list[dict[str, str]]:
    """Find all SetSymbol images on a wiki page.

    Returns a list of dicts with keys: filename, full_url
    """
    soup = BeautifulSoup(html, "lxml")
    seen_filenames: set[str] = set()
    symbols: list[dict[str, str]] = []

    for img in soup.find_all("img"):
        src = img.get("src", "") or img.get("data-src", "")
        if not src or "SetSymbol" not in src:
            continue

        # Extract the original filename from the URL path
        # e.g. .../SetSymbolFirst_Impact_Set_A.png/30px-SetSymbolFirst_Impact_Set_A.png
        # or .../SetSymbolFirst_Impact_Set_A.png
        match = re.search(r"(SetSymbol[^/]+\.png)", src)
        if not match:
            continue

        filename = match.group(1)
        if filename in seen_filenames:
            continue
        seen_filenames.add(filename)

        full_url = thumbnail_to_full_url(src)
        symbols.append({"filename": filename, "full_url": full_url})

    return symbols


def map_symbols_to_codes(
    symbols: list[dict[str, str]], codes: list[str]
) -> dict[str, str]:
    """Map set symbol images to expansion codes.

    Returns {code: full_image_url}.

    Matching logic:
    1. Single symbol -> all codes get it
    2. Multiple symbols with Set_A/Set_B pattern -> match to code suffix a/b
    3. Fallback: positional ordering
    """
    if not symbols:
        return {}

    if len(symbols) == 1:
        return {code: symbols[0]["full_url"] for code in codes}

    # Try Set_A / Set_B matching
    result: dict[str, str] = {}
    unmatched_codes: list[str] = []

    for code in codes:
        # Extract trailing letter (e.g. AS1a -> a, SC1b -> b)
        suffix = code[-1].lower() if code and code[-1].isalpha() else ""
        matched = False

        for sym in symbols:
            # Look for Set_X pattern in filename
            set_match = re.search(r"Set_([A-Z])", sym["filename"])
            if set_match and set_match.group(1).lower() == suffix:
                result[code] = sym["full_url"]
                matched = True
                break

        if not matched:
            unmatched_codes.append(code)

    # Fallback: positional ordering for unmatched codes
    if unmatched_codes:
        for i, code in enumerate(unmatched_codes):
            if i < len(symbols):
                result[code] = symbols[i]["full_url"]
            else:
                # More codes than symbols — use the last symbol
                result[code] = symbols[-1]["full_url"]

    return result


def collect_tasks(code_filter: str | None = None) -> list[DownloadTask]:
    """Fetch wiki pages, parse set symbols, and build download tasks."""
    url_to_codes = load_expansions(code_filter)
    if not url_to_codes:
        return []

    tasks: list[DownloadTask] = []

    with ScraperClient() as client:
        for i, (url, codes) in enumerate(url_to_codes.items(), 1):
            logger.info(
                "[%d/%d] Fetching %s (codes: %s)",
                i, len(url_to_codes), url, ", ".join(codes),
            )

            try:
                html = client.get(url)
            except Exception as e:
                logger.error("Failed to fetch %s: %s", url, e)
                continue

            symbols = parse_set_symbols(html)
            if not symbols:
                logger.warning("No SetSymbol images found on %s", url)
                continue

            logger.info(
                "  Found %d symbol(s): %s",
                len(symbols),
                ", ".join(s["filename"] for s in symbols),
            )

            code_to_url = map_symbols_to_codes(symbols, codes)
            for code, image_url in code_to_url.items():
                output_path = OUTPUT_DIR / f"{code}.png"
                tasks.append(DownloadTask(
                    url=image_url,
                    output_path=output_path,
                    label=f"{code}.png",
                ))

    return tasks


_progress_lock = Lock()
_completed = 0
_skipped = 0
_failed = 0


def download_one(task: DownloadTask, session: requests.Session, total: int) -> bool:
    """Download a single image. Returns True on success."""
    global _completed, _skipped, _failed

    if task.output_path.exists():
        with _progress_lock:
            _skipped += 1
        return True

    try:
        response = session.get(task.url, timeout=15)
        response.raise_for_status()

        task.output_path.parent.mkdir(parents=True, exist_ok=True)
        task.output_path.write_bytes(response.content)

        with _progress_lock:
            _completed += 1
            count = _completed + _skipped
            logger.info("[%d/%d] Downloaded %s", count, total, task.label)
        return True

    except Exception as e:
        with _progress_lock:
            _failed += 1
            count = _completed + _skipped + _failed
            logger.error("[%d/%d] Failed %s: %s", count, total, task.label, e)
        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="Download set symbol images from Bulbapedia")
    parser.add_argument("--workers", "-w", type=int, default=5, help="Number of download workers (default: 5)")
    parser.add_argument("--code", "-c", type=str, default=None, help="Download symbol for a single expansion code")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable debug logging")
    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    logger.info("Discovering set symbol images from Bulbapedia pages...")
    tasks = collect_tasks(args.code)
    if not tasks:
        logger.error("No download tasks found")
        sys.exit(1)

    pending = [t for t in tasks if not t.output_path.exists()]
    already_done = len(tasks) - len(pending)

    global _skipped
    _skipped = already_done

    logger.info(
        "Total symbols: %d | Already downloaded: %d | To download: %d",
        len(tasks), already_done, len(pending),
    )

    if not pending:
        logger.info("All symbols already downloaded!")
        return

    session = _build_session()
    start = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(download_one, task, session, len(tasks)): task for task in pending}
        try:
            for future in as_completed(futures):
                future.result()
        except KeyboardInterrupt:
            logger.info("\nInterrupted! Re-run to resume (existing files are skipped).")
            pool.shutdown(wait=False, cancel_futures=True)
            sys.exit(0)

    elapsed = time.time() - start
    logger.info(
        "Done! Downloaded: %d | Skipped: %d | Failed: %d | Time: %.1fs",
        _completed, _skipped, _failed, elapsed,
    )


if __name__ == "__main__":
    main()
