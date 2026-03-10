from __future__ import annotations

import re
from pathlib import PurePosixPath

from bs4 import BeautifulSoup, Tag

from src.asiapokemon.models import Ability, Attack, Card


def _extract_energy_type_from_img(img: Tag) -> str:
    """Extract energy type name from an energy icon img src.

    src like: https://asia.pokemon-card.com/various_images/energy/Fighting.png
    """
    src = img.get("src", "")
    name = PurePosixPath(src).stem  # e.g. "Fighting"
    return name


def _parse_attacks_and_abilities(
    skill_div: Tag,
) -> tuple[list[Attack], list[Ability], str | None, str | None]:
    """Parse the skillInformation div for attacks, abilities, and trainer info.

    Returns (attacks, abilities, trainer_subtype, effect_text).

    HTML patterns:
    - Pokemon attacks: h3 "Serangan", then .skill divs with skillName, skillCost imgs, skillDamage
    - Abilities: skillName starts with "[Ability]"
    - Trainer cards: h3 contains "Item"/"Supporter"/"Stadium"/"Pokémon Tool",
      .skillEffect has the effect text, skillName is empty
    - Energy cards: h3 contains "Energi Dasar" or "Energi Spesial"
    """
    attacks: list[Attack] = []
    abilities: list[Ability] = []
    trainer_subtype: str | None = None
    effect_text: str | None = None

    h3 = skill_div.find("h3", class_="commonHeader")
    header_text = h3.get_text(strip=True) if h3 else ""

    # Determine if this is a Trainer or Energy card based on the h3 header
    trainer_types = ["Item", "Supporter", "Stadium", "Pokémon Tool"]
    for tt in trainer_types:
        if tt in header_text:
            trainer_subtype = tt
            break

    is_energy = "Energi" in header_text

    # Parse each skill div
    skill_divs = skill_div.find_all("div", class_="skill")
    for skill in skill_divs:
        skill_name_el = skill.find("span", class_="skillName")
        skill_cost_el = skill.find("span", class_="skillCost")
        skill_damage_el = skill.find("span", class_="skillDamage")
        skill_effect_el = skill.find("p", class_="skillEffect")

        raw_name = skill_name_el.get_text(strip=True) if skill_name_el else ""
        damage = skill_damage_el.get_text(strip=True) if skill_damage_el else ""
        description = skill_effect_el.get_text(strip=True) if skill_effect_el else ""

        # If this is a Trainer or Energy card, capture effect text
        if trainer_subtype or is_energy:
            if description:
                effect_text = description
            continue

        # Check if this is an ability (name starts with [Ability])
        if raw_name.startswith("[Ability]"):
            ability_name = raw_name.replace("[Ability]", "").strip()
            abilities.append(Ability(
                name=ability_name,
                ability_type="Ability",
                description=description,
            ))
            continue

        # Parse energy costs from img tags in skillCost
        energy_cost: list[str] = []
        if skill_cost_el:
            for img in skill_cost_el.find_all("img"):
                energy_cost.append(_extract_energy_type_from_img(img))

        attacks.append(Attack(
            name=raw_name,
            energy_cost=energy_cost,
            damage=damage if damage else None,
            description=description if description else None,
        ))

    return attacks, abilities, trainer_subtype, effect_text


def parse_card_detail(html: str, card_id: int, expansion_code: str, expansion_name: str) -> Card:
    """Parse a card detail page and return a Card object.

    HTML structure:
    - h1.pageHeader: optional span.evolveMarker ("basic", "Stage 1", "Stage 2") + name
    - p.mainInfomation: HP number + type energy img (Pokemon only)
    - div.skillInformation: attacks/abilities or trainer effect
    - div.subInformation: weakness/resistance/retreat table (Pokemon only)
    - section.expansionColumn: card number (alpha + collectorNumber)
    - section.extraInformationColumn: evolution, pokedex, illustrator
    - section.imageColumn: card image
    """
    soup = BeautifulSoup(html, "lxml")

    # === Name and evolution stage ===
    h1 = soup.find("h1", class_="pageHeader")
    evolve_marker = h1.find("span", class_="evolveMarker") if h1 else None
    evolution_stage = evolve_marker.get_text(strip=True) if evolve_marker else None

    # Name is the h1 text minus the evolve marker
    if h1:
        name = h1.get_text(strip=True)
        if evolution_stage:
            name = name.replace(evolution_stage, "", 1).strip()
    else:
        name = f"Unknown Card {card_id}"

    # Normalize GX suffix: ensure "Name GX" not "NameGX" or "Name-GX"
    name = re.sub(r"-GX$", " GX", name)
    name = re.sub(r"([^\s])GX$", r"\1 GX", name)

    # === HP and type (Pokemon only) ===
    hp: int | None = None
    card_type: str | None = None
    main_info = soup.find("p", class_="mainInfomation")
    if main_info:
        hp_el = main_info.find("span", class_="number")
        if hp_el:
            hp_text = hp_el.get_text(strip=True)
            hp = int(hp_text) if hp_text.isdigit() else None

        type_img = main_info.find("img")
        if type_img:
            card_type = _extract_energy_type_from_img(type_img)

    # === Attacks, abilities, trainer info ===
    attacks: list[Attack] = []
    abilities: list[Ability] = []
    trainer_subtype: str | None = None
    effect_text: str | None = None

    skill_div = soup.find("div", class_="skillInformation")
    if skill_div:
        attacks, abilities, trainer_subtype, effect_text = _parse_attacks_and_abilities(skill_div)

    # === Determine category ===
    if main_info and hp is not None:
        category = "Pokemon"
    elif trainer_subtype:
        category = "Trainer"
    else:
        # Check the h3 header for "Energi"
        h3 = skill_div.find("h3", class_="commonHeader") if skill_div else None
        h3_text = h3.get_text(strip=True) if h3 else ""
        if "Energi" in h3_text:
            category = "Energy"
        else:
            category = "Trainer"  # fallback

    # === Weakness, resistance, retreat (Pokemon only) ===
    weakness: dict[str, str] | None = None
    resistance: dict[str, str] | None = None
    retreat_cost: int | None = None

    sub_info = soup.find("div", class_="subInformation")
    if sub_info:
        weak_td = sub_info.find("td", class_="weakpoint")
        if weak_td:
            weak_img = weak_td.find("img")
            weak_text = weak_td.get_text(strip=True)
            if weak_img and weak_text != "--":
                modifier = re.sub(r"[^\×x×\d+\-]", "", weak_text)
                weakness = {
                    "type": _extract_energy_type_from_img(weak_img),
                    "modifier": modifier if modifier else "×2",
                }

        resist_td = sub_info.find("td", class_="resist")
        if resist_td:
            resist_img = resist_td.find("img")
            resist_text = resist_td.get_text(strip=True)
            if resist_img and resist_text != "--":
                modifier = re.sub(r"[^\d\-]", "", resist_text)
                resistance = {
                    "type": _extract_energy_type_from_img(resist_img),
                    "modifier": f"-{modifier}" if modifier and not modifier.startswith("-") else modifier,
                }

        escape_td = sub_info.find("td", class_="escape")
        if escape_td:
            retreat_cost = len(escape_td.find_all("img"))

    # === Card number (split into regulation mark, expansion mark, collector number) ===
    exp_col = soup.find("section", class_="expansionColumn")
    regulation_mark = ""
    collector_number = ""
    expansion_mark = ""
    if exp_col:
        alpha = exp_col.find("span", class_="alpha")
        collector = exp_col.find("span", class_="collectorNumber")
        regulation_mark = alpha.get_text(strip=True) if alpha else ""
        collector_number = collector.get_text(strip=True) if collector else ""

        # Extract expansion code from image: idn_MAAL_exp.png → MAAL I
        # Locale prefix maps to region letter: idn → I (Indonesian)
        locale_to_letter = {"idn": "I"}
        symbol_span = exp_col.find("span", class_="expansionSymbol")
        if symbol_span:
            img = symbol_span.find("img")
            if img:
                src = img.get("src", "")
                filename = src.rsplit("/", 1)[-1]           # idn_MAAL_exp.png
                stem = filename.replace("_exp.png", "")     # idn_MAAL
                parts = stem.split("_", 1)                  # ["idn", "MAAL"]
                if len(parts) == 2:
                    locale, code = parts
                    letter = locale_to_letter.get(locale, "")
                    expansion_mark = f"{code} {letter}".strip()

    # === Extra information (evolution, pokedex, illustrator) ===
    extra_col = soup.find("section", class_="extraInformationColumn")
    evolves_from: str | None = None
    pokedex: dict | None = None
    illustrator: str | None = None
    rarity: str | None = None

    if extra_col:
        # Evolution chain
        evolution_div = extra_col.find("div", class_="evolution")
        if evolution_div and evolution_stage and evolution_stage.lower() != "basic":
            # Find the step before the active one
            steps = evolution_div.find_all("li", class_="step")
            for i, step in enumerate(steps):
                if "active" in step.get("class", []):
                    if i > 0:
                        prev_link = steps[i - 1].find("a")
                        if prev_link:
                            evolves_from = prev_link.get_text(strip=True)
                    break

        # Pokedex info
        extra_info = extra_col.find("div", class_="extraInformation")
        if extra_info:
            h3 = extra_info.find("h3")
            if h3:
                h3_text = h3.get_text(strip=True)
                # Parse "No.307 Pokémon Meditasi"
                dex_match = re.match(r"No\.(\d+)\s+(.+)", h3_text)
                dex_number = int(dex_match.group(1)) if dex_match else None
                species = dex_match.group(2) if dex_match else h3_text

                size_p = extra_info.find("p", class_="size")
                height = ""
                weight = ""
                if size_p:
                    values = size_p.find_all("span", class_="value")
                    if len(values) >= 1:
                        height = values[0].get_text(strip=True)
                    if len(values) >= 2:
                        weight = values[1].get_text(strip=True)

                desc_p = extra_info.find("p", class_="discription")  # Note: typo in source HTML
                description = desc_p.get_text(strip=True) if desc_p else ""

                pokedex = {
                    "number": dex_number,
                    "species": species,
                    "height": height,
                    "weight": weight,
                    "description": description,
                }

        # Illustrator
        illustrator_div = extra_col.find("div", class_="illustrator")
        if illustrator_div:
            illust_link = illustrator_div.find("a")
            if illust_link:
                illustrator = illust_link.get_text(strip=True)

    # === Image URL ===
    img_col = soup.find("section", class_="imageColumn")
    image_url = ""
    if img_col:
        img = img_col.find("img")
        if img:
            image_url = img.get("src", "")

    # === Detail URL ===
    detail_url = f"/id/card-search/detail/{card_id}/"

    return Card(
        id=card_id,
        category=category,
        name=name,
        hp=hp,
        card_type=card_type,
        evolution_stage=evolution_stage,
        evolves_from=evolves_from,
        abilities=abilities,
        attacks=attacks,
        weakness=weakness,
        resistance=resistance,
        retreat_cost=retreat_cost,
        regulation_mark=regulation_mark,
        collector_number=collector_number,
        expansion_mark=expansion_mark,
        rarity=rarity,
        illustrator=illustrator,
        pokedex=pokedex,
        image_url=image_url,
        expansion_code=expansion_code,
        expansion_name=expansion_name,
        detail_url=detail_url,
        trainer_subtype=trainer_subtype,
        effect_text=effect_text,
    )
