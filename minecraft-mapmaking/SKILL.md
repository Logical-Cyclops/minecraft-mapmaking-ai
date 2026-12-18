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

## Before anything else: the startup check

At the start of every session that uses this skill, run
`python scripts/wikizim.py status` (the script is in this skill's folder; use `python3`
where `python` isn't Python 3). It checks Python first, then the offline wiki, then
whether this skill has an update on GitHub, and says what to ask the user. It limits the
checks for a newer offline wiki and a skill update to once per calendar day by itself, so
don't add checks of your own.

- **It prints `ASK THE USER`:** ask everything listed in one message, worded as in the
  reference's part 1b ("STARTUP MESSAGE"), then wait for the answers before starting the
  task, and run the commands it names only on a yes. On a no, run the command it names
  for that question (`decline-python`, `decline`, `skip-update` or `skip-skill-update`;
  `decline-skill-updates` if they want no more skill update offers); each silences only
  its own question. After `update-skill`, follow what it prints.
- **It prints `READY`**, or says something was declined: go straight to the task, and don't
  bring a declined question up unless the user does.
- **It prints a `NOTE` about sandboxes:** settle that first (next paragraph), before asking
  the user anything.
- **No Python at all** (neither `python` nor `python3` runs: e.g. "command not found", "not
  recognized", or Windows' message pointing to the Microsoft Store): ask part 1b's Python
  question yourself (the offline wiki question comes from `status` once Python works). If
  the user says no, record it by writing `{"python": {"declined": "<YYYY-MM-DD>"}}` to
  `state.json` in the data folder (`MINECRAFT_MAPMAKING_DATA` if set, otherwise
  `minecraft-mapmaking-data` in the home folder; create it if needed). Without Python,
  read that file yourself: a `declined` date there means don't ask again.

**If your commands run in a sandbox,** it can block the network or hide the data folder,
which looks just like an outage or a first run. When one of this skill's scripts can't
connect, can't save, or says nothing is installed or downloaded yet, run the same command
once more outside the sandbox, through your normal approval prompt, before acting on it. If
that works, run this skill's scripts that way for the rest of the session. If it says the
same thing, believe it. Don't turn the sandbox off or change its settings yourself.

Then the task. If the skill was invoked without one, or the request doesn't say what to do,
ask what they want to do before reading anything. Once the task is known, read only the
project files it involves.

## Core principle: ground truth comes from the project, the game and the wiki, not memory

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
3. **Read the wiki** when you need detail the reference only points at: the
   **offline snapshot first** when one is installed and covers the target version
   (see "Offline wiki snapshot"), otherwise the live wiki through
   `scripts/mcwiki.py`. If the script can't run, use a Minecraft Wiki MCP if one is
   installed, and your harness's web-fetch tool otherwise; if the live wiki can't be
   reached, ask the user (see "Reading the wiki"). Prefer any of them over answering
   datapack/format questions from memory.
4. **Check IDs against the game's own lists** (see "Verifying IDs with the data
   generator") before calling a pack done.

**Which source wins.** The wiki can lag behind freshly released versions or contain
mistakes, even in its technical tables. So:

- **Names and existence** (IDs, data-pack folders, commands and their syntax tree,
  game rules, `pack_format`): the game's own reports via `mcdatagen.py`, when they
  exist for the target version. They are generated from the jar, so they are exact.
  The wiki is the fallback when there are no reports.
- **File shape** (which fields a JSON file has and how they nest): start from a vanilla
  file of the same type for that version (`mcdatagen.py example` / `examples`). Vanilla
  files leave out optional fields at their defaults, so read the wiki for the options.
- **Meaning, behavior, history and techniques:** the wiki. The reports only say that
  something exists, not what it does or how it changed.
- **When they disagree, the game wins,** and tell the user about the disagreement.
  The in-game test is the final judge. Reading the game's code is a last resort for a
  real dispute, not a routine step.

## Reading the wiki (`scripts/mcwiki.py` and `scripts/wikizim.py`)

`mcwiki.py` reads the live wiki through the wiki's own MediaWiki API, so the tables,
folder trees and History sections that templates build come through intact. `wikizim.py`
reads the offline snapshot. Both take the same commands and print the same format:

1. `page "<Title>"` → the lead plus a numbered list of the page's sections. Never guess a
   section blind.
2. `section "<Title>" "<Section name>"` → the section the reference named (prefer names;
   the numbers are each script's own). `full "<Title>"` for short pages. A section that
   only says "Main article: X" holds nothing itself: read X.
3. `suggest` when unsure of a title, `search` for words inside pages. Category names are
   exact and often plural: `suggest "Category:Data pack"` finds them. `category`,
   `categories` and `redirect` round it out. A title that lands on a disambiguation page
   (Tag, Recipe, Function...) isn't the page you want: use its Java Edition entry, e.g.
   `Tag (Java Edition)`.
4. Long output comes in pieces of up to 8,000 characters, cut at line breaks; the note at
   the end gives the `--offset` to continue from.

**Live only** (`mcwiki.py`): `changes "<Title>" <rev or date>` shows what changed on a page
since a revision; with the `rev N` from an offline result, that's what changed since the
snapshot. `--at YYYY-MM-DD` reads a page as it was on a date. `search` accepts
`insource:"exact text"`, `intitle:` and `incategory:`. Part 1 of the reference has the
details and caveats.

**When the script can't run** (`PYTHON TOO OLD`, or no Python), use a Minecraft Wiki MCP
if one is installed, for the rest of the session: the same page-then-section workflow,
with section indices from the page's list. An MCP that converts raw wikitext can't expand
templates, so tables, navboxes, History sections and folder trees come back as a dead
`[[:Template:...]]` stub, a `Lua error: mw.text.jsonDecode` plus base64, or blank entries.
When you see one, or there's no MCP, use your web-fetch tool (`WebFetch` in Claude Code) on
`https://minecraft.wiki/w/<Title>`. Some harnesses summarize a fetched page through a
smaller model, so for a large or critical table, spot-check 2–3 values against a dedicated
page (e.g. a specific version's infobox).

**When the live wiki can't be reached** (`LIVE WIKI UNREACHABLE`: no connection, also
outside any sandbox, or the wiki answered with an error or a page that isn't data), don't
switch on your own; an MCP uses the same API and would likely fail too. Tell the user and
ask which they'd like: a web fetch for the rest of the session (pages can come back
summarized), waiting to try the live wiki again when they say so, or, if the offline wiki
is installed, carrying on with it alone and saying which details couldn't be confirmed for
their version.
`WIKI API ERROR` is different: the wiki answered, so the title or revision is the problem;
check it with `suggest`. A failure isn't remembered: the next session tries the script
again.

## Target version

If `pack.mcmeta` names one exact version (a single `pack_format`, or a `min_format`
equal to its `max_format`), that's the target: look it up in the reference's `pack_format`
table for that pack type (data packs and resource packs have separate numbers). If it
gives a range (`supported_formats`, or a `min_format` and `max_format` that differ,
including an open-ended maximum like `2147483647`), **ask the mapmaker which
version(s) the pack is meant to work in** and use their answer. With no `pack.mcmeta`, use
the version the user named, or ask. If the user names a different version than the one
`pack.mcmeta` targets, ask which one to write for before starting. If they name several
versions, run the ID check below against each one and apply the snapshot's version gate
to the newest.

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

The commands are the same as `mcwiki.py`'s (see "Reading the wiki"). Each result starts
with `[offline snapshot DATE | page last edited DATE | rev N]`; mention the snapshot date
when an answer rests on it, and use `mcwiki.py changes "<Title>" <N>` to see what changed
since. A page missing from the snapshot means it's new or renamed since, never that it
doesn't exist: try `suggest`, then the live wiki. Part 1b of the reference has the details.

## Verifying IDs with the data generator (`scripts/mcdatagen.py`)

A wrong ID fails silently: a pack using `@e[type=potion]` loads, `/reload` succeeds, and
the mechanic never fires (that entity was split in 1.21.5). Mojang's data generator, built
into every server.jar since 1.13, lists exactly what a version contains. `mcdatagen.py`
runs it once per version, caches the reports in `~/minecraft-mapmaking-data/reports/`, and
searches them.

- **Before calling a pack done** (always after a conversion), run `mcdatagen.py check
  <version> <pack folder>` and fix or explain every flagged ID, command or game rule.
  While writing, use `lookup` (does this ID exist, and where), `block` (state properties),
  `command` (syntax tree; from 26.4 also the loot context of each loot argument),
  `registry`, `folders` (data-pack folders and which are experimental, from 1.21.2), and
  `example` / `examples` (vanilla data files exactly as that version ships them).
- **No reports for that version yet:** run `generate <version>` without `--yes` first. It
  prints what's needed: a 30–60 MB server.jar download from Mojang, deleted afterwards, and
  a specific Java version. Ask the user, then re-run with `--yes`. If Java is missing or too
  old, tell them which version to install; don't install it yourself.
- **No vanilla files for that version** (`example` says so; reports made before they were
  saved): ask before running `generate <version>` to add them (the same jar download, no
  Java needed). If the user declines, use the wiki's format page for that file type
  instead.
- **Limits:** use exact version IDs (`26.3`, `1.21.11`). Registries start in 1.14, default
  item components in 1.20.5 and the folder report in 1.21.2; 1.13 has only items, blocks
  and commands, and there is nothing before 1.13. It checks names only (IDs, command
  names, game rules), not syntax, logic or resource-pack IDs, so the in-game smoke test
  still applies (resource packs: the reference's part 6, "Testing a resource pack").
  After loading the pack, and before the smoke test, check the console log for errors
  naming the pack's functions or files (in singleplayer, the launcher's game output;
  either way, `logs/latest.log`). A function with a syntax error is skipped without any
  in-game message. Macro lines (starting with `$`) are only parsed when the
  function runs, so call each macro function in game with real data; the reference's
  `Function (Java Edition)` entry lists the macro rules. Part 1c has the details.
- **If the script says the reports are incomplete** (`REPORTS INCOMPLETE`), shows
  `unknown` or `?`, or prints a `WARNING` that something couldn't be read, Mojang may have
  changed the report format. Tell the user that part of the check couldn't run and verify
  those IDs, folders or arguments against the wiki instead. Never report an ID check as
  passed when it didn't run.

## pack.mcmeta, folder structure, and /reload behavior

The reference file's static sections (pack_format tables, the core post-1.21
**singular** folder names, `/reload`-vs-restart) are a point-in-time snapshot.
Two rules:

- The `pack.mcmeta` JSON *skeleton* (`pack` → `description` / `pack_format` /
  `min_format` / `max_format`) is stable — write it directly. The *numbers* come
  from the static tables; the full *folder list* comes from
  `mcdatagen.py folders <version>` (the reference lists only the core folders).
- **Staleness guard:** if the task targets a Minecraft version, registry, or
  feature that is **not present** in the static tables, treat that absence as a
  signal to re-verify on the live wiki with `mcwiki.py` (`Pack format`, `Data pack`,
  `Tutorial:Creating a data pack`, `Commands/reload`) — do not extrapolate past
  the edge of the tables, and do not assume a missing item doesn't exist.
- **Exact numbers from Mojang:** `mcdatagen.py list` shows the data and resource
  `pack_format` of every version with generated reports, read from that version's
  server.jar. For a version past the tables' last row, use those numbers when the
  reports exist (the wiki still tells you what changed). No reports, and the user
  declines the download? Look the numbers up on the wiki as above.

Remember the `/reload` boundary when advising on iteration: tags, loot tables,
recipes, advancements, item modifiers, predicates, functions, and structure
templates reload cleanly; experimental / dynamic-registry content (custom
enchantments, dimensions, worldgen, trims, dialogs, anything `folders` marks
experimental) needs a world exit/rejoin or server restart. Where a concept has both
an experimental and a non-experimental implementation (e.g. instrument via folder
vs. via item components), mention the live-reloadable path if the user wants fast
iteration.

## Legacy conversion (old pack / world → current version)

**Scope floor: Minecraft 1.8 (The Bountiful Update).** Decline conversion
requests for anything older — state it as a deliberate product boundary, not a
technical impossibility.

For understanding how any feature's format evolved, read the "History" section of the
concept's wiki page: **from the offline snapshot** when one is installed (old History
entries don't change), otherwise live with `mcwiki.py`. No feature predates its own
introduction — loot tables 1.9, functions 1.12, formal data packs 1.13 — so don't look for
history before a feature existed.

History sections list *what* changed. For the full syntax an old version had, first look
for an old-format page in part 13 of the reference (`Commands/execute (old)` has 1.8's
`/execute`, `detect` form included); those work offline. Otherwise read the page as it was
while that version was current: `mcwiki.py section "Commands" "execute"
--at 2015-12-31`. Old pages are drawn with
today's templates, so some template-built parts can show errors, and titles change over
time (`Commands/execute` was a section of `Commands` back then); the script says when a
page didn't exist yet.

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

**The 1.13 break:** anything from before 1.13 has to cross The Flattening
(numeric IDs and data values became named IDs) and the command overhaul. Read
"The Flattening (Java Edition)" and "Java Edition 1.13" § Changes → Command
format before converting pre-1.13 commands; part 13 of the reference has more.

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
on (the bundled scripts, a Minecraft Wiki MCP, a web-fetch tool, the offline snapshot,
the data generator, reading the user's project files) should degrade gracefully if
unavailable: say what's missing and continue with what you have rather than failing
silently. The bundled scripts need Python 3.11+; `mcwiki.py` needs nothing else. With no
network, the offline snapshot is the fallback for every wiki lookup, and cached generator
reports still work.
