"""Load complete_expansion JSONs into PostgreSQL.

Usage:
    python scripts/load.py              # loads all data/complete_expansion/*.json
    python scripts/load.py AS1a AS1b    # loads specific expansions by code
"""

import glob
import json
import os
import sys

import psycopg2
from psycopg2.extras import Json, execute_values

SCHEMA_FILE = os.path.join("sql", "001_init_schema.sql")
DATA_DIR = os.path.join("data", "complete_expansion")


def connect() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5434")),
        dbname=os.getenv("POSTGRES_DB", "pokemon_db"),
        user=os.getenv("POSTGRES_USER", "pokemon"),
        password=os.getenv("POSTGRES_PASSWORD", "pokemon"),
    )


def apply_schema(conn: psycopg2.extensions.connection) -> None:
    """Drop and recreate all tables using the latest schema."""
    with open(SCHEMA_FILE, encoding="utf-8") as f:
        sql = f.read()
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()
    print("Schema applied.")


def load_expansion(conn: psycopg2.extensions.connection, data: dict) -> None:
    code = data["code"]

    with conn.cursor() as cur:
        # Upsert expansion
        cur.execute(
            """
            INSERT INTO expansions
                (code, name_id, name_en, product_type, total_cards)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (code) DO UPDATE SET
                name_id      = EXCLUDED.name_id,
                name_en      = EXCLUDED.name_en,
                product_type = EXCLUDED.product_type,
                total_cards  = EXCLUDED.total_cards
            """,
            (
                code,
                data.get("name_id"),
                data.get("name_en"),
                data.get("product_type"),
                data.get("total_cards"),
            ),
        )

        # Bulk upsert cards
        card_rows = [
            (
                card["category"],
                card.get("name_id"),
                card.get("name_en"),
                card["expansion_code"],
                card["collector_number"],
                card.get("regulation_mark"),
                card.get("rarity"),
                card.get("illustrator"),
                card.get("image_url"),
                Json(card.get("details") or {}),
            )
            for card in data["cards"]
        ]

        execute_values(
            cur,
            """
            INSERT INTO cards
                (category, name_id, name_en, expansion_code, collector_number,
                 regulation_mark, rarity, illustrator, image_url, details)
            VALUES %s
            ON CONFLICT (expansion_code, collector_number) DO UPDATE SET
                category        = EXCLUDED.category,
                name_id         = EXCLUDED.name_id,
                name_en         = EXCLUDED.name_en,
                regulation_mark = EXCLUDED.regulation_mark,
                rarity          = EXCLUDED.rarity,
                illustrator     = EXCLUDED.illustrator,
                image_url       = EXCLUDED.image_url,
                details         = EXCLUDED.details
            """,
            card_rows,
        )

    conn.commit()
    print(f"  {code}: {len(data['cards'])} cards loaded.")


def main() -> None:
    if len(sys.argv) > 1:
        files = [os.path.join(DATA_DIR, f"{code}.json") for code in sys.argv[1:]]
    else:
        files = sorted(glob.glob(os.path.join(DATA_DIR, "*.json")))

    if not files:
        print("No expansion files found.")
        return

    conn = connect()
    try:
        for filepath in files:
            code = os.path.basename(filepath).replace(".json", "")
            if not os.path.exists(filepath):
                print(f"  {code}: file not found, skipping.")
                continue
            print(f"Loading {code}...")
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
            load_expansion(conn, data)
    finally:
        conn.close()

    print("Done.")


if __name__ == "__main__":
    main()
