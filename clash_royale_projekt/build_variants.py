import csv
import json
import re
from pathlib import Path
CARDS_CSV = Path("data/cards.csv")
OUT_JSON = Path("data/card_variants.json")
CARD_IMAGES_DIR = Path("static/images/cards")
def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
def icon_path(name: str) -> str:
    slug = slugify(name)
    candidate = CARD_IMAGES_DIR / f"{slug}.png"
    if candidate.is_file():
        return f"/static/images/cards/{slug}.png"
    return f"/static/images/cards/{slug}.png"
def main() -> None:
    if not CARDS_CSV.is_file():
        raise FileNotFoundError(f"Не найден {CARDS_CSV}")
    grouped: dict[str, dict] = {}
    with CARDS_CSV.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            base_name = (row.get("base_name") or "").strip() or name
            roles = [r.strip().lower() for r in (row.get("roles") or row.get("role") or "").split(",") if r.strip()]
            rarity = (row.get("rarity") or "").strip().lower()
            entry = grouped.setdefault(
                base_name,
                {
                    "base_name": base_name,
                    "normal": None,
                    "normal_icon": icon_path(base_name),
                    "evo": None,
                    "evo_icon": None,
                    "hero": None,
                    "hero_icon": None,
                    "is_champion": False,
                    "limit_other_special_slots_to_one": False,
                },
            )
            is_evo = "evo" in roles or "evolution" in name.lower()
            is_hero = "hero" in roles or name.lower().startswith("hero ") or rarity in {"чемпион", "champion"}
            is_champ = rarity in {"чемпион", "champion"}
            if is_champ:
                entry["is_champion"] = True
            if is_evo:
                entry["evo"] = name
                entry["evo_icon"] = icon_path(name)
            if is_hero:
                entry["hero"] = name
                entry["hero_icon"] = icon_path(name)
            if not is_evo and not is_hero:
                entry["normal"] = name
                entry["normal_icon"] = icon_path(name)
            elif name == base_name:
                entry["normal"] = name
                entry["normal_icon"] = icon_path(name)
            if "archer queen" in base_name.lower() and is_evo:
                entry["limit_other_special_slots_to_one"] = True
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(grouped, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Сформирован {OUT_JSON} для {len(grouped)} базовых карт.")
if __name__ == "__main__":
    main()