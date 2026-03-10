#!/usr/bin/env python3
"""Upload WebP pack images to Cloudflare R2 and update expansions.pack_image_url."""
import sys
from pathlib import Path

import requests

from src.r2.config import (
    BUCKET_PACK_IMAGES,
    SUPABASE_ACCESS_TOKEN,
    SUPABASE_MGMT_API,
    get_r2_client,
    public_url,
)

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


def update_expansion_pack_image_url(code: str, url: str):
    resp = requests.post(
        f"{SUPABASE_MGMT_API}/database/query",
        headers={"Authorization": f"Bearer {SUPABASE_ACCESS_TOKEN}"},
        json={"query": f"UPDATE expansions SET pack_image_url = '{url}' WHERE code = '{code}'"},
        timeout=30,
    )
    resp.raise_for_status()


def main():
    s3 = get_r2_client()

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

    print(f"Uploading {len(files)} files to R2 '{BUCKET_PACK_IMAGES}'...")
    code_to_url = {}
    for i, (local_path, storage_path, code) in enumerate(files, 1):
        with open(local_path, "rb") as f:
            data = f.read()

        s3.put_object(
            Bucket=BUCKET_PACK_IMAGES,
            Key=storage_path,
            Body=data,
            ContentType="image/webp",
            CacheControl="public, max-age=31536000, immutable",
        )

        url = public_url(BUCKET_PACK_IMAGES, storage_path)
        code_to_url[code] = url
        print(f"  [{i}/{len(files)}] {storage_path} → {code}")

    print(f"\nUpdating {len(code_to_url)} expansions in Supabase DB...")
    for code, url in code_to_url.items():
        update_expansion_pack_image_url(code, url)
    print("Done!")


if __name__ == "__main__":
    main()
