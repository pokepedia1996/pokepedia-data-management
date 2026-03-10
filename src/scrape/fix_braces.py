"""Replace {Type} with [Type] in JSON data files.

Fixes curly-brace type references (e.g. {Daun}, {VSTAR Power}) to use
square brackets ([Daun], [VSTAR Power]) across asiapokemon and
complete_expansion JSON files.
"""

import glob
import os
import re

DIRS = [
    os.path.join("data", "asiapokemon", "expansions"),
    os.path.join("data", "complete_expansion"),
]

PATTERN = re.compile(r"\{([A-Za-z][A-Za-z ]*)\}")


def fix_file(path: str) -> int:
    with open(path, encoding="utf-8") as f:
        text = f.read()
    new_text, count = PATTERN.subn(r"[\1]", text)
    if count:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)
    return count


def main() -> None:
    total = 0
    for d in DIRS:
        files = sorted(glob.glob(os.path.join(d, "*.json")))
        for path in files:
            count = fix_file(path)
            if count:
                print(f"  {path}: {count} replacements")
                total += count
    print(f"\nTotal: {total} replacements across all files.")


if __name__ == "__main__":
    main()
