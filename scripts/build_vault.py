"""Step 3: Render uniform merged Markdown notes from cached StarRailRes + Fandom data."""

import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache"
SRR_DIR = CACHE_DIR / "starrailres"
FANDOM_DIR = CACHE_DIR / "fandom"
CONTENT_DIR = ROOT / "content"

ENTITIES_PATH = ROOT / "scripts" / "entities.json"
ALIAS_MAP_PATH = ROOT / "scripts" / "alias_map.json"

SKIP_SECTIONS = {
    "gallery",
    "references",
    "other languages",
    "change history",
    "navigation",
    "external links",
    "availability",
    "how to obtain",
    "voice-overs",
    "ascensions",
    "skills",
    "eidolons",
    "traces",
    "character mentions",
    "in-game mentions",
    "mentions",
    "notes",
    "other media",
    "combat info",
    "characters",
    "playable characters",
    "lore associated characters",
}

KEEP_INFOBOX_FIELDS = [
    ("type", "Type"),
    ("path", "Path"),
    ("pathlore", "Lore Path"),
    ("pathlore2", "Secondary Path"),
    ("combatType", "Element"),
    ("rarity", "Rarity"),
    ("species", "Species"),
    ("aeon", "Aeon"),
    ("faction", "Faction"),
    ("faction2", "Secondary Faction"),
    ("leader", "Leader"),
    ("founder", "Founder"),
    ("world", "World"),
    ("world2", "Home World"),
    ("base", "Base"),
    ("location", "Location"),
    ("region", "Region"),
    ("scope", "Scope"),
    ("status", "Status"),
    ("subtitle", "Subtitle"),
]


def load_json(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def strip_balanced_braces(text: str, start_idx: int) -> int:
    """Return index right after balanced {{...}} starting at start_idx."""
    depth = 0
    i = start_idx
    n = len(text)
    while i < n:
        if text[i : i + 2] == "{{":
            depth += 1
            i += 2
        elif text[i : i + 2] == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                return i
        else:
            i += 1
    return n


def extract_templates(wikitext: str, target_prefixes: tuple[str, ...]) -> list[str]:
    """Extract raw {{Template ...}} blocks matching any prefix (case-insensitive)."""
    found: list[str] = []
    i = 0
    n = len(wikitext)
    while i < n:
        idx = wikitext.find("{{", i)
        if idx == -1:
            break
        end = strip_balanced_braces(wikitext, idx)
        block = wikitext[idx:end]
        header = block[2:].split("|", 1)[0].split("\n", 1)[0].strip().lower().replace("_", " ")
        if any(header.startswith(p) for p in target_prefixes):
            found.append(block)
        i = end
    return found


def parse_infobox_fields(block: str) -> dict[str, str]:
    """Parse top-level |key = value pairs inside a MediaWiki infobox template."""
    inner = block[2:-2]
    # Remove HTML comments
    inner = re.sub(r"<!--.*?-->", "", inner, flags=re.DOTALL)
    # Remove nested <gallery>...</gallery> and <ref...>...</ref>
    inner = re.sub(r"<gallery[^>]*>.*?</gallery>", "", inner, flags=re.DOTALL | re.IGNORECASE)
    inner = re.sub(r"<ref[^>]*>.*?</ref>", "", inner, flags=re.DOTALL | re.IGNORECASE)
    inner = re.sub(r"<ref[^/>]*/>", "", inner, flags=re.IGNORECASE)

    fields: dict[str, str] = {}
    cur_key: str | None = None
    cur_val: list[str] = []

    for line in inner.splitlines():
        # Split only on top-level |key = val lines
        m = re.match(r"^\s*\|\s*([A-Za-z0-9_]+)\s*=\s*(.*)$", line)
        if m:
            if cur_key is not None:
                fields[cur_key] = " ".join(cur_val).strip()
            cur_key = m.group(1).strip()
            cur_val = [m.group(2).strip()]
        elif cur_key is not None and not line.strip().startswith("{{"):
            cur_val.append(line.strip())
    if cur_key is not None:
        fields[cur_key] = " ".join(cur_val).strip()
    return fields


def clean_inline_wikitext(text: str) -> str:
    """Convert MediaWiki inline syntax to clean Markdown."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<ref[^/>]*/>", "", text, flags=re.IGNORECASE)
    text = re.sub(r"<gallery[^>]*>.*?</gallery>", "", text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<br\s*/?>", ", ", text, flags=re.IGNORECASE)
    text = re.sub(r"</?(?:small|sup|sub|span|div|center|u|s|nowiki)[^>]*>", "", text, flags=re.IGNORECASE)

    # Remove File/Image/Category links
    text = re.sub(r"\[\[(?:File|Image|Category):[^\]]+\]\]", "", text, flags=re.IGNORECASE)

    # Convert external links [https://url label] -> [label](https://url)
    text = re.sub(r"\[(https?://[^\s\]]+)\s+([^\]]+)\]", r"[\2](\1)", text)
    text = re.sub(r"\[(https?://[^\s\]]+)\]", r"\1", text)

    # Expand simple inline templates like {{Mission|Name|...}} or {{Icon|...}}
    def replace_template(m: re.Match[str]) -> str:
        inner = m.group(1)
        parts = [p.strip() for p in inner.split("|")]
        tname = parts[0].lower().replace("_", " ")
        if tname in {"mission", "simulated universe", "occurrence", "item", "light cone", "relic", "f", "ruby", "w", "lang"}:
            return parts[1] if len(parts) > 1 and "=" not in parts[1] else ""
        if tname in {"description"} and len(parts) > 1:
            return parts[1]
        if tname in {"color", "c"} and len(parts) > 2:
            return parts[2]
        return ""

    # Iteratively flatten innermost {{...}} templates
    for _ in range(5):
        new_text = re.sub(r"\{\{([^{}]+)\}\}", replace_template, text)
        if new_text == text:
            break
        text = new_text

    # Remove any leftover unbalanced/multiline templates
    while "{{" in text:
        idx = text.find("{{")
        end = strip_balanced_braces(text, idx)
        text = text[:idx] + text[end:]

    # Bold / italic conversion & HTML entity decode
    text = html.unescape(text)
    text = text.replace("'''", "**").replace("''", "*")
    # Collapse horizontal spaces
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def split_top_level_pipes(inner: str) -> list[str]:
    """Split a template body on '|' only when outside nested [[...]] and {{...}}."""
    parts: list[str] = []
    buf: list[str] = []
    brace_depth = 0
    bracket_depth = 0
    i = 0
    n = len(inner)
    while i < n:
        two = inner[i : i + 2]
        if two == "{{":
            brace_depth += 1
            buf.append(two)
            i += 2
        elif two == "}}":
            brace_depth = max(0, brace_depth - 1)
            buf.append(two)
            i += 2
        elif two == "[[":
            bracket_depth += 1
            buf.append(two)
            i += 2
        elif two == "]]":
            bracket_depth = max(0, bracket_depth - 1)
            buf.append(two)
            i += 2
        elif inner[i] == "|" and brace_depth == 0 and bracket_depth == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
        else:
            buf.append(inner[i])
            i += 1
    parts.append("".join(buf))
    return parts


def extract_description_quote(wikitext: str) -> str:
    """Pull {{Description|...}} text if present."""
    blocks = extract_templates(wikitext, ("description",))
    for b in blocks:
        inner = b[2:-2]
        parts = [p.strip() for p in split_top_level_pipes(inner)]
        if len(parts) >= 2 and parts[1]:
            return clean_inline_wikitext(parts[1])
    return ""


def wikitext_to_markdown_sections(wikitext: str) -> tuple[str, list[tuple[str, str]]]:
    """Return (lead_summary, [(section_title, body_md), ...]) from Fandom wikitext."""
    # Strip infoboxes/navboxes/tabs before body parsing
    cleaned = wikitext
    cleaned = re.sub(r"<!--.*?-->", "", cleaned, flags=re.DOTALL)
    cleaned = re.sub(r"<gallery[^>]*>.*?</gallery>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<ref[^>]*>.*?</ref>", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<ref[^/>]*/>", "", cleaned, flags=re.IGNORECASE)

    # Strip top-level multiline templates (Infoboxes, Navboxes, Tabs, About, Stub)
    out_chars: list[str] = []
    i = 0
    n = len(cleaned)
    while i < n:
        if cleaned[i : i + 2] == "{{":
            end = strip_balanced_braces(cleaned, i)
            block = cleaned[i:end]
            header = block[2:].split("|", 1)[0].split("\n", 1)[0].strip().lower().replace("_", " ")
            if header.startswith(("mission", "item", "light cone", "color", "c", "ruby", "lang", "w")):
                out_chars.append(clean_inline_wikitext(block))
            elif header.startswith("description"):
                pass  # handled separately
            i = end
        else:
            out_chars.append(cleaned[i])
            i += 1
    body = "".join(out_chars)

    # Split into sections by MediaWiki == Headings ==
    lines = body.splitlines()
    lead_lines: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    cur_sec: str | None = None
    cur_lines: list[str] = []

    for line in lines:
        hm = re.match(r"^\s*(={2,4})\s*(.+?)\s*\1\s*$", line)
        if hm:
            if cur_sec is not None:
                sections.append((cur_sec, cur_lines))
            cur_sec = clean_inline_wikitext(hm.group(2))
            level = len(hm.group(1))
            cur_lines = []
            if level >= 3 and sections:
                # Keep subheadings inside the parent section
                prev_title, prev_lines = sections[-1]
                cur_sec = prev_title
                cur_lines = prev_lines + [f"{'#' * level} {clean_inline_wikitext(hm.group(2))}"]
                sections.pop()
        else:
            if cur_sec is None:
                lead_lines.append(line)
            else:
                cur_lines.append(line)
    if cur_sec is not None:
        sections.append((cur_sec, cur_lines))

    def format_lines(raw_lines: list[str]) -> str:
        md_lines: list[str] = []
        for ln in raw_lines:
            s = ln.strip()
            if not s or s.startswith("{|") or s.startswith("|}") or s.startswith("|-") or s.startswith("|") or s.startswith("!"):
                # Skip raw MediaWiki tables for cleanliness
                continue
            if re.match(r"^\*\*\s+", s) and "**" not in s[2:]:
                md_lines.append("  - " + clean_inline_wikitext(s[2:].strip()))
            elif re.match(r"^\*\s+", s):
                md_lines.append("- " + clean_inline_wikitext(s[1:].strip()))
            elif s.startswith("#") and not s.startswith("##"):
                md_lines.append("1. " + clean_inline_wikitext(s[1:].strip()))
            else:
                c = clean_inline_wikitext(s)
                if c:
                    md_lines.append(c)
        text = "\n\n".join(md_lines)
        text = re.sub(r"\n{3,}", "\n\n", text)
        # Drop any trailing empty ### subheadings that have no content beneath them
        text = re.sub(r"(?:^|\n)#{3,4}\s+[^\n]+\s*$", "", text).strip()
        # Drop consecutive empty ### subheadings
        lines_out = text.splitlines()
        pruned: list[str] = []
        for idx, l in enumerate(lines_out):
            if l.startswith("###"):
                # Keep only if followed by non-empty non-heading content before next heading
                rest = [x.strip() for x in lines_out[idx + 1 :]]
                has_body = False
                for r in rest:
                    if not r:
                        continue
                    if r.startswith("#"):
                        break
                    has_body = True
                    break
                if not has_body:
                    continue
            pruned.append(l)
        return "\n".join(pruned).strip()

    lead_md = format_lines(lead_lines)
    kept_sections: list[tuple[str, str]] = []
    for title, sec_lines in sections:
        if not title or title.lower() in SKIP_SECTIONS:
            continue
        sec_md = format_lines(sec_lines)
        if sec_md:
            kept_sections.append((title, sec_md))

    return lead_md, kept_sections


def yaml_escape(val: str) -> str:
    """Quote YAML string safely."""
    clean = val.replace("\n", " ").replace('"', '\\"').strip()
    return f'"{clean}"'


def render_entity_note(
    ent: dict,
    srr_chars: dict[str, dict],
    srr_paths: dict[str, dict],
    srr_elements: dict[str, dict],
    fandom_pages: dict[str, dict],
) -> str:
    cname = ent["canonical_name"]
    cat = ent["category"]
    aliases = ent.get("aliases", [])
    srr_char_ids = ent.get("srr_char_ids", [])
    srr_path_ids = ent.get("srr_path_ids", [])
    fandom_titles = ent.get("fandom_titles", [])

    # Gather StarRailRes structured forms (if playable character)
    forms: list[str] = []
    rarities: set[int] = set()
    for cid in srr_char_ids:
        cinfo = srr_chars.get(cid)
        if not cinfo:
            continue
        raw_name = cname if cinfo["name"] == "{NICKNAME}" else cinfo["name"]
        p_name = srr_paths.get(cinfo.get("path", ""), {}).get("name", cinfo.get("path", ""))
        e_name = srr_elements.get(cinfo.get("element", ""), {}).get("name", cinfo.get("element", ""))
        rarities.add(cinfo.get("rarity", 0))
        forms.append(f"- **{raw_name}** — {cinfo.get('rarity', '?')}★ | Path: [[{p_name}]] | Element: {e_name}")

    # Gather StarRailRes Path description
    path_desc = ""
    for pid in srr_path_ids:
        pinfo = srr_paths.get(pid)
        if pinfo and pinfo.get("desc"):
            path_desc = pinfo["desc"]

    # Primary Fandom page (matching canonical name first, else first available)
    primary_title = cname if cname in fandom_pages else (fandom_titles[0] if fandom_titles else None)
    fandom_page = fandom_pages.get(primary_title, {}) if primary_title else {}
    wikitext = fandom_page.get("wikitext", "")

    infobox_blocks = extract_templates(
        wikitext,
        ("character infobox", "faction infobox", "location infobox", "terminology infobox"),
    )
    info_fields: dict[str, str] = {}
    if infobox_blocks:
        info_fields = parse_infobox_fields(infobox_blocks[0])

    official_quote = extract_description_quote(wikitext)
    lead_md, sections = wikitext_to_markdown_sections(wikitext)

    # Description for YAML frontmatter (concise first sentence)
    raw_desc = official_quote or path_desc or lead_md or f"{cname} ({cat}) in Honkai: Star Rail."
    first_sentence = re.split(r"(?<=[.!?])\s+", raw_desc.replace("\n", " "))[0]
    first_sentence = re.sub(r"\[\[([^|\]]+)\|([^\]]+)\]\]", r"\2", first_sentence)
    first_sentence = re.sub(r"\[\[([^\]]+)\]\]", r"\1", first_sentence)
    first_sentence = first_sentence.replace("**", "").replace("*", "")[:180].strip()

    tags = [cat.lower().rstrip("s")]
    if srr_char_ids:
        tags.append("playable")
    if fandom_titles:
        tags.append("lore")

    # Build YAML frontmatter
    lines = [
        "---",
        f"title: {yaml_escape(cname)}",
        f"type: {yaml_escape(cat)}",
        "tags:",
        *[f"  - {t}" for t in tags],
    ]
    if aliases:
        lines.append("aliases:")
        for a in aliases:
            lines.append(f"  - {yaml_escape(a)}")
    lines.append(f"description: {yaml_escape(first_sentence)}")
    lines.append("---")
    lines.append("")

    # Overview section
    lines.append("## Overview")
    if official_quote:
        lines.append(f"> {official_quote}")
        lines.append("")
    if path_desc:
        lines.append(f"**In-Game Path Summary:** {path_desc}")
        lines.append("")
    if lead_md:
        lines.append(lead_md)
        lines.append("")
    elif not official_quote and not path_desc:
        lines.append(f"*{cname}* is an entry under **{cat}** in Honkai: Star Rail.")
        lines.append("")

    # Structured Metadata / Connections
    fact_lines: list[str] = []
    for key, label in KEEP_INFOBOX_FIELDS:
        val = clean_inline_wikitext(info_fields.get(key, ""))
        if val:
            fact_lines.append(f"- **{label}:** {val}")
    if rarities and not info_fields.get("rarity"):
        fact_lines.append(f"- **{ 'Rarity' }:** {', '.join(f'{r}★' for r in sorted(rarities) if r)}")

    if fact_lines:
        lines.append("## Key Facts & Connections")
        lines.extend(fact_lines)
        lines.append("")

    if forms:
        lines.append("## Playable Forms (StarRailRes)")
        lines.extend(forms)
        lines.append("")

    # Fandom Lore / Body Sections
    if sections:
        for sec_title, sec_md in sections:
            lines.append(f"## {sec_title}")
            lines.append(sec_md)
            lines.append("")

    # Merge short notes from secondary variant Fandom pages (e.g. Dan Heng • Imbibitor Lunae)
    for ft in fandom_titles:
        if ft == primary_title or ft not in fandom_pages:
            continue
        var_wt = fandom_pages[ft].get("wikitext", "")
        var_lead, _ = wikitext_to_markdown_sections(var_wt)
        if var_lead:
            lines.append(f"## Variant Lore: {ft}")
            lines.append(var_lead)
            lines.append("")

    # Sources footer
    src_parts: list[str] = []
    if srr_char_ids or srr_path_ids:
        src_parts.append("StarRailRes")
    if fandom_titles:
        src_parts.append(f"HSR Fandom Wiki ({', '.join(fandom_titles)})")
    lines.append("---")
    lines.append(f"*Sources: {' + '.join(src_parts)}*")
    lines.append("")

    return "\n".join(lines)


def build_index_hub(entities: list[dict]) -> str:
    by_cat: dict[str, list[str]] = {}
    for e in entities:
        by_cat.setdefault(e["category"], []).append(e["canonical_name"])

    lines = [
        "---",
        'title: "Nameless Archive"',
        "tags:",
        "  - hub",
        'description: "Semantic Ontology & GraphRAG Corpus for Cosmic HSR Lore."',
        "---",
        "",
        "> [!abstract] Nameless Archive — Semantic Ontology & GraphRAG Corpus for Cosmic HSR Lore",
        f"> **{len(entities)}** entity-resolved, cross-linked entries across **Aeons, Paths, Factions, Worlds, Characters, and Lore** — built from StarRailRes and HSR Fandom Wiki.",
        "> Open the **Graph View** (top-right icon to expand full-screen) or press `Ctrl+K` to explore connections.",
        "",
        "## Featured Starting Points",
        "- **Cosmic Pillars:** [[Akivili]] · [[Nanook]] · [[Aha]] · [[Nous]] · [[Qlipoth]] · [[Xipe]]",
        "- **Core Factions:** [[Astral Express Crew]] · [[Stellaron Hunters]] · [[Genius Society]] · [[Interastral Peace Corporation]] · [[Xianzhou Alliance]]",
        "- **Key Worlds & Mysteries:** [[Herta Space Station]] · [[Jarilo-VI]] · [[Penacony]] · [[The Xianzhou Luofu]] · [[Stellaron]] · [[Imaginary Tree]]",
        "- **Signature Characters:** [[Trailblazer]] · [[Dan Heng]] · [[March 7th]] · [[Herta]] · [[Kafka]] · [[Acheron]]",
        "",
        "## Browse by Category",
        "| Category | Count | Sample Nodes |",
        "| --- | ---: | --- |",
    ]
    for cat in ["Aeons", "Paths", "Factions", "Worlds", "Characters", "Concepts"]:
        names = sorted(by_cat.get(cat, []))
        sample = ", ".join(f"[[{n}]]" for n in names[:6])
        lines.append(f"| [{cat}](./{cat}/) | {len(names)} | {sample} |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    entities: list[dict] = load_json(ENTITIES_PATH)
    srr_chars: dict[str, dict] = load_json(SRR_DIR / "characters.json")
    srr_paths: dict[str, dict] = load_json(SRR_DIR / "paths.json")
    srr_elements: dict[str, dict] = load_json(SRR_DIR / "elements.json")
    fandom_pages: dict[str, dict] = load_json(FANDOM_DIR / "pages.json")

    # Ensure content/ exists without deleting it (preserves Obsidian folder handle/.obsidian).
    CONTENT_DIR.mkdir(parents=True, exist_ok=True)
    expected_paths = {ROOT / ent["target_path"] for ent in entities}
    expected_paths.add(CONTENT_DIR / "index.md")
    for old_md in CONTENT_DIR.rglob("*.md"):
        if old_md not in expected_paths:
            old_md.unlink()

    written = 0
    for ent in entities:
        target = ROOT / ent["target_path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        md = render_entity_note(ent, srr_chars, srr_paths, srr_elements, fandom_pages)
        target.write_text(md, encoding="utf-8")
        written += 1

    (CONTENT_DIR / "index.md").write_text(build_index_hub(entities), encoding="utf-8")
    print(f"Rendered {written} canonical notes + index.md into {CONTENT_DIR.relative_to(ROOT)}/")


if __name__ == "__main__":
    main()
