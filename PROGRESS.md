# Nameless Archive — Progress & Decisions

## Goal
Build **Nameless Archive** (*Semantic Ontology & GraphRAG Corpus for Cosmic HSR Lore*): a clean, unified, interactive Honkai: Star Rail (HSR) lore knowledge graph using Obsidian-style Markdown + **Quartz v5** hosted free on **GitHub Pages**, with a deduplicated multi-source ingestion pipeline (also usable as a clean corpus for LightRAG seminar experiments).

---

## Decisions Made
- **Platform Choice:** Chose **Obsidian-compatible Markdown + Quartz v5 + GitHub Pages** over a custom LightRAG + `vis-network` viewer (`Option B`).
- **Quartz Template:** Initialized with the `obsidian` template (`shortest` wikilink resolution, `enableSPA: true`, `enablePopovers: true`, `@quartz-community/graph`, `@quartz-community/search`, `@quartz-community/backlinks`, `@quartz-community/alias-redirects`).
- **Site Title & Hosting Branch:** Set `pageTitle` to `HSR Lore Graph` in `quartz.config.yaml`; configured GitHub Pages workflow for branches `v5` and `main`.
- **Data Architecture (Decided & Active):**
  - Use a **canonical 2-pass Python ingestion pipeline** (`scripts/fetch_sources.py` → `scripts/build_registry.py` → `scripts/build_vault.py` → `scripts/link_and_lint.py`).
  - Enforce one canonical note per entity + `aliases` / `alias_map.json` deduplication across `Mar-7th/StarRailRes` and HSR Fandom Wiki (`Dimbreath/StarRailData` returns `HTTP 451`).
  - Enforce uniform note templates per entity folder (`Aeons/`, `Paths/`, `Factions/`, `Worlds/`, `Characters/`, `Concepts/`) and pre-build lint checks (`0` broken wikilinks, orphan report).

---

## Changelog
- **2026-12-04 — Quartz Initialization**
  - Cloned `jackyzha0/quartz` (`v5.4.2`) into `<repo-root>` and installed npm dependencies.
  - Ran `npx quartz create -t obsidian -X new -b "example.github.io/hsr-lore" -l shortest`.
  - Updated `pageTitle: HSR Lore Graph` in `quartz.config.yaml`.
- **2026-12-04 — Seed Vault (11 Files)**
  - Created hub `content/index.md` and 10 interlinked seed lore notes across `content/Aeons/` (`Akivili`, `Nanook`, `Aha`, `Nous`), `content/Factions/` (`Astral Express`, `Stellaron Hunters`, `Genius Society`), `content/Worlds/` (`Herta Space Station`, `Jarilo-VI`), and `content/Concepts/` (`Stellaron`).
  - Fixed unquoted colon in `content/index.md` YAML `description` and verified `npx quartz build` succeeded (`11` Markdown files → `221` static files in `public/`, `contentIndex.json` = `8984` bytes).
- **2026-12-04 — GitHub Pages Workflow**
  - Added `.github/workflows/deploy.yml` based on Quartz v5 official GitHub Pages deployment steps (`v5`, `main`, `workflow_dispatch`).
- **2026-12-04 — Progress Log**
  - Created `PROGRESS.md` at repository root (outside `content/` so it is not published as a lore page).
- **2026-12-04 — Step 1: Source Fetch & Cache**
  - Confirmed `Dimbreath/StarRailData` returns `HTTP 451` (unavailable on GitHub); using `Mar-7th/StarRailRes` + `honkai-star-rail.fandom.com/api.php` (with `User-Agent` header).
  - Added `.cache/` to `.gitignore` and wrote `scripts/fetch_sources.py`.
  - Cached 10 `StarRailRes` JSON tables (`99` characters, `9` paths, `7` elements, `172` light cones, `64` relic sets, `423` descriptions, `239` curios, `524` SU events, `1221` SU blessings, `3` nicknames) and `854` unique root Fandom Wiki pages (`18` Aeons, `136` Factions, `71` Worlds, `89` Playable Characters, `214` Lore, `515` Terminology) into `.cache/`.

- **2026-12-04 — Step 2: Canonical Entity Registry & Alias Map**
  - Decided defaults: merge alternate character forms into one canonical note (`Dan Heng • Imbibitor Lunae` / `Permansor Terrae` → `Dan Heng`, `{NICKNAME}` 10 IDs → `Trailblazer`, `The Herta` → `Herta`, `Himeko • Nova` → `Himeko`, `Robin • Summeretto` → `Robin`, `Aventurine • Waveflair` → `Aventurine`, `Aeon ★ Aha` → `Aha`), and prioritize core lore categories (`Aeons > Characters > Worlds > Factions > Paths > Concepts`) while skipping UI/combat-only `Terminology` clutter.
  - Wrote `scripts/build_registry.py`, producing `scripts/alias_map.json` and `scripts/entities.json`: **501** canonical entities (`18` Aeons, `82` Characters, `186` Concepts, `135` Factions, `9` Paths, `71` Worlds), `83` cross-source/multi-form merges, `0` path collisions, `0` alias conflicts.

- **2026-12-04 — Step 3: Render Uniform Merged Notes**
  - Wrote `scripts/build_vault.py`: parses MediaWiki infoboxes, `{{Description}}`, `{{Lang}}`, and lore sections while stripping boilerplate sections (`Combat Info`, `Gallery`, `Voice-Overs`, `References`, `Change History`, empty `###` subheadings) and merging `StarRailRes` structured forms (`Playable Forms (StarRailRes)`, `In-Game Path Summary`) + Fandom variant lore (`Variant Lore: ...`) into one note per canonical entity.
  - Rendered **501** unified `.md` notes + `content/index.md` into `content/`.
  - Spot-checked `content/Characters/Dan Heng.md`, `content/Aeons/Akivili.md`, and `content/Paths/Destruction.md` (caught and fixed `{{Lang}}` + `**` bold bullet bug).

- **2026-12-04 — Step 4: 2-Pass Auto-Linker & Graph Lint**
  - Updated `scripts/build_vault.py` to prune stale `.md` files in place instead of deleting `content/` (preserves Obsidian's folder watcher handle).
  - Added standalone aliases (`IPC` → `Interastral Peace Corporation`, `Belobog` → `Jarilo-VI`, `Luofu` / `Xianzhou Luofu` → `The Xianzhou Luofu`) in `scripts/build_registry.py`.
  - Wrote `scripts/link_and_lint.py` (Pass A strips untracked dead Fandom `[[links]]` + normalizes `[[[...]]]` typos; Pass B auto-links canonical entity/alias mentions while skipping `Honkai: Star Rail`, bold field labels, and ambiguous common English words in free prose).
  - Verified result: **`0` broken links**, **`0` self-links**, **`497/501` connected nodes**, **`4,745` unique edges**, `4` orphans (`Cosmos`, `Currency (Lore)`, `Salsotto`, `Xin-41`), `3,409` dead links removed, `853` auto-links added.

- **2026-12-04 — Step 5: Quartz Build Verification & Repo Privacy Audit**
  - Kept Quartz's neutral `obsidian` theme defaults in `quartz.config.yaml` and `quartz/styles/custom.scss` (custom HSR visual theme deferred).
  - Updated `content/index.md` hub (`build_index_hub` in `scripts/build_vault.py`) with category counts and featured starting points.
  - Fixed `extract_description_quote()` in `scripts/build_vault.py` to split `|` only outside `[[...]]` / `{{...}}` so `[[Trailblazer|...]]` inside `{{Description|...}}` doesn't truncate.
  - Sanitized local filesystem paths from `PROGRESS.md`; verified `.gitignore` excludes `.cache/`, `.obsidian`, `public/`, and `node_modules/`.
  - Verified `npx quartz build` exits `0` with `0` link warnings.

- **2026-12-04 — Naming, README & GitHub Deployment Setup**
  - Named project **Nameless Archive** (`pageTitleSuffix: " | HSR Lore Graph"`) with subtitle *Semantic Ontology & GraphRAG Corpus for Cosmic HSR Lore*.
  - Configured `baseUrl: balaji-gadadhe.github.io/Nameless-Archive` in `quartz.config.yaml` and updated `content/index.md`.
  - Replaced stock `README.md` with project architecture, metrics, and local setup guide.
  - Set repo-local git author to GitHub noreply email (`users.noreply.github.com`) so commits link to `balaji-gadadhe` without exposing personal Gmail.

---

## Open Decisions & Next Step
- [x] **Step 2 — Canonical entity & alias map:** Completed (`501` entities in `scripts/entities.json`).
- [x] **Step 3 — Render uniform merged notes (`scripts/build_vault.py`):** Completed (`501` notes + `index.md`).
- [x] **Step 4 — Run 2-pass auto-linker & graph lint:** Completed (`0` broken links, `4,745` edges).
- [x] **Step 5 — Build Quartz & deploy to GitHub Pages:** Configured (`balaji-gadadhe/Nameless-Archive`).
- [ ] **Optional later:** Design custom Stitch/3D HSR landing page & theme.
