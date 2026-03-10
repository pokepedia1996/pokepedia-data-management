from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime, timezone

from src.asiapokemon import config
from src.asiapokemon.models import Expansion

logger = logging.getLogger(__name__)


class ProgressTracker:
    """Track scraping progress for resume capability."""

    def __init__(self) -> None:
        self._data: dict = {
            "completed_expansions": [],
            "completed_card_ids": [],
            "last_updated": "",
        }
        self._load()

    def _load(self) -> None:
        if os.path.exists(config.PROGRESS_FILE):
            with open(config.PROGRESS_FILE) as f:
                self._data = json.load(f)

    def save(self) -> None:
        self._data["last_updated"] = datetime.now(timezone.utc).isoformat()
        os.makedirs(os.path.dirname(config.PROGRESS_FILE), exist_ok=True)
        with open(config.PROGRESS_FILE, "w") as f:
            json.dump(self._data, f, indent=2)

    def is_expansion_done(self, code: str) -> bool:
        return code in self._data["completed_expansions"]

    def is_card_done(self, card_id: int) -> bool:
        return card_id in self._data["completed_card_ids"]

    def mark_card_done(self, card_id: int) -> None:
        if card_id not in self._data["completed_card_ids"]:
            self._data["completed_card_ids"].append(card_id)

    def mark_expansion_done(self, code: str) -> None:
        if code not in self._data["completed_expansions"]:
            self._data["completed_expansions"].append(code)
        self.save()

    def reset(self) -> None:
        self._data = {
            "completed_expansions": [],
            "completed_card_ids": [],
            "last_updated": "",
        }
        if os.path.exists(config.PROGRESS_FILE):
            os.remove(config.PROGRESS_FILE)


def save_expansion(expansion: Expansion) -> None:
    """Save an expansion's data as a JSON file."""
    os.makedirs(config.EXPANSIONS_DIR, exist_ok=True)
    code_for_file = re.sub(r"\s+I$", "", expansion.code)
    filepath = os.path.join(config.EXPANSIONS_DIR, f"{code_for_file}.json")
    data = expansion.to_dict()
    data["scraped_at"] = datetime.now(timezone.utc).isoformat()
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    logger.info("Saved %d cards to %s", len(expansion.cards), filepath)


def save_all_cards(expansions: list[Expansion]) -> None:
    """Save consolidated data of all expansions."""
    os.makedirs(config.DATA_DIR, exist_ok=True)
    total_cards = sum(len(e.cards) for e in expansions)
    data = {
        "scraped_at": datetime.now(timezone.utc).isoformat(),
        "total_expansions": len(expansions),
        "total_cards": total_cards,
        "expansions": [e.to_dict() for e in expansions],
    }
    with open(config.ALL_CARDS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    logger.info("Saved %d expansions (%d cards) to %s", len(expansions), total_cards, config.ALL_CARDS_FILE)
