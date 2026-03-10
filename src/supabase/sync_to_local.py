#!/usr/bin/env python3
"""Sync all data from Supabase to local Docker PostgreSQL.

Usage: python src/supabase/sync_to_local.py
"""
import os
import psycopg2
from psycopg2.extras import Json, execute_values
from dotenv import load_dotenv

load_dotenv()

SCHEMA_FILE = os.path.join("sql", "001_init_schema.sql")


def connect_supabase():
    return psycopg2.connect(
        host=os.environ["SUPABASE_DB_HOST"],
        port=int(os.environ["SUPABASE_DB_PORT"]),
        user=os.environ["SUPABASE_DB_USER"],
        password=os.environ["SUPABASE_DB_PASSWORD"],
        dbname=os.environ["SUPABASE_DB_NAME"],
        sslmode="require",
    )


def connect_local():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_PORT", "5434")),
        dbname=os.getenv("POSTGRES_DB", "pokemon_db"),
        user=os.getenv("POSTGRES_USER", "pokemon"),
        password=os.getenv("POSTGRES_PASSWORD", "pokemon"),
    )


def main():
    # Read from Supabase
    print("Fetching from Supabase...")
    supa = connect_supabase()
    cur = supa.cursor()

    cur.execute("SELECT code, name_id, name_en, product_type, total_cards, released_at, series, pack_image_url, set_symbol_url FROM expansions ORDER BY id")
    expansions = cur.fetchall()

    cur.execute("SELECT category, name_id, name_en, expansion_code, collector_number, regulation_mark, rarity, illustrator, image_url, details FROM cards ORDER BY id")
    cards = cur.fetchall()

    cur.close()
    supa.close()
    print(f"  {len(expansions)} expansions, {len(cards)} cards")

    # Write to local DB
    print("Loading into local DB...")
    local = connect_local()

    with open(SCHEMA_FILE, encoding="utf-8") as f:
        local.cursor().execute(f.read())
    local.commit()

    with local.cursor() as cur:
        execute_values(cur, """
            INSERT INTO expansions (code, name_id, name_en, product_type, total_cards, released_at, series, pack_image_url, set_symbol_url) VALUES %s
        """, expansions)

        card_rows = [row[:9] + (Json(row[9]) if row[9] else Json({}),) for row in cards]
        execute_values(cur, """
            INSERT INTO cards (category, name_id, name_en, expansion_code, collector_number, regulation_mark, rarity, illustrator, image_url, details) VALUES %s
        """, card_rows, page_size=500)

    local.commit()
    local.close()
    print(f"Done! {len(expansions)} expansions, {len(cards)} cards synced.")


if __name__ == "__main__":
    main()
