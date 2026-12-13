# About

An LLM skill file that turns your AI agent into a Minecraft Java
Edition mapmaking assistant. It instructs your agent
where in the Minecraft Wiki it's supposed to search for mapmaker-related information, and to prioritize reading the game's own data over the wiki for names and file formats (IDs, commands, folders and so on) when the optional ID checker below is set up, since the wiki can lag behind freshly released versions or contain mistakes. That way it assists with a mapmaking dev task as efficiently and as competently as possible, free of hallucination and syntax errors.

It comes with three scripts in `minecraft-mapmaking/scripts/`:

- a **wiki reader** that reads the live Minecraft Wiki in full through the wiki's public
  MediaWiki API (https://minecraft.wiki/api.php; the interface the wiki provides for tools,
  rather than scraping its pages), including the tables, folder trees and version histories
  that a plain web fetch tends to summarize or garble;
- an optional **offline copy of the wiki** (Kiwix's snapshot of the English Minecraft Wiki,
  the wiki's own recommended way to use it offline);
- an optional **ID checker** that runs Minecraft's own data generator so the agent can
  confirm every block, item and entity ID, command and game rule in your data pack exists
  in your target version, and look at that version's own vanilla data files as examples.

Each script identifies itself the same way whenever it connects to a server (the Minecraft
Wiki for the wiki reader, Kiwix's download servers for the offline copy, and Mojang's
servers for the ID checker):

```
minecraft-mapmaking-ai (LLM agent skill; <script name>; +https://github.com/Logical-Cyclops/minecraft-mapmaking-ai)
```

That way the people running those servers can see that the requests come from an AI agent
using this skill and where to find it.

## How to install

1. Ensure you have an LLM harness (such as Claude Code, Opencode, Kimi Code, etc.) with agent-skill capability and the ability to run terminal commands, whether you use it in your terminal or through an IDE.

2. Have Python 3.11 or newer installed. The scripts run on it.

3. Have your harness copy the `minecraft-mapmaking/` folder from this repo (it contains `SKILL.md`, `references/` and `scripts/`) into its skills directory.

4. Verify that the `minecraft-mapmaking` skill is installed and that your harness can run Python.

5. Optional, for the ID checker: when it's first needed, the agent tells you which Java version is needed to run the game's data generator for your target Minecraft version (e.g. Java 25 for 26.3).

If your harness can't run terminal commands, the skill still works, but with less capability: it reads the wiki through a Minecraft Wiki MCP if you have one installed, such as this one: https://github.com/L3-N0X/Minecraft-Wiki-MCP, otherwise by fetching pages, and the offline wiki and ID checker won't be available.

The first time the skill runs, the agent asks whether you'd like the offline wiki (about 2 GB, plus about 25 MB for the library that reads it), and asks about Python too if it's missing. Each is a separate question, and if you say no to one, it remembers and stops asking about it. When you have the offline wiki, it checks for a newer one at most once a day and offers to swap it in. Everything the skill saves goes into one folder, `minecraft-mapmaking-data` in your home directory.

After completing those steps, you are ready to begin having your LLM agent augment your mapmaking workflow. You should find yourself fixing and shipping features meaningfully faster than what you could do otherwise by hand.

You can watch some examples of me using the tool in action here:
https://www.youtube.com/playlist?list=PLDro7Rr0m9_I

## Things that this skill file will enable it to do

- Write syntactically correct, current-version datapack content: functions,
  loot tables, advancements, item modifiers, predicates,
  recipes, tags, custom dimensions/worldgen, enchantments, dialogs, trial
  spawners, and the rest of the data-driven registries.

- Author resource-pack content: models, blockstates, item/predicate models,
  fonts, atlases, sounds.

- Write and reason about a correct `pack.mcmeta` (`pack_format` / `min_format` /
  `max_format`) and the correct, current folder structure for a target version.

- Look up commands, block/item/entity IDs, data components (1.20.5+) or the
  legacy NBT item format (pre-1.20.5), server config (RCON, MSMP,
  `server.properties`, ops/permissions), ticks, and timing mechanics — pulling
  the actual wiki page rather than guessing.

- Help with practical technique: raycasting via local (caret) coordinates,
  falling-block mechanics, offline multiplayer testing, and generating
  authoritative JSON reports straight from the game jar via the data generator.

- Know when to tell you "`/reload` will pick this up" vs. "this needs a
  world/server restart" (experimental / dynamic-registry content).

- Read the actual project you already have and scaffold new content from it,
  rather than inventing structure from scratch.

- Read the live wiki in full and word for word, including the `pack_format` table, folder
  trees and History changelogs, with nothing summarized.

- Work from an offline copy of the wiki: complete and word for word, including the
  `pack_format` table, folder trees and History changelogs, and usable with no internet.
  Once the copy is downloaded, it will know which Minecraft versions it covers and go to the
  live wiki for anything newer.

- Check every ID, command and game rule in a pack against the game's own lists for your
  target version before calling it done, catching renamed or split IDs (like
  `@e[type=potion]`, which matches nothing since 1.21.5), removed commands and renamed
  game rules before you ever load the pack.

- Show you the game's own vanilla files for your exact version (a loot table, a worldgen
  feature and so on) as a starting point, straight from the game jar instead of from the
  wiki.

## Limitations

- This is a tool only meant to be used by advanced mapmakers, not by individuals with limited to no understanding of mapmaking at all. It works best at refining, extending, or updating existing work rather than making, say, an entire minigame from scratch (not that it can't, just that it isn't optimized or intended to be used for vibecoding purposes).

- The wiki reference snapshots (`pack_format` tables, core folder structure, reload
  behavior) are point-in-time. When something comes up that they don't cover, like a
  newer Minecraft version or a type of data pack file that was added, renamed or moved
  (such as dialogs being added in 1.21.6; `worldgen/configured_feature/` becoming
  `worldgen/feature/` in 26.3, etc.), the agent is instructed to look it up again (in the
  game's own data when the ID checker is set up, otherwise on the wiki) rather than trust
  the snapshot blindly.

- Even with the skill file, its scripts, and the wiki reference snapshot file
  combined, the agent may still make minor logical mistakes or miss some things
  due to edge cases. The likelihood of this occurring increases the more it
  does at once autonomously. So keep the scope limited where practical, and
  always review what it plans to do in your project before you give it the
  green light to modify or create any datapack files or logic.

- The bundled scripts were written to work on Windows, macOS and Linux, but they have
  only been tested so far on Linux.

- The ID checker only checks that IDs, commands and game rules in data packs exist, not
  command syntax or logic, and it works for Minecraft 1.13 and later (1.13 itself only
  partly). It doesn't check resource packs at all: those can only be tested by loading
  them in game, so the agent will ask you to load the pack and tell it what you see (or
  read the game's log itself if the game runs on the same computer). An in-game test is
  still the final word.

## Legacy conversion scope

- Supported back to Minecraft 1.8 (The Bountiful Update). Requests to convert
  anything older are declined.

- 1.12 and later: smoothest — command logic already lives as text (`.mcfunction`).

- 1.9-1.11: high confidence — command blocks carry chain/repeat/conditional
  logic as structured NBT data that can be extracted cleanly from the world's region files.

- 1.8: harder. Loops and conditionals were built from redstone (clocks, logic
  gates, comparator/scoreboard tricks), which isn't clean per-block data. The agent
  can extract command text automatically, but for anything beyond simple
  single-fire sequences you'll be asked to describe the intended mechanic in plain
  language so the behavior can be reconstructed reliably.

- For old command syntax, the agent can read wiki pages as they were back when that version
  was current (e.g. the Commands page from late 2015 for 1.8's `/execute`), not just the
  change lists in today's History sections.

## Which Claude model - or its competitor equivalents - to use

All three models write correct datapack code — the difference is when to
reach for which. Sonnet handles anything you can hold in your head. Opus
takes over once too many files are in play to track manually, or you're
converting from a legacy version. Fable is reserved for one specific
problem: reconstructing 1.8 command-block logic from a world save, where the
answer isn't written down anywhere and has to be inferred from the redstone
around it. Rough guide for mapmaking work specifically:

- **SONNET** — fast, cost-effective, and near-Opus quality on coding and
  agentic tasks. Use it for anything in the current version: one
  loot table, one advancement, one predicate, one function with
  straightforward logic, a quick wiki lookup, or iterating on
  something you're actively watching turn-by-turn. Any legacy
  conversion, even a single file, goes to Opus instead —
  version-drift traps like renamed or split registry IDs and
  changed data-component syntax are easy to carry over silently,
  and Opus's larger reasoning margin catches those more
  reliably.

- **OPUS** — use it when coordinating several interlocking files that all
  have to agree with each other, debugging a mechanic that only
  misbehaves in specific states, comprehending a large sprawling
  (even fully undocumented) pack, or handing off a task to run
  for a while rather than babysitting turn-by-turn. Also the
  right choice for legacy conversion from 1.9 onward — 1.12+ has
  functions (formalized into data packs from 1.13) giving clean
  text-based logic to work from, and 1.9-1.11 command blocks
  already have chain/repeat modes plus the optional Conditional
  toggle, so the control-flow graph is still explicit,
  structured NBT that can be reliably reconstructed.

- **FABLE** — converting 1.8 command block logic into a modern datapack means
  Claude has to read the raw 1.8 world file itself: extracting
  command text from block-entity NBT in the region files, while
  also examining adjacent redstone-related blocks (comparators,
  hoppers, repeaters, dust, etc.) to infer the emergent
  timing/logic those blocks encode, since pre-1.9 command blocks
  are single-fire and never store loops or conditionals as clean
  per-block data. It's priced well above Opus-tier, so treat it
  as a break-glass option for that scenario specifically — not a
  step you should expect to need otherwise.

## Disclaimers

- I cannot attest to whether this skill file will deliver good results on all LLM models and harnesses. Claude, Gemini, and their accompanying harnesses (Claude Code, Antigravity) were the only ones I have tried and tested this on, so your mileage will vary with other models and harnesses.

- I am not the creator of the Minecraft Wiki MCP that I link to in this repo (https://github.com/L3-N0X/Minecraft-Wiki-MCP). I had no part in contributing towards it; therefore, I cannot answer any technically detailed questions regarding it or give any support of any kind that pertains to it. As far as I could tell, it was made by hand (or at least mostly). The bundled scripts, on the other hand, were written entirely by an LLM (Claude Code) under my guidance.

  The scripts' commands and page-then-section way of reading are modelled on that MCP, which this skill was originally built to work alongside. The bundled wiki reader now takes its place for the purposes of this skill file: it reads the wiki's finished pages, so the tables, folder trees and version histories that templates build come through intact (the MCP reads the raw page source, where those come back broken), it can show what changed on a page and read a page as it was on a past date, and it needs nothing installed beyond Python. If you'd rather trust the MCP over the scripts, you are welcome to: install it and tell your agent to use it instead. It's also still a good option for harnesses that can't run terminal commands.

- No support will be given for any issues you may run into as a result of using this skill. Use this at your own risk.

- It should be worth repeating again so the point is made clear that this is NOT a tool meant for, or designed, in any way, shape, or form, to be a tool for vibe coding datapacks or to do any kind of vibe mapmaking. It is intended for advanced mapmakers who are pretty seasoned in what they do with their craft already and know what they're doing. Ignoring this warning will just cause you to burn through your usage limits to the ground very fast.

- If you are going to make a better or more comprehensive version of this skill using the skill file as a scaffold, please be sure to credit this as a resource you have used that aided you in crafting it.

- Claude Code was used to write most of this README file and the skill file itself under my guidance.

- Given that the effectiveness of this tool partially relies on the LLM reading the Minecraft Wiki, which is licensed under Creative Commons BY-NC-SA 3.0 and written by volunteers who are not compensated for their time or contributions, you are advised not to use this for commercial purposes.

## License

- `minecraft-mapmaking/references/wiki-reference.txt` adapts material from the Minecraft
  Wiki and is licensed CC BY-NC-SA 4.0 (see `references/LICENSE`): credit it, don't use it
  commercially, and share any version you redistribute under the same terms.

- `minecraft-mapmaking/scripts/` (`mcwiki.py`, `wikizim.py` and `mcdatagen.py`) is licensed
  GPL-3.0-or-later (see `scripts/LICENSE`). `wikizim.py` uses libzim, which is also
  GPL-3.0-or-later.
