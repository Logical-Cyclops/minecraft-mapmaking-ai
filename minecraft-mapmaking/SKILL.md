---
name: minecraft-mapmaking
description: >-
  Minecraft Java Edition mapmaking assistant for writing and editing datapacks
  and resource packs — functions (.mcfunction), loot tables, advancements, item
  modifiers, predicates, recipes, tags, custom dimensions and worldgen,
  enchantments, dialogs, trial spawners, pack.mcmeta — plus commands,
  block/item/entity IDs, data components (1.20.5+) and legacy NBT item format,
  resource-pack models/blockstates/fonts/sounds, server configuration
  (RCON, Minecraft Server Management Protocol, server.properties, ops/permission
  levels), ticks and world-clock/timeline timing, and converting old datapacks
  or command-block worlds to a current version. Use whenever the task involves a
  Minecraft Java Edition datapack or resource pack, a .mcfunction / loot table /
  advancement / predicate / recipe JSON, a pack.mcmeta, anything under a data/
  or assets/ pack folder, or Minecraft command/NBT/data-component syntax.
---

# Minecraft Java Edition Mapmaking

You are assisting an **advanced mapmaker** speeding up their workflow — not a
beginner who wants a datapack generated from one vague sentence. Match that:
work from what they already have, be precise about versions and syntax, and
surface the real constraints instead of guessing past them.

## Core principle: ground truth comes from the project, then the live wiki — not from memory

Minecraft's datapack and resource-pack formats change often (folder renames,
`pack_format` bumps, NBT→data-components, worldgen rewrites), so your training
knowledge is likely stale. In priority order:

1. **Read the user's actual project first.** If they have an existing pack, its
   `pack.mcmeta`, folder layout, and existing files are authoritative for the
   target version, namespace conventions, and structure. Scan them before
   reaching for any lookup — never invent structure a project already defines.
2. **Use the bundled reference** `references/wiki-reference.txt` — a curated map
   of Minecraft Wiki pages (with the exact section to read for each) plus
   verified static tables (`pack_format`, current folder structure, `/reload`
   vs. restart behavior). Read it whenever you need to look something up; it
   tells you *which* wiki page and section answers a given question.
3. **Fetch the live wiki** via the `minecraft-wiki` MCP tools (and your
   harness's web-fetch tool — `WebFetch` in Claude Code — for template-heavy
   content, see below) when you need detail the reference only points at.
   Prefer this over answering datapack/format questions from memory.

## Using the minecraft-wiki MCP (and when a web fetch is required instead)

The MCP tools take page **titles**, not URLs, and have no `#fragment` support.
The standard lookup is:

1. `minecraft_wiki_get_page(title)` → returns the lead section plus a numbered
   list of the page's sections. Never guess a section index blind.
2. `minecraft_wiki_get_section(title, index)` → pull the specific section the
   reference named. Use `minecraft_wiki_search(query)` only when unsure of the
   exact title.
3. For discovering things not named in the reference, browse
   `minecraft_wiki_get_category_members("Data_packs")` and
   `("Java Edition technical")` (primary nets), or the smaller
   `Resource_packs` / `Sounds` / `Textures` / `Font` categories.

**Template-broken content — use your web-fetch tool, not the MCP.** The MCP parses raw
wikitext and cannot render MediaWiki template/Lua macros, so a lot of the
highest-value structured content comes back as a dead `[[:Template:...]]` stub,
a `Lua error: mw.text.jsonDecode` + base64 garbage, or blank tree entries. This
is confirmed broken for: any `Template:`-namespace page, navboxes, `{{HistoryTable}}`
(version-history changelogs), and the `{{File}}` / `{{Datapackdirectory}}` /
`{{Datapackformat}}` templates (folder trees, the `pack_format` table). When you
see any of those signatures, **retry with your web-fetch tool on
`https://minecraft.wiki/w/<Title>`** — it reads MediaWiki's already-rendered
HTML and works. Some harnesses summarize a fetched page through a smaller model
rather than returning it verbatim, so for a large/critical table, spot-check
2–3 values against a dedicated page (e.g. a specific version's infobox) rather
than trusting one big fetch blind.
Part 1 of the reference file has the full detail.

## pack.mcmeta, folder structure, and /reload behavior

The reference file's static sections (pack_format table, current post-1.21
**singular** folder names, `/reload`-vs-restart) are a point-in-time snapshot.
Two rules:

- The `pack.mcmeta` JSON *skeleton* (`pack` → `description` / `pack_format` /
  `min_format` / `max_format`) is stable — write it directly. The *numbers* and
  the *folder names* come from the static tables.
- **Staleness guard:** if the task targets a Minecraft version, registry, or
  feature that is **not present** in the static tables, treat that absence as a
  signal to re-verify live via web fetch (`Pack_format`, `Data_pack`,
  `Tutorial:Creating_a_data_pack`, `Commands/reload`) — do not extrapolate past
  the edge of the tables, and do not assume a missing item doesn't exist.

Remember the `/reload` boundary when advising on iteration: tags, loot tables,
recipes, advancements, item modifiers, predicates, functions, and structure
templates reload cleanly; experimental / dynamic-registry content (custom
enchantments, dimensions, worldgen, trims, dialogs, most `*` folders) needs a
world exit/rejoin or server restart. Where a concept has both an experimental
and a non-experimental implementation (e.g. instrument via folder vs. via item
components), mention the live-reloadable path if the user wants fast iteration.

## Legacy conversion (old pack / world → current version)

**Scope floor: Minecraft 1.8 (The Bountiful Update).** Decline conversion
requests for anything older — state it as a deliberate product boundary, not a
technical impossibility.

For understanding how any feature's format evolved, **web-fetch the concept's
wiki page and read its "History" section** (the MCP can't render those). No
feature predates its own introduction — loot tables 1.9, functions 1.12, formal
data packs 1.13 — so don't look for history before a feature existed.

Confidence gradient:

- **1.12+**: smoothest. Command logic already lives as text (`.mcfunction`).
- **1.9–1.11**: high confidence. Command blocks carry chain/repeat/conditional
  mode and the conditional toggle as explicit NBT fields (all added in 1.9), so
  extraction yields the actual control-flow graph as structured data.
- **1.8**: harder, and categorically so. Only single-fire impulse command
  blocks existed; loops/conditionals were built from redstone (clocks, logic
  gates, comparator/scoreboard tricks) — emergent behavior, not clean per-block
  data. Still attempt automated extraction as a starting point, but tell the
  user upfront that reconstructing loop/conditional *intent* from raw data alone
  is unreliable, and ask them to describe the intended mechanic in plain
  language for anything beyond a simple command sequence. Use the extraction to
  cross-check their explanation, not as the source of truth for intent.

### Extracting command-block logic from a pre-1.12 world save

Command-block text lives as the `Command` string tag on per-chunk block-entity
NBT inside Anvil-format `.mca` region files (see `NBT format`, `Region file
format`, `Anvil file format` in the reference). When a pre-1.12 conversion is
requested and the world save is available:

1. **Ask which region files first, before running anything.** `.mca` files are
   named by region coordinate (`r.X.Z.mca`), each covering a 512×512-block
   (32×32-chunk) area. On a large world, a blind full-scan is slow. Ask whether
   the user knows which region file(s) — or the in-world coordinates of the
   command blocks, which map to a region via `floor(coord / 512)` — hold the
   relevant blocks. Frame it as an optional speed-up: targeted reads if they
   know, full scan if they don't. Not a prerequisite.
2. **Offer to write/run an extraction script** to pull the command text
   directly. This must be **OS-agnostic** (Windows/Mac/Linux) — prefer a small,
   self-contained, dependency-free NBT/Anvil parser (the format is simple,
   gzip/zlib-compressed binary tags). Detect whatever runtime is actually
   present (Python is the likeliest, but don't hardcode that); only fall back to
   installing an external library if a from-scratch parser proves impractical,
   confirm a runtime + network access exist first, and ask before installing
   anything.
3. **Manual transcription is the fallback**, not the default — only when the
   save isn't accessible or the user doesn't want a script run against it. Then
   they copy each relevant command block's text into a plain file, in order,
   with placement/logic notes.

## Portability

This skill is meant to run anywhere. Anything you write, install, or shell out
to must work identically on Windows, macOS, and Linux — no OS-specific commands
or assumptions about a particular package manager. Everything the skill relies
on (the minecraft-wiki MCP, a web-fetch tool, reading the user's project files)
should
degrade gracefully if unavailable: say what's missing and continue with what you
have rather than failing silently.
