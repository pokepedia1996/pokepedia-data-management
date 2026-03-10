#!/usr/bin/env python3
"""Upload WebP card images to Cloudflare R2 and update cards.image_url."""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

from src.r2.config import (
    BUCKET_CARD_IMAGES,
    SUPABASE_ACCESS_TOKEN,
    SUPABASE_MGMT_API,
    get_r2_client,
    public_url,
)

WEBP_DIR = Path(__file__).parent.parent.parent / "images" / "cards_webp"
WORKERS = 10


def upload_file(s3, local_path: Path, storage_key: str):
    with open(local_path, "rb") as f:
        data = f.read()
    s3.put_object(
        Bucket=BUCKET_CARD_IMAGES,
        Key=storage_key,
        Body=data,
        ContentType="image/webp",
        CacheControl="public, max-age=31536000, immutable",
    )
    return storage_key


def update_expansion_urls(code: str, base_url: str):
    sql = (
        f"UPDATE cards SET image_url = '{base_url}/{code}/' "
        f"|| REPLACE(collector_number, '/', '_') || '.webp' "
        f"WHERE expansion_code = '{code}' AND collector_number LIKE '%/%'"
    )
    resp = requests.post(
        f"{SUPABASE_MGMT_API}/database/query",
        headers={"Authorization": f"Bearer {SUPABASE_ACCESS_TOKEN}"},
        json={"query": sql},
        timeout=60,
    )
    resp.raise_for_status()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-upload", action="store_true", help="Skip upload, only update DB")
    args = parser.parse_args()

    base_url = public_url(BUCKET_CARD_IMAGES, "").rstrip("/")
    expansion_dirs = sorted(
        d for d in WEBP_DIR.iterdir() if d.is_dir() and d.name != ".DS_Store"
    )

    if not args.skip_upload:
        s3 = get_r2_client()

        # Collect all files
        files = []
        for exp_dir in expansion_dirs:
            for webp in sorted(exp_dir.glob("*.webp")):
                key = f"{exp_dir.name}/{webp.name}"
                files.append((webp, key))

        total = len(files)
        print(f"Uploading {total} card images to R2 '{BUCKET_CARD_IMAGES}' ({WORKERS} workers)...")

        uploaded = 0
        failed = 0
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = {
                pool.submit(upload_file, s3, path, key): key
                for path, key in files
            }
            for future in as_completed(futures):
                key = futures[future]
                try:
                    future.result()
                    uploaded += 1
                    if uploaded % 100 == 0 or uploaded == total:
                        print(f"  {uploaded}/{total} uploaded...")
                except Exception as e:
                    failed += 1
                    print(f"  FAILED {key}: {e}")

        print(f"\nUpload complete: {uploaded} OK, {failed} failed")
        if failed:
            print("Fix failures and re-run, or use --skip-upload to only update DB")
            sys.exit(1)

    # Update DB URLs per expansion
    codes = [d.name for d in expansion_dirs]
    print(f"\nUpdating image_url for {len(codes)} expansions in Supabase...")
    for i, code in enumerate(codes, 1):
        update_expansion_urls(code, base_url)
        print(f"  [{i}/{len(codes)}] {code}")

    print("Done!")


if __name__ == "__main__":
    main()
