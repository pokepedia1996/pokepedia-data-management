#!/usr/bin/env python3
"""Upload SVG set symbol images to Cloudflare R2 and update expansions.set_symbol_url."""
import sys
from pathlib import Path

import requests

from src.r2.config import (
    BUCKET_SET_SYMBOLS,
    SUPABASE_ACCESS_TOKEN,
    SUPABASE_MGMT_API,
    get_r2_client,
    public_url,
)

SVG_DIR = Path(__file__).parent.parent.parent / "images" / "set_svg"

# Fix known case mismatches between SVG filenames and expansion codes
CODE_FIXES = {
    "SV4S": "SV4s",
    "SVDS": "SVDs",
}

# PROMO.svg is shared across all promo expansion codes
PROMO_CODES = ["S-P", "SV-P", "SM-P", "M-P"]


def update_expansion_set_symbol_url(code: str, url: str):
    resp = requests.post(
        f"{SUPABASE_MGMT_API}/database/query",
        headers={"Authorization": f"Bearer {SUPABASE_ACCESS_TOKEN}"},
        json={"query": f"UPDATE expansions SET set_symbol_url = '{url}' WHERE code = '{code}'"},
        timeout=30,
    )
    resp.raise_for_status()


def main():
    s3 = get_r2_client()

    files = []
    for svg in sorted(SVG_DIR.glob("*.svg")):
        storage_path = svg.name
        if svg.stem == "PROMO":
            for code in PROMO_CODES:
                files.append((svg, storage_path, code))
        else:
            code = CODE_FIXES.get(svg.stem, svg.stem)
            files.append((svg, storage_path, code))

    print(f"Uploading files to R2 '{BUCKET_SET_SYMBOLS}'...")
    uploaded = set()
    code_to_url = {}
    for i, (local_path, storage_path, code) in enumerate(files, 1):
        if storage_path not in uploaded:
            with open(local_path, "rb") as f:
                data = f.read()

            s3.put_object(
                Bucket=BUCKET_SET_SYMBOLS,
                Key=storage_path,
                Body=data,
                ContentType="image/svg+xml",
                CacheControl="public, max-age=31536000, immutable",
            )
            uploaded.add(storage_path)

        url = public_url(BUCKET_SET_SYMBOLS, storage_path)
        code_to_url[code] = url
        print(f"  [{i}/{len(files)}] {storage_path} → {code}")

    print(f"\nUpdating {len(code_to_url)} expansions in Supabase DB...")
    for code, url in code_to_url.items():
        update_expansion_set_symbol_url(code, url)
    print("Done!")


if __name__ == "__main__":
    main()
