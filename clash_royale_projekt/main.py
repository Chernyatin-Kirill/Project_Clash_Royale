# Для запуска введите в терминале uvicorn main:app --reload, терминал должен быть откоыт в диретктории где лежит main.ru
#(дизайн этот желто-фиолетовый сделала иишка думаю надо об этом предупредить хотя вы разрешили)
import csv
import json
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CARDS_CSV_PATH = DATA_DIR / "cards.csv"
DECKS_JSON_PATH = DATA_DIR / "decks.json"
STATIC_DIR = BASE_DIR / "static"
IMAGES_DIR = STATIC_DIR / "images"
CARD_IMAGES_DIR = IMAGES_DIR / "cards"
PLACEHOLDER_URL = "/static/images/placeholder.png"

app = FastAPI(title="Clash Royale Analytics")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower())
    return slug.strip("-")


def resolve_card_image(name: str) -> str:
    slug = slugify(name)
    candidate_path = CARD_IMAGES_DIR / f"{slug}.png"
    if candidate_path.is_file():
        return f"/static/images/cards/{slug}.png"
    return PLACEHOLDER_URL


def parse_elixir_number(elixir_raw: str) -> float:
    if not elixir_raw:
        return 0.0
    if str(elixir_raw).strip() == "?":
        return 0.5
    parts = re.findall(r"\d+(?:\.\d+)?", str(elixir_raw))
    if not parts:
        return 0.0
    numbers = [float(part) for part in parts]
    return sum(numbers) / len(numbers)


def derive_base_name(name: str) -> str:
    base_name = re.sub(r"\s+Evolution$", "", name.strip(), flags=re.IGNORECASE).strip()
    if base_name.lower().startswith("hero "):
        base_name = base_name[5:].strip()
    return base_name


def load_cards() -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    if not CARDS_CSV_PATH.is_file():
        return cards

    with CARDS_CSV_PATH.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            base_name = (row.get("base_name") or "").strip() or derive_base_name(name)
            elixir_str = (row.get("elixir") or "").strip()
            elixir_num = parse_elixir_number(elixir_str)
            if elixir_num == 0.5:
                elixir_str = "?"
            rarity = (row.get("rarity") or "").strip()
            role_raw = (row.get("role") or "").strip()
            roles_raw = (row.get("roles") or role_raw).strip()
            role_list = [role_item.strip().lower() for role_item in re.split(r"[;,|/]+", roles_raw) if role_item.strip()]
            if role_raw and role_raw.lower() not in role_list:
                role_list.insert(0, role_raw.lower())
            if rarity.lower() in {"чемпион", "champion"} and "hero" not in role_list:
                role_list.append("hero")
            year_raw = (row.get("year") or "").strip()
            try:
                year_val: int | str = int(year_raw) if year_raw else ""
            except ValueError:
                year_val = year_raw
            try:
                popularity = float((row.get("popularity") or 0))
            except ValueError:
                popularity = 0.0
            try:
                win_rate = float((row.get("win_rate") or 0))
            except ValueError:
                win_rate = 0.0
            cards.append(
                {
                    "name": name,
                    "base_name": base_name,
                    "slug": slugify(name),
                    "elixir_str": elixir_str,
                    "elixir_num": elixir_num,
                    "year": year_val,
                    "rarity": rarity,
                    "role": role_raw,
                    "role_list": role_list,
                    "popularity": popularity,
                    "win_rate": win_rate,
                    "icon_url": resolve_card_image(name),
                }
            )

    variants_by_base: dict[str, dict[str, str]] = {}
    for card in cards:
        base_key = card["base_name"].strip().lower()
        variant_entry = variants_by_base.setdefault(base_key, {})
        if "evo" in card["role_list"] and "evo_icon_url" not in variant_entry:
            variant_entry["evo_icon_url"] = card["icon_url"]
        if "hero" in card["role_list"] and "hero_icon_url" not in variant_entry:
            variant_entry["hero_icon_url"] = card["icon_url"]

    for card in cards:
        base_key = card["base_name"].strip().lower()
        variant_entry = variants_by_base.get(base_key, {})
        evo_slug_path = slugify(card["base_name"] + " Evolution") + ".png"
        evo_url = variant_entry.get("evo_icon_url") or (
            "/static/images/cards/" + evo_slug_path
            if (CARD_IMAGES_DIR / evo_slug_path).is_file()
            else ""
        )
        hero_slug_path = slugify("Hero " + card["base_name"]) + ".png"
        hero_url = variant_entry.get("hero_icon_url") or (
            "/static/images/cards/" + hero_slug_path
            if (CARD_IMAGES_DIR / hero_slug_path).is_file()
            else ""
        )
        card["has_evo_variant"] = bool(evo_url) or ("evo" in card["role_list"])
        card["has_hero_variant"] = bool(hero_url) or ("hero" in card["role_list"])
        card["evo_icon_url"] = evo_url or (card["icon_url"] if "evo" in card["role_list"] else "")
        card["hero_icon_url"] = hero_url or (card["icon_url"] if "hero" in card["role_list"] else "")

    return cards


def build_card_lookup(cards: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for card in cards:
        name_key = card["name"].strip().lower()
        if name_key not in lookup:
            lookup[name_key] = card
    return lookup


def load_decks(cards_by_name: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    if not DECKS_JSON_PATH.is_file():
        return []

    with DECKS_JSON_PATH.open("r", encoding="utf-8") as decks_file:
        raw_decks = json.load(decks_file)

    result: list[dict[str, Any]] = []
    for deck_index, deck in enumerate(raw_decks, start=1):
        raw_cards = deck.get("cards") or []
        enriched_cards: list[dict[str, Any]] = []
        elixir_values: list[float] = []
        for card_name in raw_cards:
            clean_name = str(card_name).strip()
            matched_card = cards_by_name.get(clean_name.lower())
            if matched_card:
                enriched_cards.append(matched_card)
                if matched_card["elixir_num"] > 0:
                    elixir_values.append(matched_card["elixir_num"])
            else:
                enriched_cards.append(
                    {
                        "name": clean_name,
                        "base_name": derive_base_name(clean_name),
                        "slug": slugify(clean_name),
                        "elixir_str": "?",
                        "elixir_num": 0.0,
                        "rarity": "Unknown",
                        "role": "",
                        "role_list": [],
                        "icon_url": resolve_card_image(clean_name),
                    }
                )
        tower_name = (deck.get("tower") or "Tower Princess").strip()
        tower_card = cards_by_name.get(tower_name.lower())
        tower_info = {
            "name": tower_name,
            "icon_url": tower_card["icon_url"] if tower_card else resolve_card_image(tower_name),
        }
        avg_elixir_raw = deck.get("avg_elixir")
        if avg_elixir_raw is None:
            avg_elixir = round(sum(elixir_values) / len(elixir_values), 1) if elixir_values else 0.0
        else:
            avg_elixir = float(avg_elixir_raw)
        win_rate = float(deck.get("win_rate", 0.0))
        result.append(
            {
                "id": deck.get("id", deck_index),
                "name": (deck.get("name") or f"Deck #{deck_index}").strip(),
                "win_rate": win_rate,
                "avg_elixir": avg_elixir,
                "tower": tower_info,
                "cards": enriched_cards,
                "card_names_lower": [card["name"].lower() for card in enriched_cards],
            }
        )

    return result


@app.get("/", response_class=HTMLResponse)
async def catalog_page(
    request: Request,
    year: str = Query(default=""),
    role: str = Query(default=""),
    rarity: str = Query(default=""),
    elixir: str = Query(default=""),
    sort: str = Query(default="popularity_desc"),
):
    cards = load_cards()
    filtered_cards = list(cards)
    year_filter: int | str = ""
    if year.strip():
        try:
            year_filter = int(year.strip())
            filtered_cards = [card for card in filtered_cards if card["year"] == year_filter]
        except ValueError:
            year_filter = year.strip()
            filtered_cards = [card for card in filtered_cards if str(card["year"]) == year_filter]
    if role.strip():
        role_lower = role.strip().lower()
        filtered_cards = [
            card for card in filtered_cards
            if role_lower in card["role_list"] or role_lower in card["role"].lower()
        ]
    if rarity.strip():
        rarity_lower = rarity.strip().lower()
        filtered_cards = [card for card in filtered_cards if card["rarity"].lower() == rarity_lower]
    if elixir.strip():
        elixir_str = elixir.strip()
        filtered_cards = [card for card in filtered_cards if card["elixir_str"] == elixir_str]

    if sort == "popularity_asc":
        filtered_cards.sort(key=lambda card: card["popularity"])
    elif sort == "win_rate_desc":
        filtered_cards.sort(key=lambda card: -card["win_rate"])
    elif sort == "win_rate_asc":
        filtered_cards.sort(key=lambda card: card["win_rate"])
    elif sort == "elixir_asc":
        filtered_cards.sort(key=lambda card: card["elixir_num"])
    elif sort == "elixir_desc":
        filtered_cards.sort(key=lambda card: -card["elixir_num"])
    elif sort == "year_asc":
        filtered_cards.sort(key=lambda card: (card["year"] == "", card["year"] if isinstance(card["year"], int) else 0))
    elif sort == "year_desc":
        filtered_cards.sort(key=lambda card: (card["year"] == "", -(card["year"] if isinstance(card["year"], int) else 0)))
    else:
        sort = "popularity_desc"
        filtered_cards.sort(key=lambda card: -card["popularity"])

    years = sorted({card["year"] for card in cards if isinstance(card["year"], int)}, reverse=True)
    elixirs = sorted(
        {card["elixir_str"] for card in cards if card["elixir_str"]},
        key=lambda elixir_value: (parse_elixir_number(elixir_value), elixir_value),
    )

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "active_page": "catalog",
            "cards": filtered_cards,
            "years": years,
            "elixirs": elixirs,
            "filters": {
                "year": year_filter,
                "role": role,
                "rarity": rarity,
                "elixir": elixir,
                "sort": sort,
            },
        },
    )


@app.get("/decks", response_class=HTMLResponse)
async def decks_page(
    request: Request,
    card: str = Query(default=""),
    sort: str = Query(default="none"),
    show_all: str = Query(default=""),
):
    cards = load_cards()
    cards_by_name = build_card_lookup(cards)
    all_decks = load_decks(cards_by_name)

    options_map: dict[str, dict[str, str]] = {}
    for card_item in cards:
        options_map[card_item["name"].lower()] = {
            "name": card_item["name"],
            "icon_url": card_item["icon_url"],
            "elixir_str": card_item["elixir_str"],
        }
    for deck in all_decks:
        for card_item in deck["cards"]:
            name_key = card_item["name"].lower()
            if name_key not in options_map:
                options_map[name_key] = {
                    "name": card_item["name"],
                    "icon_url": card_item["icon_url"],
                    "elixir_str": card_item["elixir_str"],
                }
    card_suggestions = sorted(options_map.values(), key=lambda item: item["name"].lower())

    query_clean = card.strip()
    show_all_flag = show_all.strip() in {"1", "true", "yes"}
    if query_clean:
        query_lower = query_clean.lower()
        filtered_decks = [
            deck for deck in all_decks if query_lower in deck["card_names_lower"]
        ]
    elif show_all_flag:
        filtered_decks = list(all_decks)
    else:
        filtered_decks = []

    if sort == "win_rate_desc":
        filtered_decks.sort(key=lambda deck: -deck["win_rate"])
    elif sort == "win_rate_asc":
        filtered_decks.sort(key=lambda deck: deck["win_rate"])
    elif sort == "elixir_asc":
        filtered_decks.sort(key=lambda deck: (deck["avg_elixir"], -deck["win_rate"]))
    elif sort == "elixir_desc":
        filtered_decks.sort(key=lambda deck: (-deck["avg_elixir"], -deck["win_rate"]))
    else:
        sort = "none"

    return templates.TemplateResponse(
        request=request,
        name="decks.html",
        context={
            "active_page": "decks",
            "decks": filtered_decks,
            "total_matched": len(filtered_decks),
            "total_all_decks": len(all_decks),
            "card_query": query_clean,
            "sort": sort,
            "show_all": show_all_flag,
            "card_suggestions": card_suggestions,
        },
    )


@app.get("/builder", response_class=HTMLResponse)
async def builder_page(request: Request):
    cards = load_cards()
    deck_cards: list[dict[str, Any]] = []
    tower_cards: list[dict[str, Any]] = []

    for card in cards:
        if "tower" in card["role_list"]:
            tower_cards.append(card)
        else:
            deck_cards.append(card)

    deck_cards.sort(key=lambda item: item["name"].lower())
    tower_cards.sort(key=lambda item: item["name"].lower())

    default_tower = next(
        (tower for tower in tower_cards if tower["name"].lower() == "tower princess"),
        tower_cards[0] if tower_cards else {
            "name": "Tower Princess",
            "base_name": "Tower Princess",
            "elixir_str": "0",
            "elixir_num": 0.0,
            "role_list": ["tower"],
            "icon_url": resolve_card_image("Tower Princess"),
        },
    )

    return templates.TemplateResponse(
        request=request,
        name="builder.html",
        context={
            "active_page": "builder",
            "deck_cards": deck_cards,
            "tower_cards": tower_cards,
            "default_tower": default_tower,
        },
    )
