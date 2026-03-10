#!/usr/bin/env python3
"""
Import cards data into Supabase via direct PostgreSQL connection.
Schema and expansions are already loaded. This script handles cards only.

Usage:
    python scripts/import_to_supabase.py --password YOUR_DB_PASSWORD
"""
import argparse
import os
import sys
import time

import psycopg2
from dotenv import load_dotenv

load_dotenv()

SUPABASE_HOST = os.environ["SUPABASE_DB_HOST"]
SUPABASE_PORT = int(os.environ["SUPABASE_DB_PORT"])
SUPABASE_USER = os.environ["SUPABASE_DB_USER"]
SUPABASE_DB   = os.environ["SUPABASE_DB_NAME"]

CARDS_SQL = "/tmp/cards_all.sql"
BATCH_SIZE = 500


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", required=True, help="Supabase DB password")
    args = parser.parse_args()

    conn = psycopg2.connect(
        host=SUPABASE_HOST,
        port=SUPABASE_PORT,
        user=SUPABASE_USER,
        password=args.password,
        dbname=SUPABASE_DB,
        sslmode="require",
    )
    conn.autocommit = False
    cur = conn.cursor()

    print("Reading card INSERT statements...")
    with open(CARDS_SQL, "r") as f:
        lines = [line.strip() for line in f if line.strip()]

    total = len(lines)
    print(f"Total cards: {total}")

    inserted = 0
    for i in range(0, total, BATCH_SIZE):
        batch = lines[i : i + BATCH_SIZE]
        sql = "\n".join(batch)
        try:
            cur.execute(sql)
            conn.commit()
            inserted += len(batch)
            print(f"  Inserted {inserted}/{total}...", end="\r")
        except Exception as e:
            conn.rollback()
            print(f"\nError at batch starting line {i}: {e}")
            sys.exit(1)

    # Reset sequence
    cur.execute("SELECT setval('cards_id_seq', (SELECT MAX(id) FROM cards))")
    conn.commit()

    print(f"\nDone! {inserted} cards imported.")
    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
