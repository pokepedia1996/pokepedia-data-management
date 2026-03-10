#!/usr/bin/env python3
"""
Upload SVG set symbol images to Supabase Storage and update expansions.set_symbol_url.
"""
import sys
from pathlib import Path

import os

import requests
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

PROJECT_ID = os.environ["SUPABASE_PROJECT_ID"]
ACCESS_TOKEN = os.environ["SUPABASE_ACCESS_TOKEN"]
PROJECT_URL = f"https://{PROJECT_ID}.supabase.co"
MGMT_API = f"https://api.supabase.com/v1/projects/{PROJECT_ID}"
BUCKET = "set-symbols"
SVG_DIR = Path(__file__).parent.parent.parent / "images" / "set_svg"

# Fix known case mismatches between SVG filenames and expansion codes
CODE_FIXES = {
    "SV4S": "SV4s",
    "SVDS": "SVDs",
}

# PROMO.svg is shared across all promo expansion codes
PROMO_CODES = ["S-P", "SV-P", "SM-P", "M-P"]


def get_service_role_key() -> str:
    resp = requests.get(
        f"{MGMT_API}/api-keys",
        headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
        timeout=30,
    )
    resp.raise_for_status()
    for key in resp.json():
        if key.get("name") == "service_role":
            return key["api_key"]
    raise RuntimeError("service_role key not found")


def update_expansion_set_symbol_url(code: str, url: str):
    resp = requests.post(
        f"{MGMT_API}/database/query",
        headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
        json={"query": f"UPDATE expansions SET set_symbol_url = '{url}' WHERE code = '{code}'"},
        timeout=30,
    )
    resp.raise_for_status()


def main():
    print("Getting service role key...")
    service_key = get_service_role_key()
    supabase = create_client(PROJECT_URL, service_key)

    print(f"Ensuring bucket '{BUCKET}' exists...")
    try:
        supabase.storage.create_bucket(BUCKET, options={"public": True})
        print(f"  Created bucket '{BUCKET}'.")
    except Exception:
        print(f"  Bucket '{BUCKET}' already exists.")

    files = []
    for svg in sorted(SVG_DIR.glob("*.svg")):
        storage_path = svg.name
        if svg.stem == "PROMO":
            for code in PROMO_CODES:
                files.append((svg, storage_path, code))
        else:
            code = CODE_FIXES.get(svg.stem, svg.stem)
            files.append((svg, storage_path, code))

    print(f"\nUploading files...")
    uploaded = set()
    code_to_url = {}
    for i, (local_path, storage_path, code) in enumerate(files, 1):
        if storage_path not in uploaded:
            with open(local_path, "rb") as f:
                data = f.read()
            try:
                supabase.storage.from_(BUCKET).upload(
                    storage_path, data,
                    {"content-type": "image/svg+xml", "upsert": "true"},
                )
            except Exception as e:
                if "already exists" not in str(e).lower() and "23505" not in str(e):
                    print(f"\n  ERROR uploading {storage_path}: {e}")
                    sys.exit(1)
            uploaded.add(storage_path)

        url = f"{PROJECT_URL}/storage/v1/object/public/{BUCKET}/{storage_path}"
        code_to_url[code] = url
        print(f"  [{i}/{len(files)}] {storage_path} → {code}")

    print(f"\nUpdating {len(code_to_url)} expansions in Supabase...")
    for code, url in code_to_url.items():
        update_expansion_set_symbol_url(code, url)
    print("Done!")


if __name__ == "__main__":
    main()
