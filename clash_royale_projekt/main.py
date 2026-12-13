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
    candidate = CARD_IMAGES_DIR / f"{slug}.png"
    if candidate.is_file():
        return f"/static/images/cards/{slug}.png"
    return PLACEHOLDER_URL
def parse_elixir_number(elixir_raw: str) -> float:
    if not elixir_raw:
        return 0.0
    parts = re.findall(r"\d+(?:\.\d+)?", str(elixir_raw))
    if not parts:
        return 0.0
    nums = [float(x) for x in parts]
    return sum(nums) / len(nums)
def load_cards() -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    if not CARDS_CSV_PATH.is_file():
        return cards
    with CARDS_CSV_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            elixir_str = (row.get("elixir") or "").strip()
            rarity = (row.get("rarity") or "").strip()
            role_raw = (row.get("role") or "").strip()
            role_list = [r.strip().lower() for r in re.split(r"[;,|/]+", role_raw) if r.strip()]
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
                    "slug": slugify(name),
                    "elixir_str": elixir_str,
                    "elixir_num": parse_elixir_number(elixir_str),
                    "year": year_val,
                    "rarity": rarity,
                    "role": role_raw,
                    "role_list": role_list,
                    "popularity": popularity,
                    "win_rate": win_rate,
                    "icon_url": resolve_card_image(name),
                }
            )
    return cards
def build_card_lookup(cards: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for c in cards:
        key = c["name"].strip().lower()
        if key not in lookup:
            lookup[key] = c
    return lookup
def load_decks(cards_by_name: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    if not DECKS_JSON_PATH.is_file():
        return []
    with DECKS_JSON_PATH.open("r", encoding="utf-8") as f:
        raw_decks = json.load(f)
    result: list[dict[str, Any]] = []
    for idx, d in enumerate(raw_decks, start=1):
        raw_cards = d.get("cards") or []
        enriched_cards: list[dict[str, Any]] = []
        elixir_values: list[float] = []
        for cname in raw_cards:
            c_clean = str(cname).strip()
            matched = cards_by_name.get(c_clean.lower())
            if matched:
                enriched_cards.append(matched)
                if matched["elixir_num"] > 0:
                    elixir_values.append(matched["elixir_num"])
            else:
                enriched_cards.append(
                    {
                        "name": c_clean,
                        "slug": slugify(c_clean),
                        "elixir_str": "?",
                        "elixir_num": 0.0,
                        "rarity": "Unknown",
                        "role": "",
                        "role_list": [],
                        "icon_url": resolve_card_image(c_clean),
                    }
                )
        tower_name = (d.get("tower") or "Tower Princess").strip()
        tower_card = cards_by_name.get(tower_name.lower())
        tower_info = {
            "name": tower_name,
            "icon_url": tower_card["icon_url"] if tower_card else resolve_card_image(tower_name),
        }
        avg_elixir_raw = d.get("avg_elixir")
        if avg_elixir_raw is None:
            avg_elixir = round(sum(elixir_values) / len(elixir_values), 1) if elixir_values else 0.0
        else:
            avg_elixir = float(avg_elixir_raw)
        win_rate = float(d.get("win_rate", 0.0))
        result.append(
            {
                "id": d.get("id", idx),
                "name": (d.get("name") or f"Deck #{idx}").strip(),
                "win_rate": win_rate,
                "avg_elixir": avg_elixir,
                "tower": tower_info,
                "cards": enriched_cards,
                "card_names_lower": [c["name"].lower() for c in enriched_cards],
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
    filtered = list(cards)
    year_filter: int | str = ""
    if year.strip():
        try:
            year_filter = int(year.strip())
            filtered = [c for c in filtered if c["year"] == year_filter]
        except ValueError:
            year_filter = year.strip()
            filtered = [c for c in filtered if str(c["year"]) == year_filter]
    if role.strip():
        r_low = role.strip().lower()
        filtered = [c for c in filtered if r_low in c["role_list"] or r_low in c["role"].lower()]
    if rarity.strip():
        rar_low = rarity.strip().lower()
        filtered = [c for c in filtered if c["rarity"].lower() == rar_low]
    if elixir.strip():
        el_str = elixir.strip()
        filtered = [c for c in filtered if c["elixir_str"] == el_str]
    if sort == "popularity_asc":
        filtered.sort(key=lambda c: c["popularity"])
    elif sort == "win_rate_desc":
        filtered.sort(key=lambda c: -c["win_rate"])
    elif sort == "win_rate_asc":
        filtered.sort(key=lambda c: c["win_rate"])
    elif sort == "elixir_asc":
        filtered.sort(key=lambda c: c["elixir_num"])
    elif sort == "elixir_desc":
        filtered.sort(key=lambda c: -c["elixir_num"])
    elif sort == "year_asc":
        filtered.sort(key=lambda c: (c["year"] == "", c["year"] if isinstance(c["year"], int) else 0))
    elif sort == "year_desc":
        filtered.sort(key=lambda c: (c["year"] == "", -(c["year"] if isinstance(c["year"], int) else 0)))
    else:
        sort = "popularity_desc"
        filtered.sort(key=lambda c: -c["popularity"])
    years = sorted({c["year"] for c in cards if isinstance(c["year"], int)}, reverse=True)
    elixirs = sorted(
        {c["elixir_str"] for c in cards if c["elixir_str"]},
        key=lambda s: (parse_elixir_number(s), s),
    )
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "active_page": "catalog",
            "cards": filtered,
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
    for c in cards:
        options_map[c["name"].lower()] = {
            "name": c["name"],
            "icon_url": c["icon_url"],
            "elixir_str": c["elixir_str"],
        }
    for d in all_decks:
        for c in d["cards"]:
            key = c["name"].lower()
            if key not in options_map:
                options_map[key] = {
                    "name": c["name"],
                    "icon_url": c["icon_url"],
                    "elixir_str": c["elixir_str"],
                }
    card_suggestions = sorted(options_map.values(), key=lambda item: item["name"].lower())
    query_clean = card.strip()
    show_all_flag = show_all.strip() in {"1", "true", "yes"}
    if query_clean:
        q_low = query_clean.lower()
        filtered_decks = [
            d for d in all_decks if q_low in d["card_names_lower"]
        ]
    elif show_all_flag:
        filtered_decks = list(all_decks)
    else:
        filtered_decks = []
    if sort == "win_rate_desc":
        filtered_decks.sort(key=lambda d: -d["win_rate"])
    elif sort == "win_rate_asc":
        filtered_decks.sort(key=lambda d: d["win_rate"])
    elif sort == "elixir_asc":
        filtered_decks.sort(key=lambda d: (d["avg_elixir"], -d["win_rate"]))
    elif sort == "elixir_desc":
        filtered_decks.sort(key=lambda d: (-d["avg_elixir"], -d["win_rate"]))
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