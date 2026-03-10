"""Join asiapokemon + bulbapedia data into complete_expansion JSONs."""

import json
import os
import sys

ASIA_DIR = os.path.join("data", "asiapokemon", "expansions")
BULBA_DIR = os.path.join("data", "bulbapedia", "expansions")
OUTPUT_DIR = os.path.join("data", "complete_expansion")


def load_json(filepath: str) -> dict:
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def cards_by_collector_number(cards: list) -> dict:
    """Index cards by collector_number."""
    return {card["collector_number"]: card for card in cards}


def trim_pokedex(pokedex: dict | None) -> dict | None:
    if not pokedex:
        return None
    return {k: pokedex[k] for k in ("number", "height", "weight") if k in pokedex}


def trim_attacks(attacks: list) -> list:
    return [{"energy_cost": a.get("energy_cost", []), "damage": a.get("damage")} for a in attacks]


_INVALID_RARITIES = {"Rare Holo", "—"}


def normalize_rarity(rarity: str | None) -> str | None:
    return None if rarity in _INVALID_RARITIES else rarity


def make_details(category: str, asia_card: dict | None, bulba_card: dict | None) -> dict:
    """Build the details dict for category-specific fields (no NULLs at top level)."""
    if category == "Pokemon":
        # Use asia for pokedex + attacks; bulba for everything else
        src = bulba_card or asia_card
        return {
            "hp": src.get("hp"),
            "card_type": src.get("card_type"),
            "evolution_stage": (asia_card or bulba_card).get("evolution_stage"),
            "evolves_from": src.get("evolves_from"),
            "weakness": src.get("weakness"),
            "resistance": src.get("resistance"),
            "retreat_cost": src.get("retreat_cost"),
            "pokedex": trim_pokedex((asia_card or bulba_card).get("pokedex")),
            "attacks": trim_attacks((asia_card or bulba_card).get("attacks", [])),
        }
    elif category == "Trainer":
        src = bulba_card or asia_card
        return {"trainer_subtype": src.get("trainer_subtype")}
    else:
        # Energy — no category-specific fields needed
        return {}


def merge_card(asia_card: dict | None, bulba_card: dict | None) -> dict:
    """Merge a single card from both sources."""
    src = bulba_card or asia_card
    category = src.get("category", "")

    if asia_card and bulba_card:
        base = {
            "category": category,
            "name_id": asia_card.get("name"),
            "name_en": bulba_card.get("name"),
            "expansion_code": bulba_card.get("expansion_code", asia_card.get("expansion_code")),
            "collector_number": bulba_card.get("collector_number"),
            "regulation_mark": bulba_card.get("regulation_mark", asia_card.get("regulation_mark")),
            "rarity": normalize_rarity(bulba_card.get("rarity")),
            "illustrator": asia_card.get("illustrator") or bulba_card.get("illustrator"),
            "image_url": asia_card.get("image_url"),
        }
    elif bulba_card:
        # Bulba only (secret rares) — no asia data so name_id is null
        base = {
            "category": category,
            "name_id": None,
            "name_en": bulba_card.get("name"),
            "expansion_code": bulba_card.get("expansion_code"),
            "collector_number": bulba_card.get("collector_number"),
            "regulation_mark": bulba_card.get("regulation_mark"),
            "rarity": normalize_rarity(bulba_card.get("rarity")),
            "illustrator": bulba_card.get("illustrator"),
            "image_url": None,
        }
    else:
        # Asia only (basic energies, etc.)
        base = {
            "category": category,
            "name_id": asia_card.get("name"),
            "name_en": None,
            "expansion_code": asia_card.get("expansion_code"),
            "collector_number": asia_card.get("collector_number"),
            "regulation_mark": asia_card.get("regulation_mark"),
            "rarity": None,
            "illustrator": asia_card.get("illustrator"),
            "image_url": asia_card.get("image_url"),
        }

    base["details"] = make_details(category, asia_card, bulba_card)
    return base


def merge_expansion(code: str) -> dict | None:
    """Merge a single expansion from both sources."""
    asia_path = os.path.join(ASIA_DIR, f"{code}.json")
    bulba_path = os.path.join(BULBA_DIR, f"{code}.json")

    asia_data = load_json(asia_path) if os.path.exists(asia_path) else None
    bulba_data = load_json(bulba_path) if os.path.exists(bulba_path) else None

    if not asia_data and not bulba_data:
        return None

    asia_cards_list = asia_data["cards"] if asia_data else []
    bulba_cards_list = bulba_data["cards"] if bulba_data else []

    # Split: numbered cards (e.g. "001/SV-P") vs unnumbered promos (e.g. "SV-P")
    asia_numbered = [c for c in asia_cards_list if "/" in c["collector_number"]]
    bulba_numbered = [c for c in bulba_cards_list if "/" in c["collector_number"]]
    bulba_unnumbered = [c for c in bulba_cards_list if "/" not in c["collector_number"]]
    # Asia unnumbered cards skipped — names differ (Indonesian vs English), can't match reliably

    # Index numbered cards by collector_number and merge
    asia_cards = cards_by_collector_number(asia_numbered)
    bulba_cards = cards_by_collector_number(bulba_numbered)

    all_numbers = sorted(set(asia_cards.keys()) | set(bulba_cards.keys()))
    merged_cards = []
    for num in all_numbers:
        merged = merge_card(asia_cards.get(num), bulba_cards.get(num))
        merged["expansion_code"] = code  # normalize to canonical code
        merged_cards.append(merged)

    # Append unnumbered bulba promos with sequential collector numbers: {code}-1, {code}-2, …
    for i, card in enumerate(bulba_unnumbered, start=1):
        col_num = f"{code}-{i}"
        merged = merge_card(None, {**card, "collector_number": col_num})
        merged["expansion_code"] = code
        merged_cards.append(merged)

    # Get regulation_mark from first card
    reg_mark = ""
    if merged_cards:
        reg_mark = merged_cards[0].get("regulation_mark", "")

    # Build expansion
    return {
        "code": code,
        "name_id": asia_data["name"] if asia_data else None,
        "name_en": bulba_data["name"] if bulba_data else None,
        "product_type": bulba_data.get("product_type") if bulba_data else None,
        "regulation_mark": reg_mark,
        "total_cards": len(merged_cards),
        "url": bulba_data.get("url") if bulba_data else None,
        "expansion_mark": asia_data["cards"][0].get("expansion_mark") if asia_data and asia_data["cards"] else None,
        "cards": merged_cards,
    }


def main():
    codes = sys.argv[1:] if len(sys.argv) > 1 else ["AS1a"]

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    for code in codes:
        print(f"Merging {code}...")
        result = merge_expansion(code)
        if result is None:
            print(f"  No data found for {code}, skipping")
            continue

        output_path = os.path.join(OUTPUT_DIR, f"{code}.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        # Stats
        both = sum(1 for c in result["cards"] if c["name_id"] and c["name_en"])
        asia_only = sum(1 for c in result["cards"] if c["name_id"] and not c["name_en"])
        bulba_only = sum(1 for c in result["cards"] if not c["name_id"] and c["name_en"])
        print(f"  Total: {result['total_cards']} cards ({both} matched, {asia_only} asia-only, {bulba_only} bulba-only)")
        print(f"  Saved to {output_path}")


if __name__ == "__main__":
    main()
