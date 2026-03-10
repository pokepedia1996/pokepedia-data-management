"""Download all card images from asiapokemon expansion JSON files.

Usage:
    python scripts/download_asiapokemon_images.py
    python scripts/download_asiapokemon_images.py --workers 20
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXPANSIONS_DIR = PROJECT_ROOT / "data" / "asiapokemon" / "expansions"
IMAGES_DIR = PROJECT_ROOT / "images" / "asiapokemon"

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


def collect_tasks() -> list[DownloadTask]:
    """Read all expansion JSONs and build a list of download tasks."""
    tasks: list[DownloadTask] = []
    json_files = sorted(EXPANSIONS_DIR.glob("*.json"))

    if not json_files:
        logger.error("No JSON files found in %s", EXPANSIONS_DIR)
        return tasks

    for json_path in json_files:
        with open(json_path, encoding="utf-8") as f:
            data = json.load(f)

        code = data.get("code", json_path.stem)
        cards = data.get("cards", [])
        expansion_dir = IMAGES_DIR / code

        for card in cards:
            image_url = card.get("image_url", "")
            collector_number = card.get("collector_number", "")
            if not image_url or not collector_number:
                continue

            filename = collector_number.replace("/", "_") + ".png"
            output_path = expansion_dir / filename
            label = f"{code}/{filename}"

            tasks.append(DownloadTask(url=image_url, output_path=output_path, label=label))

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
    parser = argparse.ArgumentParser(description="Download asiapokemon card images")
    parser.add_argument("--workers", "-w", type=int, default=10, help="Number of download workers (default: 10)")
    args = parser.parse_args()

    tasks = collect_tasks()
    if not tasks:
        logger.error("No download tasks found")
        sys.exit(1)

    # Count existing files to show accurate skip count
    pending = [t for t in tasks if not t.output_path.exists()]
    already_done = len(tasks) - len(pending)

    global _skipped
    _skipped = already_done

    logger.info("Total images: %d | Already downloaded: %d | To download: %d", len(tasks), already_done, len(pending))

    if not pending:
        logger.info("All images already downloaded!")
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
