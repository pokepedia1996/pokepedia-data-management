#!/usr/bin/env python3
"""
Upload WebP pack images to Supabase Storage and update expansions.pack_image_url.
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
BUCKET = "pack-images"
WEBP_DIR = Path(__file__).parent.parent.parent / "images" / "packs" / "webp"

# filename stem → expansion code
FILE_TO_CODE = {
    # S-P (Pedang & Perisai)
    "25th_anniversary_collection": "S8a",
    "arus_langit_biru": "S7R",
    "astral_gelap_gulita": "S6K",
    "dua_pilar_petarung": "S5a",
    "ganjur_salju_perak": "S6H",
    "koleksi_vmax_berkilau_a": "SC3a",
    "koleksi_vmax_berkilau_b": "SC3b",
    "para_eevee_pahlawan": "S6a",
    "pedang_perisai_a": "SC1a",
    "pedang_perisai_b": "SC1b",
    "pencakar_langit_sempurna": "S7D",
    "pengamat_waktu": "S10D",
    "penyulap_ruang": "S10P",
    "pertarungan_daerah": "S9a",
    "fantom_kegelapan": "S10a",
    "pokemon_go": "S10b",
    "serangan_beruntun": "S5R",
    "serangan_tunggal": "S5I",
    "star_birth": "S9",
    "teknik_fusion": "S8",
    "vmax_klimaks": "S8b",
    # SM (Matahari & Bulan)
    "bayangan_tersembunyi_a": "AS3a",
    "bayangan_tersembunyi_b": "AS3b",
    "hantaman_pertama_a": "AS1a",
    "hantaman_pertama_b": "AS1b",
    "kebangkitan_legenda_a": "AS2a",
    "kebangkitan_legenda_b": "AS2b",
    "koleksi_tag_team_a": "AC3a",
    "koleksi_tag_team_b": "AC3b",
    "penguasa_langit_a": "AS4a",
    "penguasa_langit_b": "AS4b",
}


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


def update_expansion_pack_image_url(code: str, url: str):
    resp = requests.post(
        f"{MGMT_API}/database/query",
        headers={"Authorization": f"Bearer {ACCESS_TOKEN}"},
        json={"query": f"UPDATE expansions SET pack_image_url = '{url}' WHERE code = '{code}'"},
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
    for series_dir in sorted(WEBP_DIR.iterdir()):
        if not series_dir.is_dir():
            continue
        for webp in sorted(series_dir.glob("*.webp")):
            code = FILE_TO_CODE.get(webp.stem)
            if not code:
                print(f"  [skip] No mapping for {series_dir.name}/{webp.name}")
                continue
            files.append((webp, f"{series_dir.name}/{webp.name}", code))

    print(f"\nUploading {len(files)} files...")
    code_to_url = {}
    for i, (local_path, storage_path, code) in enumerate(files, 1):
        with open(local_path, "rb") as f:
            data = f.read()
        try:
            supabase.storage.from_(BUCKET).upload(
                storage_path, data,
                {"content-type": "image/webp", "upsert": "true"},
            )
        except Exception as e:
            if "already exists" not in str(e).lower() and "23505" not in str(e):
                print(f"\n  ERROR uploading {storage_path}: {e}")
                sys.exit(1)

        url = f"{PROJECT_URL}/storage/v1/object/public/{BUCKET}/{storage_path}"
        code_to_url[code] = url
        print(f"  [{i}/{len(files)}] {storage_path} → {code}")

    print(f"\nUpdating {len(code_to_url)} expansions in Supabase...")
    for code, url in code_to_url.items():
        update_expansion_pack_image_url(code, url)
    print("Done!")


if __name__ == "__main__":
    main()
