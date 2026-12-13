from pathlib import Path
import re
import pandas as pd
SRC_DIR = Path(r"B:\clash_royale_projekt\Cards_icon\cr-api-assets-master\cards-150")
DST_DIR = Path("static/images/cards")
DST_DIR.mkdir(parents=True, exist_ok=True)
df = pd.read_csv("data/cards.csv")
src_files = {f.stem.lower(): f for f in SRC_DIR.glob("*.png")}
placeholder_path = Path("static/images/placeholder.png")
if not placeholder_path.exists() and src_files:
    first_img = next(iter(src_files.values()))
    placeholder_path.write_bytes(first_img.read_bytes())
copied = 0
missing = []
for _, row in df.iterrows():
    name = str(row["name"]).strip()
    slug = str(row["slug"]).strip()
    target = DST_DIR / f"{slug}.png"
    candidates = [
        slug,
        slug.replace("-", ""),
        re.sub(r"[^a-z0-9]", "", name.lower()),
    ]
    if name.endswith(" Evolution"):
        base_clean = re.sub(r"[^a-z0-9]", "", name.replace(" Evolution", "").lower())
        candidates.extend([
            f"{base_clean}-ev1",
            f"{base_clean}ev1",
            f"{base_clean}-evo",
            f"{base_clean}evo",
        ])
    found = None
    for cand in candidates:
        if cand in src_files:
            found = src_files[cand]
            break
    if found:
        target.write_bytes(found.read_bytes())
        copied += 1
    else:
        missing.append((name, f"{slug}.png"))
print(f"Скопировано: {copied}")
print(f"Не найдено: {len(missing)}")
for name, fname in missing:
    print(f"  - {name} -> {fname}")