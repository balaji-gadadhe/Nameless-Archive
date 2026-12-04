"""Fetch and cache HSR data from StarRailRes and HSR Fandom Wiki API."""

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache"
SRR_DIR = CACHE_DIR / "starrailres"
FANDOM_DIR = CACHE_DIR / "fandom"

HEADERS = {"User-Agent": "HSRLoreGraphBot/1.0 (https://github.com/hsr-lore-graph)"}

STARRAILRES_BASE = (
    "https://raw.githubusercontent.com/Mar-7th/StarRailRes/master/index_new/en/"
)
STARRAILRES_FILES = [
    "characters.json",
    "paths.json",
    "elements.json",
    "light_cones.json",
    "relic_sets.json",
    "descriptions.json",
    "simulated_curios.json",
    "simulated_events.json",
    "simulated_blessings.json",
    "nickname.json",
]

FANDOM_API = "https://honkai-star-rail.fandom.com/api.php"
FANDOM_CATEGORIES = [
    "Category:Aeon_Characters",
    "Category:Factions",
    "Category:Worlds",
    "Category:Playable_Characters",
    "Category:Lore",
    "Category:Terminology",
]


def fetch_json(url: str) -> dict | list:
    """Fetch JSON from URL with a polite User-Agent."""
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_starrailres() -> dict[str, int]:
    """Download StarRailRes English JSON tables into .cache/starrailres/."""
    SRR_DIR.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    for name in STARRAILRES_FILES:
        data = fetch_json(STARRAILRES_BASE + name)
        (SRR_DIR / name).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        counts[name] = len(data)
    return counts


def fetch_category_titles(category: str) -> list[str]:
    """Return all namespace-0 page titles in a Fandom category."""
    titles: list[str] = []
    cont: dict[str, str] = {}
    while True:
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": category,
            "cmlimit": 500,
            "cmnamespace": 0,
            "format": "json",
            **cont,
        }
        data = fetch_json(f"{FANDOM_API}?{urllib.parse.urlencode(params)}")
        members = data.get("query", {}).get("categorymembers", [])
        titles.extend(m["title"] for m in members)
        if "continue" not in data:
            break
        cont = data["continue"]
    return titles


def fetch_fandom_pages(titles: list[str]) -> dict[str, dict]:
    """Batch-fetch wikitext and categories for up to 50 titles per request."""
    pages_out: dict[str, dict] = {}
    for i in range(0, len(titles), 50):
        batch = titles[i : i + 50]
        params = {
            "action": "query",
            "prop": "revisions|categories",
            "rvprop": "content",
            "rvslots": "main",
            "cllimit": "max",
            "redirects": 1,
            "titles": "|".join(batch),
            "format": "json",
        }
        data = fetch_json(f"{FANDOM_API}?{urllib.parse.urlencode(params)}")
        query = data.get("query", {})
        for page in query.get("pages", {}).values():
            if "missing" in page:
                continue
            revs = page.get("revisions") or []
            wikitext = revs[0].get("slots", {}).get("main", {}).get("*", "") if revs else ""
            cats = [c["title"] for c in page.get("categories", [])]
            pages_out[page["title"]] = {
                "pageid": page.get("pageid"),
                "title": page["title"],
                "categories": cats,
                "wikitext": wikitext,
            }
        time.sleep(0.15)
    return pages_out


def main() -> None:
    print("[1/3] Fetching StarRailRes JSON tables...")
    srr_counts = fetch_starrailres()
    for fname, cnt in srr_counts.items():
        print(f"  - {fname}: {cnt} entries")

    print("[2/3] Fetching Fandom category index...")
    FANDOM_DIR.mkdir(parents=True, exist_ok=True)
    cat_map: dict[str, list[str]] = {}
    unique_titles: set[str] = set()
    for cat in FANDOM_CATEGORIES:
        raw_titles = fetch_category_titles(cat)
        # Skip nested subpages (e.g. "Aeon/History") to keep 1 page per entity in Step 1.
        clean_titles = [t for t in raw_titles if "/" not in t]
        cat_map[cat] = clean_titles
        unique_titles.update(clean_titles)
        print(f"  - {cat}: {len(clean_titles)} root pages (from {len(raw_titles)} total)")

    (FANDOM_DIR / "categories.json").write_text(
        json.dumps(cat_map, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"[3/3] Fetching wikitext for {len(unique_titles)} unique Fandom pages...")
    pages = fetch_fandom_pages(sorted(unique_titles))
    (FANDOM_DIR / "pages.json").write_text(
        json.dumps(pages, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Done. Cached {len(pages)} Fandom pages -> {FANDOM_DIR / 'pages.json'}")


if __name__ == "__main__":
    main()
