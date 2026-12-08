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

## Before anything else: the offline-data check

At the start of every session that uses this skill, run
`python scripts/wikizim.py status` (the script is in this skill's folder; use `python3`
where `python` isn't Python 3). It reports what's installed in `~/minecraft-mapmaking-data/`
and what to offer. It also limits the check for a newer offline wiki to once per calendar
day by itself, so don't add checks of your own.

- **It lists offers:** ask the user about all of them in one message (mention that the
  snapshot is about 2 GB) and run the commands only on a yes. On a no, run the `decline`
  or `skip-update` command it names, so they aren't asked again.
- **It says the user declined:** don't mention the offline wiki unless they bring it up.
- **No Python 3.11+** (neither `python` nor `python3` works, or `status` says TOO OLD):
  tell the user the offline wiki needs Python 3.11+ (python.org). If they don't want it,
  record that by writing `{"offline_wiki": {"declined": "<YYYY-MM-DD>"}}` to
  `~/minecraft-mapmaking-data/state.json` (create the folder if needed). Without Python,
  read that file yourself: a `declined` date there means don't offer.

Then the task. If the skill was invoked without one, or the request doesn't say what to do,
ask what they want to do before reading anything. Once the task is known, read only the
project files it involves.

## Core principle: ground truth comes from the project, then the live wiki — not from memory

Minecraft's datapack and resource-pack formats change often (folder renames,
`pack_format` bumps, NBT→data-components, worldgen rewrites), so your training
knowledge is likely stale. In priority order:

1. **Read the user's actual project, once you know the task.** If they have an
   existing pack, its `pack.mcmeta`, folder layout, and existing files are
   authoritative for the target version, namespace conventions, and structure.
   Read the parts the task involves before reaching for any lookup — never
   invent structure a project already defines.
2. **Use the bundled reference** `references/wiki-reference.txt` — a curated map
   of Minecraft Wiki pages (with the exact section to read for each) plus
   verified static tables (`pack_format` for data and resource packs, current
   folder structure, `/reload` vs. restart behavior). Read it whenever you need
   to look something up; it tells you *which* wiki page and section answers a
   given question.
3. **Fetch the wiki** when you need detail the reference only points at:
   the **offline snapshot first** when one is installed and covers the target
   version (see "Offline wiki snapshot"), otherwise the live wiki via the
   `minecraft-wiki` MCP tools (and your harness's web-fetch tool — `WebFetch`
   in Claude Code — for template-heavy content, see below). Prefer either over
   answering datapack/format questions from memory.
4. **Check IDs against the game's own lists** (see "Verifying IDs with the data
   generator") before calling a pack done.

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

## Target version

If `pack.mcmeta` names one exact version (a single `pack_format`, or a `min_format`
equal to its `max_format`), that's the target: look it up in the reference's `pack_format`
table for that pack type (data packs and resource packs have separate numbers). If it
gives a range (`supported_formats`, or a `min_format` and `max_format` that differ,
including an open-ended maximum like `2147483647`), **ask the mapmaker which
version(s) the pack is meant to work in** and use their answer. With no `pack.mcmeta`, use
the version the user named, or ask. If they name several versions, run the ID check below
against each one and apply the snapshot's version gate to the newest.

## Offline wiki snapshot (`scripts/wikizim.py`)

When `status` shows a snapshot, it is the **first** source for wiki lookups: complete and
verbatim, template-generated tables and History sections included. That holds only while
it covers the task's version:

1. Work out the target version (see "Target version" above).
2. `status` prints "covers releases up to JE X". Target X or older, or a question about
   history or legacy versions: use the snapshot. Target newer than X: use the live wiki for
   anything about how things work in that version, not just its own page, because general
   pages like `Loot table` describe the format as of the snapshot date. A page calling the
   target "upcoming" or "planned", or an inline `[upcoming: JE x]` marker, means the same.
3. Offline with a snapshot that's too old: use it, but tell the user which facts couldn't
   be verified for their version. Never guess silently.

The commands mirror the MCP: `page "<Title>"` (lead plus numbered sections),
`section "<Title>" "<Section name>"` (prefer names; the numbering is the script's own),
`full`, `suggest` (titles), `search` (full text) and `category`. Each result starts with
`[offline snapshot DATE | page last edited DATE | rev N]`; mention the snapshot date when an
answer rests on it. A page missing from the snapshot means it's new or renamed since, never
that it doesn't exist: try `suggest`, then the live wiki. Part 1b of the reference has the
details.

## Verifying IDs with the data generator (`scripts/mcdatagen.py`)

A wrong ID fails silently: a pack using `@e[type=potion]` loads, `/reload` succeeds, and
the mechanic never fires (that entity was split in 1.21.5). Mojang's data generator, built
into every server.jar since 1.13, lists exactly what a version contains. `mcdatagen.py`
runs it once per version, caches the reports in `~/minecraft-mapmaking-data/reports/`, and
searches them.

- **Before calling a pack done** (always after a conversion), run
  `mcdatagen.py check <version> <pack folder>` and fix or explain every flagged ID. While
  writing, use `lookup` (does this ID exist, and where), `block` (state properties),
  `command` (syntax tree), `registry`, and `folders` (data-pack folders and which are
  experimental, in recent versions).
- **No reports for that version yet:** run `generate <version>` without `--yes` first. It
  prints what's needed: a 30–60 MB server.jar download from Mojang, deleted afterwards, and
  a specific Java version. Ask the user, then re-run with `--yes`. If Java is missing or too
  old, tell them which version to install; don't install it yourself.
- **Limits:** use exact version IDs (`26.3`, `1.21.11`). 1.14+ has the full report set; 1.13
  only items, blocks and commands; nothing earlier. It checks IDs only, not syntax, logic or
  resource-pack IDs, so the in-game smoke test still applies. Part 1c has the details.
- **If the script says the reports are incomplete** (`REPORTS INCOMPLETE`), shows
  `unknown` or `?`, or prints a `WARNING` that something couldn't be read, Mojang may have
  changed the report format. Tell the user that part of the check couldn't run and verify
  those IDs, folders or arguments against the wiki instead. Never report an ID check as
  passed when it didn't run.

## pack.mcmeta, folder structure, and /reload behavior

The reference file's static sections (pack_format tables, current post-1.21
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
- **Exact numbers from Mojang:** `mcdatagen.py list` shows the data and resource
  `pack_format` of every version with generated reports, read from that version's
  server.jar. For a version past the tables' last row, use those numbers when the
  reports exist (the wiki still tells you what changed). No reports, and the user
  declines the download? Look the numbers up on the wiki as above.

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

For understanding how any feature's format evolved, read the "History" section
of the concept's wiki page: **from the offline snapshot** when one is installed
(old History entries don't change), otherwise **web-fetch the page** (the MCP
can't render those). No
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

## Wiki language

This skill is designed for the **English** Minecraft Wiki. If the user asks about the
Chinese wiki, or any other language edition, tell them the skill was intended, optimized
and designed to work best with the English wiki, not the editions in other languages.

## Portability

This skill is meant to run anywhere. Anything you write, install, or shell out
to must work identically on Windows, macOS, and Linux — no OS-specific commands
or assumptions about a particular package manager. Everything the skill relies
on (the minecraft-wiki MCP, a web-fetch tool, the offline snapshot, the data
generator, reading the user's project files) should degrade gracefully if
unavailable: say what's missing and continue with what you have rather than
failing silently. The bundled scripts need Python 3.11+. With no network, the
offline snapshot is the fallback for every wiki lookup, and cached generator
reports still work.
