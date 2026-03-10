#!/usr/bin/env python3
"""Convert PNG images to WebP format."""

from pathlib import Path
from PIL import Image

ROOT_DIR = Path(__file__).parent.parent.parent
PACKS_DIR = ROOT_DIR / "images" / "packs"
PACK_FOLDERS = ["S-P", "SM"]
PACK_OUTPUT = PACKS_DIR / "webp"

ASIA_DIR = ROOT_DIR / "images" / "asiapokemon"
ASIA_OUTPUT = ROOT_DIR / "images" / "webp" / "asiapokemon"

QUALITY = 90
METHOD = 4


def convert_folder(src_dir: Path, out_dir: Path) -> tuple[int, int, int]:
    out_dir.mkdir(parents=True, exist_ok=True)

    total_original = 0
    total_converted = 0
    count = 0

    for png_path in sorted(src_dir.glob("*.png")):
        out_path = out_dir / (png_path.stem + ".webp")

        if out_path.exists():
            print(f"  [skip] {png_path.name}")
            continue

        original_size = png_path.stat().st_size
        with Image.open(png_path) as img:
            img.save(out_path, format="WEBP", quality=QUALITY, method=METHOD)

        converted_size = out_path.stat().st_size
        savings = (1 - converted_size / original_size) * 100
        print(f"  {png_path.name} -> {out_path.name}  ({original_size // 1024}KB -> {converted_size // 1024}KB, -{savings:.0f}%)")

        total_original += original_size
        total_converted += converted_size
        count += 1

    return count, total_original, total_converted


def main():
    total_count = 0
    total_original = 0
    total_converted = 0

    # Convert pack images
    for folder in PACK_FOLDERS:
        print(f"\npacks/{folder}/")
        count, orig, conv = convert_folder(PACKS_DIR / folder, PACK_OUTPUT / folder)
        total_count += count
        total_original += orig
        total_converted += conv

    # Convert asiapokemon card images
    for subfolder in sorted(ASIA_DIR.iterdir()):
        if not subfolder.is_dir():
            continue
        print(f"\nasiapokemon/{subfolder.name}/")
        count, orig, conv = convert_folder(subfolder, ASIA_OUTPUT / subfolder.name)
        total_count += count
        total_original += orig
        total_converted += conv

    if total_count > 0:
        overall_savings = (1 - total_converted / total_original) * 100
        print(f"\nConverted {total_count} files: {total_original // 1024}KB -> {total_converted // 1024}KB (-{overall_savings:.0f}%)")
    else:
        print("\nAll files already converted.")


if __name__ == "__main__":
    main()
