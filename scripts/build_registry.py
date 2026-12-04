"""Step 2: Build canonical entity registry and alias map from cached HSR sources."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache"
SRR_DIR = CACHE_DIR / "starrailres"
FANDOM_DIR = CACHE_DIR / "fandom"

ALIAS_MAP_PATH = ROOT / "scripts" / "alias_map.json"
ENTITIES_PATH = ROOT / "scripts" / "entities.json"

# Explicit cross-source / alternate-form canonical merges.
DEFAULT_ALIAS_TO_CANONICAL: dict[str, str] = {
    "{NICKNAME}": "Trailblazer",
    "Dan Heng • Imbibitor Lunae": "Dan Heng",
    "Dan Heng • Permansor Terrae": "Dan Heng",
    "The Herta": "Herta",
    "Himeko • Nova": "Himeko",
    "Robin • Summeretto": "Robin",
    "Aventurine • Waveflair": "Aventurine",
    "Aeon ★ Aha": "Aha",
    "IPC": "Interastral Peace Corporation",
    "Belobog": "Jarilo-VI",
    "Luofu": "The Xianzhou Luofu",
    "Xianzhou Luofu": "The Xianzhou Luofu",
}

# Explicit category overrides where Fandom tagging is broader or ambiguous.
CATEGORY_OVERRIDES: dict[str, str] = {
    "Herta Space Station": "Worlds",
    "Astral Express": "Worlds",
    "Astral Express Crew": "Factions",
    "The Nameless": "Factions",
}

SKIP_TITLE_PATTERNS = (
    "(Disambiguation)",
    "List of ",
)


def safe_filename(name: str) -> str:
    """Convert an entity title to a Windows-safe Markdown filename stem."""
    cleaned = re.sub(r'[<>:"/\\|?*]', "", name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned


def load_json(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def should_skip_title(title: str) -> bool:
    return any(pat in title for pat in SKIP_TITLE_PATTERNS)


def build_registry() -> tuple[dict[str, str], list[dict]]:
    cats: dict[str, list[str]] = load_json(FANDOM_DIR / "categories.json")
    srr_chars: dict[str, dict] = load_json(SRR_DIR / "characters.json")
    srr_paths: dict[str, dict] = load_json(SRR_DIR / "paths.json")

    alias_map = dict(DEFAULT_ALIAS_TO_CANONICAL)

    # Auto-detect any "Base • Variant" character names from StarRailRes.
    srr_names = {v["name"] for v in srr_chars.values()}
    for v in srr_chars.values():
        name = v["name"]
        if " • " in name:
            base = name.split(" • ", 1)[0].strip()
            if base in srr_names and name not in alias_map:
                alias_map[name] = base

    # Priority: Aeons > Characters > Worlds > Factions > Paths > Concepts.
    ordered_buckets: list[tuple[str, list[str]]] = [
        ("Aeons", cats.get("Category:Aeon_Characters", [])),
        ("Characters", cats.get("Category:Playable_Characters", [])),
        ("Worlds", cats.get("Category:Worlds", [])),
        ("Factions", cats.get("Category:Factions", [])),
        ("Paths", [p["name"] for p in srr_paths.values()]),
        ("Concepts", cats.get("Category:Lore", [])),
    ]

    entities: dict[str, dict] = {}

    def ensure_entity(canonical: str, category: str) -> dict:
        cat = CATEGORY_OVERRIDES.get(canonical, category)
        if canonical not in entities:
            fname = safe_filename(canonical)
            entities[canonical] = {
                "canonical_name": canonical,
                "category": cat,
                "target_path": f"content/{cat}/{fname}.md",
                "aliases": [],
                "srr_char_ids": [],
                "srr_path_ids": [],
                "fandom_titles": [],
            }
        return entities[canonical]

    # 1. Register Fandom entities in category priority order.
    for cat_name, titles in ordered_buckets:
        if cat_name == "Paths":
            continue
        for title in titles:
            if should_skip_title(title):
                continue
            canonical = alias_map.get(title, title)
            ent = ensure_entity(canonical, cat_name)
            if title != canonical and title not in ent["aliases"]:
                ent["aliases"].append(title)
            if title not in ent["fandom_titles"]:
                ent["fandom_titles"].append(title)

    # 2. Merge StarRailRes Paths into Paths/ (or existing Concepts/Paths match).
    path_names = {p["name"] for p in srr_paths.values()}
    for pid, pinfo in srr_paths.items():
        pname = pinfo["name"]
        # If Fandom Lore already registered this Path under Concepts, promote it to Paths.
        if pname in entities:
            entities[pname]["category"] = "Paths"
            entities[pname]["target_path"] = f"content/Paths/{safe_filename(pname)}.md"
            ent = entities[pname]
        else:
            ent = ensure_entity(pname, "Paths")
        if pid not in ent["srr_path_ids"]:
            ent["srr_path_ids"].append(pid)

    # Ensure Trailblaze and other Lore-only Paths stay nicely grouped if needed later;
    # keep StarRailRes playable Paths in Paths/ cleanly.
    _ = path_names

    # 3. Merge StarRailRes Characters into canonical Character entities.
    for cid, cinfo in srr_chars.items():
        raw_name = cinfo["name"]
        canonical = alias_map.get(raw_name, raw_name)
        ent = ensure_entity(canonical, "Characters")
        if raw_name != canonical and raw_name != "{NICKNAME}" and raw_name not in ent["aliases"]:
            ent["aliases"].append(raw_name)
        if cid not in ent["srr_char_ids"]:
            ent["srr_char_ids"].append(cid)

    # Attach any standalone manual aliases (e.g., IPC, Belobog, Luofu) to existing entities.
    for alias, canonical in alias_map.items():
        if canonical in entities and alias != "{NICKNAME}" and alias not in entities[canonical]["aliases"]:
            entities[canonical]["aliases"].append(alias)

    # 4. Validate uniqueness of target_path and alias conflicts.
    seen_paths: dict[str, str] = {}
    path_collisions: list[tuple[str, str, str]] = []
    for cname, ent in entities.items():
        tp = ent["target_path"].lower()
        if tp in seen_paths:
            path_collisions.append((tp, seen_paths[tp], cname))
        else:
            seen_paths[tp] = cname

    alias_conflicts: list[tuple[str, str, str]] = []
    seen_aliases: dict[str, str] = {}
    for cname, ent in entities.items():
        for a in ent["aliases"]:
            key = a.lower()
            if key in seen_aliases and seen_aliases[key] != cname:
                alias_conflicts.append((a, seen_aliases[key], cname))
            seen_aliases[key] = cname

    if path_collisions or alias_conflicts:
        raise RuntimeError(
            f"Validation failed! path_collisions={path_collisions}, alias_conflicts={alias_conflicts}"
        )

    entity_list = sorted(entities.values(), key=lambda e: (e["category"], e["canonical_name"]))
    return alias_map, entity_list


def main() -> None:
    alias_map, entity_list = build_registry()

    ALIAS_MAP_PATH.write_text(
        json.dumps(alias_map, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    ENTITIES_PATH.write_text(
        json.dumps(entity_list, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    by_cat: dict[str, int] = {}
    merged_multi = 0
    for e in entity_list:
        by_cat[e["category"]] = by_cat.get(e["category"], 0) + 1
        if len(e["srr_char_ids"]) > 1 or (e["srr_char_ids"] and e["fandom_titles"]):
            merged_multi += 1

    print(f"Registry built: {len(entity_list)} canonical entities (0 path collisions, 0 alias conflicts)")
    for cat, cnt in sorted(by_cat.items()):
        print(f"  - {cat}: {cnt}")
    print(f"Cross-source / multi-form merged entities: {merged_multi}")
    print(f"Wrote: {ALIAS_MAP_PATH.relative_to(ROOT)} & {ENTITIES_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
