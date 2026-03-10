from __future__ import annotations

import json
import logging
import os
import re
import threading
from datetime import datetime, timezone
from urllib.parse import unquote

from src.bulbapedia import config
from src.bulbapedia.models import BulbapediaExpansion

logger = logging.getLogger(__name__)


def _code_to_filename(code: str) -> str:
    """Convert an expansion code to a safe filename.

    Strips the Indonesian region suffix " I" so filenames stay clean:
    "MAAL I" -> "MAAL", "S5a I" -> "S5a", "AS1a" -> "AS1a"
    """
    name = unquote(code)
    name = re.sub(r"\s+I$", "", name)
    name = re.sub(r'[/\\:*?"<>|]', "_", name)
    return name


class ProgressTracker:
    """Track which expansions and individual card pages have been scraped."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict = {
            "completed_expansions": [],
            "completed_card_urls": [],
            "last_updated": "",
        }
        self._load()
        self._card_urls_set: set[str] = set(
            self._data.get("completed_card_urls", [])
        )

    def _load(self) -> None:
        if os.path.exists(config.PROGRESS_FILE):
            with open(config.PROGRESS_FILE) as f:
                self._data = json.load(f)

    def save(self) -> None:
        self._data["last_updated"] = datetime.now(timezone.utc).isoformat()
        os.makedirs(os.path.dirname(config.PROGRESS_FILE), exist_ok=True)
        with open(config.PROGRESS_FILE, "w") as f:
            json.dump(self._data, f, indent=2)

    def is_expansion_done(self, slug: str) -> bool:
        return slug in self._data["completed_expansions"]

    def mark_expansion_done(self, slug: str) -> None:
        with self._lock:
            if slug not in self._data["completed_expansions"]:
                self._data["completed_expansions"].append(slug)
            self.save()

    def is_card_done(self, detail_url: str) -> bool:
        return detail_url in self._card_urls_set

    def mark_card_done(self, detail_url: str) -> None:
        with self._lock:
            if detail_url not in self._card_urls_set:
                self._card_urls_set.add(detail_url)
                self._data["completed_card_urls"] = list(self._card_urls_set)
            self.save()

    def reset(self) -> None:
        with self._lock:
            self._data = {
                "completed_expansions": [],
                "completed_card_urls": [],
                "last_updated": "",
            }
            self._card_urls_set = set()
            if os.path.exists(config.PROGRESS_FILE):
                os.remove(config.PROGRESS_FILE)


def save_expansion(expansion: BulbapediaExpansion) -> None:
    """Save an expansion's data as a JSON file."""
    os.makedirs(config.EXPANSIONS_DIR, exist_ok=True)
    filename = _code_to_filename(expansion.code) + ".json"
    filepath = os.path.join(config.EXPANSIONS_DIR, filename)
    data = expansion.to_dict()
    data["scraped_at"] = datetime.now(timezone.utc).isoformat()
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    logger.info("Saved %d cards to %s", len(expansion.cards), filepath)


