#!/usr/bin/env python3
"""One-time script to rewrite Supabase Storage URLs to R2 URLs in the expansions table."""
import requests

from src.r2.config import (
    R2_PUBLIC_URL,
    SUPABASE_ACCESS_TOKEN,
    SUPABASE_MGMT_API,
    SUPABASE_PROJECT_ID,
)

OLD_BASE = f"https://{SUPABASE_PROJECT_ID}.supabase.co/storage/v1/object/public/"
NEW_BASE = f"{R2_PUBLIC_URL}/"


def run_query(sql: str):
    resp = requests.post(
        f"{SUPABASE_MGMT_API}/database/query",
        headers={"Authorization": f"Bearer {SUPABASE_ACCESS_TOKEN}"},
        json={"query": sql},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def main():
    print(f"Migrating URLs from:\n  {OLD_BASE}\nto:\n  {NEW_BASE}\n")

    # Count affected rows
    result = run_query(
        f"SELECT COUNT(*) FROM expansions "
        f"WHERE pack_image_url LIKE '{OLD_BASE}%' OR set_symbol_url LIKE '{OLD_BASE}%'"
    )
    print(f"Rows to update: {result}")

    # Update pack_image_url
    print("Updating pack_image_url...")
    run_query(
        f"UPDATE expansions SET pack_image_url = REPLACE(pack_image_url, '{OLD_BASE}', '{NEW_BASE}') "
        f"WHERE pack_image_url LIKE '{OLD_BASE}%'"
    )

    # Update set_symbol_url
    print("Updating set_symbol_url...")
    run_query(
        f"UPDATE expansions SET set_symbol_url = REPLACE(set_symbol_url, '{OLD_BASE}', '{NEW_BASE}') "
        f"WHERE set_symbol_url LIKE '{OLD_BASE}%'"
    )

    # Verify
    print("\nSample updated rows:")
    result = run_query(
        "SELECT code, pack_image_url, set_symbol_url FROM expansions "
        "WHERE pack_image_url IS NOT NULL OR set_symbol_url IS NOT NULL LIMIT 5"
    )
    for row in result:
        print(f"  {row}")

    print("\nDone!")


if __name__ == "__main__":
    main()
