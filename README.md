# Nameless Archive

> **Semantic Ontology & GraphRAG Corpus for Cosmic HSR Lore**

**Nameless Archive** transforms unstructured Honkai: Star Rail wiki and static JSON data into a **canonical, entity-resolved Obsidian vault** and interactive **Quartz v5** knowledge graph — zero duplicate entity notes, uniform schemas, and verified wikilink topology.

- **Live Site:** https://balaji-gadadhe.github.io/Nameless-Archive/
- **Graph Metrics:** `501` canonical entities (`18` Aeons, `9` Paths, `135` Factions, `71` Worlds, `82` Characters, `186` Concepts) · `4,745` unique edges · `0` broken links · `83` cross-source/variant merges

## Architecture

1. **`scripts/fetch_sources.py`** — Fetches and caches structured JSON tables from [StarRailRes](https://github.com/Mar-7th/StarRailRes) and MediaWiki wikitext from the [HSR Fandom Wiki API](https://honkai-star-rail.fandom.com) into `.cache/`.
2. **`scripts/build_registry.py`** — Performs deterministic entity resolution (`scripts/alias_map.json` + `scripts/entities.json`), merging alternate forms (e.g. *Dan Heng • Imbibitor Lunae* → `Dan Heng`, `{NICKNAME}` → `Trailblazer`, *The Herta* → `Herta`) and resolving cross-source category precedence (`Aeons > Characters > Worlds > Factions > Paths > Concepts`).
3. **`scripts/build_vault.py`** — Parses MediaWiki infoboxes and lore sections, strips non-lore boilerplate (`Gallery`, `Combat Info`, `Voice-Overs`, `References`), and merges `StarRailRes` structured metadata + Fandom lore into uniform Markdown notes inside `content/`.
4. **`scripts/link_and_lint.py`** — Runs a two-pass link pipeline: Pass A unlinks out-of-scope Fandom links; Pass B auto-links canonical entity/alias mentions (`longest-match-first`, boundary-safe, no self-links) and asserts `0` broken links.
5. **Quartz v5 + GitHub Pages** — Compiles `content/` into a static SPA with interactive local/global Graph View, full-text search, hover popovers, and backlinks (`.github/workflows/deploy.yml`).

## Run Locally

```bash
# 1. Install Quartz dependencies
npm install

# 2. Rebuild vault from sources (optional; content/ is pre-built)
python scripts/fetch_sources.py
python scripts/build_registry.py
python scripts/build_vault.py
python scripts/link_and_lint.py

# 3. Preview locally at http://localhost:8080
npx quartz build --serve
```

See [PROGRESS.md](./PROGRESS.md) for architecture decisions and step-by-step build logs.
