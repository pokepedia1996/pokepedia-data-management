#!/usr/bin/env python3
"""
Import cards data into Supabase via Management API (no direct DB connection needed).
"""
import argparse
import re
import sys

import os

import requests
from dotenv import load_dotenv

load_dotenv()

PROJECT_ID = os.environ["SUPABASE_PROJECT_ID"]
ACCESS_TOKEN = os.environ["SUPABASE_ACCESS_TOKEN"]
CARDS_SQL = "/tmp/cards_all.sql"
BATCH_SIZE = 500
API_URL = f"https://api.supabase.com/v1/projects/{PROJECT_ID}/database/query"

HEADERS = {
    "Authorization": f"Bearer {ACCESS_TOKEN}",
    "Content-Type": "application/json",
}


def execute_sql(sql: str) -> dict:
    resp = requests.post(API_URL, headers=HEADERS, json={"query": sql}, timeout=120)
    resp.raise_for_status()
    body = resp.json()
    if isinstance(body, dict) and ("error" in body or "message" in str(body).lower()):
        raise RuntimeError(f"API error: {str(body)[:300]}")
    return body


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip", type=int, default=0, help="Skip first N cards (already inserted)")
    args = parser.parse_args()

    print("Reading card INSERT statements...")
    with open(CARDS_SQL, "r") as f:
        raw = f.read()

    # Split by statement start — handles embedded newlines in string values
    parts = re.split(r'(?=^INSERT INTO)', raw, flags=re.MULTILINE)
    stmts = []
    skipped = 0
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # Collapse embedded newlines within the statement (e.g. card names with \n)
        normalized = re.sub(r'\s+', ' ', p.rstrip(';')).strip() + ';'
        # Sanity check: complete INSERT must have balanced closing paren before ;
        if not normalized.rstrip(';').rstrip().endswith(')'):
            print(f"\nSkipping broken statement: {normalized[:80]}...")
            skipped += 1
            continue
        stmts.append(normalized)
    if skipped:
        print(f"Skipped {skipped} broken statement(s) — insert separately via MCP")

    lines = [s for s in stmts if s.strip()]
    total = len(lines)
    lines = lines[args.skip:]
    print(f"Total cards: {total} (skipping {args.skip}, importing {len(lines)}), batch size: {BATCH_SIZE}")
    print(f"Batches remaining: {(len(lines) + BATCH_SIZE - 1) // BATCH_SIZE}")

    inserted = 0
    for batch_num, i in enumerate(range(0, len(lines), BATCH_SIZE), 1):
        batch = lines[i: i + BATCH_SIZE]
        try:
            execute_sql("\n".join(batch))
            inserted += len(batch)
            print(f"  Batch {batch_num}: {inserted}/{total} ({inserted / total * 100:.0f}%)", end="\r")
        except RuntimeError as e:
            print(f"\nError at batch {batch_num} (row {i}): {e}")
            sys.exit(1)

    execute_sql("SELECT setval('cards_id_seq', (SELECT MAX(id) FROM cards))")
    print(f"\nDone! {inserted} cards imported.")


if __name__ == "__main__":
    main()
