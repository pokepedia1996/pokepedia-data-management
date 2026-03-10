"""Data completeness audit: compare asiapokemon vs bulbapedia expansions."""

import json
import os

ASIA_DIR = os.path.join("data", "asiapokemon", "expansions")
BULBA_DIR = os.path.join("data", "bulbapedia", "expansions")


def load_expansions(directory: str) -> dict:
    """Load all expansion JSON files from a directory. Returns {code: data}."""
    expansions = {}
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith(".json"):
            continue
        filepath = os.path.join(directory, filename)
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        code = filename.replace(".json", "")
        expansions[code] = data
    return expansions


def get_collector_numbers(cards: list) -> set:
    """Extract set of collector_numbers from a cards list."""
    return {card["collector_number"] for card in cards}


def main():
    asia = load_expansions(ASIA_DIR)
    bulba = load_expansions(BULBA_DIR)

    asia_codes = set(asia.keys())
    bulba_codes = set(bulba.keys())
    shared_codes = sorted(asia_codes & bulba_codes)
    asia_only = sorted(asia_codes - bulba_codes)
    bulba_only = sorted(bulba_codes - asia_codes)

    # Header
    print("=" * 80)
    print("POKEMON TCG DATA COMPLETENESS AUDIT")
    print("=" * 80)
    print(f"\nExpansions: {len(asia_codes)} asia | {len(bulba_codes)} bulba | {len(shared_codes)} shared")
    if asia_only:
        print(f"Asia only:  {', '.join(asia_only)}")
    if bulba_only:
        print(f"Bulba only: {', '.join(bulba_only)}")

    # Per-expansion comparison
    print(f"\n{'='*80}")
    print(f"{'Code':<12} {'Asia':>6} {'Bulba':>6} {'Match':>6} {'Asia+':>6} {'Bulba+':>6} {'Status'}")
    print(f"{'-'*12} {'-'*6} {'-'*6} {'-'*6} {'-'*6} {'-'*6} {'-'*10}")

    total_matched = 0
    total_asia_only_cards = 0
    total_bulba_only_cards = 0
    mismatches = []

    for code in shared_codes:
        asia_cards = get_collector_numbers(asia[code]["cards"])
        bulba_cards = get_collector_numbers(bulba[code]["cards"])

        matched = asia_cards & bulba_cards
        only_asia = asia_cards - bulba_cards
        only_bulba = bulba_cards - asia_cards

        total_matched += len(matched)
        total_asia_only_cards += len(only_asia)
        total_bulba_only_cards += len(only_bulba)

        if only_asia or only_bulba:
            status = "MISMATCH"
            mismatches.append((code, only_asia, only_bulba))
        else:
            status = "OK"

        print(
            f"{code:<12} {len(asia_cards):>6} {len(bulba_cards):>6} "
            f"{len(matched):>6} {len(only_asia):>6} {len(only_bulba):>6} {status}"
        )

    # Summary
    print(f"\n{'='*80}")
    print("SUMMARY")
    print(f"{'='*80}")
    total_cards = total_matched + total_asia_only_cards + total_bulba_only_cards
    print(f"Shared expansions:     {len(shared_codes)}")
    print(f"Cards matched:         {total_matched}")
    print(f"Cards only in asia:    {total_asia_only_cards}")
    print(f"Cards only in bulba:   {total_bulba_only_cards}")
    if total_cards > 0:
        print(f"Match rate:            {total_matched / total_cards * 100:.1f}%")

    # Detail on mismatches
    if mismatches:
        print(f"\n{'='*80}")
        print("MISMATCH DETAILS")
        print(f"{'='*80}")
        for code, only_asia, only_bulba in mismatches:
            print(f"\n--- {code} ({asia[code]['name']} / {bulba[code]['name']}) ---")
            if only_asia:
                print(f"  Only in asia ({len(only_asia)}): {', '.join(sorted(only_asia))}")
            if only_bulba:
                print(f"  Only in bulba ({len(only_bulba)}): {', '.join(sorted(only_bulba))}")


if __name__ == "__main__":
    main()
