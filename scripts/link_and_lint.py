"""Step 4: Two-pass wikilink resolver, auto-linker, and graph integrity linter."""

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"
ENTITIES_PATH = ROOT / "scripts" / "entities.json"

# Single common English words that should stay links if Fandom linked them or in Key Facts,
# but should NOT be blindly auto-linked inside general prose.
AMBIGUOUS_COMMON_PROSE = {
    "Archer",
    "Beauty",
    "Blade",
    "Cipher",
    "Cosmos",
    "Curio",
    "Elation",
    "Faction",
    "Fairy",
    "Firefly",
    "Harmony",
    "Hook",
    "Jade",
    "Long",
    "Memory",
    "Naught",
    "Order",
    "Path",
    "Pearl",
    "Robin",
    "Saber",
    "Scepter",
    "Sparkle",
    "Sunday",
    "Tuning",
}

WIKILINK_RE = re.compile(r"\[\[([^\]\[|#\n]+)(?:#([^\]\[|\n]+))?(?:\|([^\]\[\n]+))?\]\]")
PROTECTED_SPAN_RE = re.compile(r"(\[\[[^\]]+\]\]|\[[^\]]+\]\([^)]+\)|`[^`]+`|Honkai:\s*Star\s*Rail)")


def build_lookup(entities: list[dict]) -> tuple[dict[str, str], dict[str, str], set[str]]:
    """Build exact and case-insensitive maps from title/alias -> canonical_name."""
    exact: dict[str, str] = {}
    lower: dict[str, str] = {}
    canonical_set: set[str] = set()

    for ent in entities:
        cname = ent["canonical_name"]
        canonical_set.add(cname)
        exact[cname] = cname
        lower[cname.lower()] = cname
        for alias in ent.get("aliases", []):
            exact.setdefault(alias, cname)
            lower.setdefault(alias.lower(), cname)

    return exact, lower, canonical_set


def resolve_target(
    raw_target: str, exact: dict[str, str], lower: dict[str, str]
) -> str | None:
    t = raw_target.strip()
    if t in exact:
        return exact[t]
    return lower.get(t.lower())


def split_frontmatter(text: str) -> tuple[str, str]:
    """Split YAML frontmatter block from note body."""
    if text.startswith("---\n") or text.startswith("---\r\n"):
        lines = text.splitlines(keepends=True)
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return "".join(lines[: i + 1]), "".join(lines[i + 1 :])
    return "", text


def process_note(
    path: Path,
    current_canonical: str | None,
    exact: dict[str, str],
    lower: dict[str, str],
    prose_pattern: re.Pattern[str],
    facts_pattern: re.Pattern[str],
    missing_counter: Counter[str],
) -> tuple[str, int, int]:
    """Clean dead wikilinks (Pass A) and auto-link entity mentions (Pass B)."""
    raw = path.read_text(encoding="utf-8")
    fm, body = split_frontmatter(raw)
    # Normalize accidental triple-bracket Fandom typos like [[[Trailblazer]]]
    body = body.replace("[[[", "[[").replace("]]]", "]]")

    removed_dead = 0
    added_auto = 0
    linked_targets: set[str] = set()

    # Pass A: Validate/normalize existing [[wikilinks]] outside frontmatter.
    def pass_a_line(line: str) -> str:
        nonlocal removed_dead
        if line.startswith("#") or line.startswith("*Sources:"):
            return line

        def repl(m: re.Match[str]) -> str:
            nonlocal removed_dead
            target = m.group(1).strip()
            fragment = m.group(2)
            label = m.group(3)
            resolved = resolve_target(target, exact, lower)
            if not resolved:
                missing_counter[target] += 1
                removed_dead += 1
                return label if label else target
            if current_canonical and resolved == current_canonical:
                return label if label else target
            linked_targets.add(resolved)
            frag = f"#{fragment}" if fragment else ""
            display = label if label else (target if target != resolved else "")
            if display and display != resolved:
                return f"[[{resolved}{frag}|{display}]]"
            return f"[[{resolved}{frag}]]"

        return WIKILINK_RE.sub(repl, line)

    lines_a = [pass_a_line(ln) for ln in body.splitlines()]

    # Pass B: Auto-link first unlinked mention per canonical entity in the note.
    in_key_facts = False
    lines_b: list[str] = []
    for ln in lines_a:
        stripped = ln.strip()
        if stripped.startswith("## "):
            in_key_facts = stripped.lower().startswith("## key facts")
            lines_b.append(ln)
            continue
        if (
            not stripped
            or stripped.startswith("#")
            or stripped.startswith("*Sources:")
            or stripped == "---"
        ):
            lines_b.append(ln)
            continue

        pattern = facts_pattern if in_key_facts else prose_pattern
        # Preserve bold field label prefix "- **Label:** " in Key Facts lines
        prefix = ""
        target_ln = ln
        if in_key_facts:
            km = re.match(r"^(-\s+\*\*[^*]+:\*\*\s+)(.*)$", ln)
            if km:
                prefix, target_ln = km.group(1), km.group(2)

        parts = PROTECTED_SPAN_RE.split(target_ln)
        out_parts: list[str] = []
        for idx, part in enumerate(parts):
            if idx % 2 == 1:
                # Protected span (existing [[...]], [...](...), `...`)
                out_parts.append(part)
                continue

            def auto_repl(m: re.Match[str]) -> str:
                nonlocal added_auto
                matched = m.group(0)
                resolved = exact.get(matched)
                if not resolved:
                    return matched
                if current_canonical and resolved == current_canonical:
                    return matched
                if resolved in linked_targets:
                    return matched
                linked_targets.add(resolved)
                added_auto += 1
                if matched != resolved:
                    return f"[[{resolved}|{matched}]]"
                return f"[[{resolved}]]"

            out_parts.append(pattern.sub(auto_repl, part))
        lines_b.append(prefix + "".join(out_parts))

    updated = fm + "\n".join(lines_b)
    if raw.endswith("\n") and not updated.endswith("\n"):
        updated += "\n"
    if updated != raw:
        path.write_text(updated, encoding="utf-8")
    return updated, removed_dead, added_auto


def lint_vault(entities: list[dict]) -> dict:
    """Verify 0 broken links and compute graph connectivity stats."""
    stem_to_canonical = {Path(e["target_path"]).stem: e["canonical_name"] for e in entities}
    valid_stems = set(stem_to_canonical.keys()) | {"index"}

    outgoing: dict[str, set[str]] = {e["canonical_name"]: set() for e in entities}
    incoming: dict[str, set[str]] = {e["canonical_name"]: set() for e in entities}
    broken: list[tuple[str, str]] = []
    self_links: list[str] = []
    total_links = 0

    for ent in entities:
        cname = ent["canonical_name"]
        p = ROOT / ent["target_path"]
        _, body = split_frontmatter(p.read_text(encoding="utf-8"))
        for m in WIKILINK_RE.finditer(body):
            target = m.group(1).strip()
            total_links += 1
            if target not in valid_stems:
                broken.append((cname, target))
                continue
            if target == cname:
                self_links.append(cname)
                continue
            if target in outgoing:
                outgoing[cname].add(target)
                incoming[target].add(cname)

    orphans = sorted(
        cname for cname in outgoing if not outgoing[cname] and not incoming[cname]
    )
    connected = len(entities) - len(orphans)
    return {
        "total_notes": len(entities),
        "total_links": total_links,
        "unique_edges": sum(len(v) for v in outgoing.values()),
        "connected_nodes": connected,
        "orphans": orphans,
        "broken": broken,
        "self_links": self_links,
    }


def main() -> None:
    entities: list[dict] = json.loads(ENTITIES_PATH.read_text(encoding="utf-8"))
    exact, lower, _ = build_lookup(entities)

    # Build longest-match-first patterns for Pass B.
    all_terms = sorted(exact.keys(), key=len, reverse=True)
    prose_terms = [t for t in all_terms if t not in AMBIGUOUS_COMMON_PROSE]

    def compile_terms(terms: list[str]) -> re.Pattern[str]:
        escaped = "|".join(re.escape(t) for t in terms)
        return re.compile(rf"(?<![A-Za-z0-9_])(?:{escaped})(?![A-Za-z0-9_])")

    prose_pattern = compile_terms(prose_terms)
    facts_pattern = compile_terms(all_terms)

    missing_counter: Counter[str] = Counter()
    total_removed = 0
    total_added = 0

    for ent in entities:
        p = ROOT / ent["target_path"]
        _, rem, add = process_note(
            p,
            ent["canonical_name"],
            exact,
            lower,
            prose_pattern,
            facts_pattern,
            missing_counter,
        )
        total_removed += rem
        total_added += add

    # Also clean index.md dead links if any
    index_path = CONTENT_DIR / "index.md"
    if index_path.exists():
        _, rem, add = process_note(
            index_path, None, exact, lower, prose_pattern, facts_pattern, missing_counter
        )
        total_removed += rem
        total_added += add

    stats = lint_vault(entities)
    print(f"Pass A removed dead/untracked links: {total_removed}")
    print(f"Pass B added canonical auto-links:   {total_added}")
    print(
        f"Lint: {stats['total_notes']} notes | {stats['unique_edges']} unique edges | "
        f"{stats['connected_nodes']}/{stats['total_notes']} connected | "
        f"{len(stats['broken'])} broken | {len(stats['self_links'])} self-links | "
        f"{len(stats['orphans'])} orphans"
    )
    if stats["orphans"]:
        print(f"Sample orphans ({len(stats['orphans'])}): {stats['orphans'][:15]}")
    if missing_counter:
        print("Top 15 stripped missing Fandom targets (candidates if you ever expand):")
        for name, cnt in missing_counter.most_common(15):
            print(f"  - {name}: {cnt} refs")


if __name__ == "__main__":
    main()
