# About

**NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.**

An LLM skill file that turns your AI agent into a Minecraft Java Edition mapmaking assistant. It works by telling your agent not to rely on its training data for anything mapmaking-related, and to instead consult your project's setup (its version and conventions), the game's own data, and the Minecraft Wiki (the skill shows the agent where in the wiki it needs to look to find the information it needs). When the optional ID checker below is set up, the game's own data (generated from its jar file) comes first for names and file formats (IDs, commands, folders and so on), since the wiki can lag behind freshly released versions or contain mistakes. That way it assists with a mapmaking dev task as efficiently and as competently as possible, with far fewer hallucinations and syntax errors than it would otherwise.

It comes with three scripts in `minecraft-mapmaking/scripts/`:

- an **online wiki reader** (`mcwiki.py`) that reads the live Minecraft Wiki pages using its
  public MediaWiki API (https://minecraft.wiki/api.php), including their tables, folder trees
  and version histories, which a plain web fetch tends to summarize or garble;
- an optional **offline wiki reader** (`wikizim.py`) that downloads and reads Kiwix's
  most recent copy of the English Minecraft Wiki, the wiki's own recommended way to use it offline (https://minecraft.wiki/w/Minecraft_Wiki:Offline_use);
- an optional **ID checker** (`mcdatagen.py`) that runs Minecraft's own data generator so the
  agent can confirm every block, item and entity ID, command and game rule in your data pack
  exists in your target version, and look at that version's own vanilla data files as
  examples.

Each script identifies itself the same way whenever it connects to a server (the Minecraft
Wiki for the online wiki reader, Kiwix's download servers for the offline one, GitHub for
checking whether this skill has an update, and Mojang's servers for the ID checker):

```
minecraft-mapmaking-ai (LLM agent skill; <script name>; +https://github.com/Logical-Cyclops/minecraft-mapmaking-ai)
```

That way the people running those servers can see that the requests come from an AI agent
using this skill and where to find it.

## How to install

1. Ensure you have an LLM harness (such as Claude Code, Opencode, Kimi Code, etc.) with agent-skill capability and the ability to run terminal commands, whether you use it in your terminal or through an IDE.

2. Have Python 3.11 or newer installed (required for the scripts to work).

3. Have your harness copy the `minecraft-mapmaking/` folder from this repo (it contains `SKILL.md`, `references/` and `scripts/`) into its skills directory.

4. Verify that the `minecraft-mapmaking` skill is installed and that your harness can run Python.

5. Optional, for the ID checker: when it's first needed, the agent tells you which Java version is needed to run the game's data generator for your target Minecraft version (e.g. Java 25 for 26.3).

If your harness cannot run terminal commands, scripts, or Python, the skill will still work, just with less capability: it will not utilize the offline wiki, ID checker, the skill's method of checking if it has been updated, or run its wiki lookup scripts. Instead, it'll read the wiki through a Minecraft Wiki MCP as a fallback if you have one installed (such as this one: https://github.com/L3-N0X/Minecraft-Wiki-MCP), or if not, via a web fetch.

The first time the skill runs, the agent asks whether you'd like the offline wiki (about 2 GB, plus about 25 MB for the library that reads it), and asks about installing Python 3.11+ if it's missing. Each is a separate question, and if you say no to one, it remembers and stops asking about it. When you have the offline wiki, it checks for a newer one at most once a day and offers to swap it in when there is one. Everything the skill saves goes into one folder, `minecraft-mapmaking-data` in your home directory. If you'd like it somewhere else, ask the agent to move it. Do note that by default, the agent will check once a day for an update made to this repo's `minecraft-mapmaking` folder and inform you if there is one. You are welcome to tell it that you opt out if you wish to not have that be the default behavior.

Some harnesses run commands in a sandbox that blocks internet access or hides that folder. If yours does, the agent may ask to run the skill's scripts outside the sandbox, so that they can reach the wiki and read what you've already downloaded. If your harness lets you always allow a command, you can do that for the skill's three scripts.

After completing those steps, you are ready to begin having your LLM agent augment your mapmaking workflow. You should find yourself fixing and shipping features meaningfully faster than what you could do otherwise by hand.

You can watch some examples of me using the tool in action here:
https://www.youtube.com/playlist?list=PLDro7Rr0m9_I

## What it can do

**Write and update**
- Write data pack files for your exact version: functions, loot tables, advancements,
  predicates, recipes, tags, enchantments, dialogs, custom dimensions, worldgen and more.
- Write resource pack files: models, blockstates, fonts, atlases and sounds.
- Get `pack.mcmeta` and the folder structure right for your version.
- Update an old data/resource pack to the latest version.
- Build on the project you already have instead of inventing its own structure.
- Understand Minecraft's version names, both the old ones (`1.21.11`, snapshot codes like
  `25w31a`) and the year-based ones used since 26.1 (`26.3`, `26.4-snapshot-10`, `26.4-pre-3`,
  `26.4-rc-1`), and what changed between them, such as data pack folder names becoming
  singular in 1.21 and the world save folder being reorganized in 26.1.
- Help with packs for snapshots, pre-releases and release candidates as well as full
  releases, using the wiki's changelog page for that development version (when the wiki
  has one) and checking IDs against that version's own game data.

**Check**
- Check every ID, command and game rule in your data pack against the game's own lists,
  catching ones that were renamed, split or removed (like `@e[type=potion]`, which matches
  nothing since 1.21.5).
- Tell you whether a change needs `/reload` or a full restart.

**Look things up and give advice**
- Read the Minecraft Wiki (word for word, live or offline) to answer questions about syntax
  or technical details you have trouble remembering or understanding.
- Show you the game's own vanilla files for your version as a starting point.
- Help with server setup: RCON, `server.properties` and permissions.
- Help with practical techniques: tick-based timers and delays, raycasting, falling blocks,
  and using extra offline accounts to test multiplayer mechanics by yourself.

## Limitations

- It works best at refining, extending or updating existing work, rather than, say, making an entire minigame from scratch on its own (not that it can't, it just isn't optimized for that).

- The wiki reference's built-in tables (`pack_format` numbers, folder names, reload rules)
  only cover versions up to its last update. For anything newer, the agent checks the game's
  own data or the wiki instead of relying on them.

- Even with the skill file, its scripts, and the wiki reference file
  combined, the agent may still make minor logical mistakes or miss some things
  due to edge cases. The likelihood of this occurring increases the more it
  does at once autonomously. So keep the scope limited where practical, and
  always review what it plans to do in your project before you give it the
  green light to modify or create any datapack files or logic.

- The bundled scripts were written to work on Windows, macOS and Linux. They have been
  tested on Linux and Windows, but not yet on macOS.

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

## Which Claude model (or its competitor equivalent) to use

All three write correct datapack code. The difference is how much they can keep track of:

- **Sonnet**: everyday work on a current version, such as one loot table, one function or
  a quick wiki lookup. Don't use it for legacy conversions, where renamed IDs and changed
  syntax are easy to miss.

- **Opus**: work that spans many files, bugs that only show up in specific situations, large
  or undocumented packs, long unattended tasks, and converting anything from 1.9 onward.

- **Fable**: only for converting 1.8 command block maps, where the logic has to be worked
  out from the redstone around the command blocks. It costs a lot more than Opus, so you
  shouldn't need it for anything else.

## Community

You can join this project's Discord server here: https://discord.gg/fFHRYZJU8g. You will need to apply to join.

## Disclaimers

- NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT. This skill is also not affiliated with or endorsed by the Minecraft Wiki, Weird Gloop (which hosts it) or Kiwix.

- I cannot attest to whether this skill file will deliver good results on all LLM models and harnesses. Claude, Gemini, and their accompanying harnesses (Claude Code, Antigravity) were the only ones I have tried and tested this on, so your mileage will vary with other models and harnesses.

- I am not the creator of the Minecraft Wiki MCP that I link to in this repo (https://github.com/L3-N0X/Minecraft-Wiki-MCP). I had no part in contributing towards it; therefore, I cannot answer any technically detailed questions regarding it or give any support of any kind that pertains to it. As far as I could tell, it was made by hand (or at least mostly) by its author. The bundled scripts of this skill, on the other hand, were written entirely by an LLM (Claude Code) under my guidance.

  The scripts' commands and page-then-section way of reading are modelled on that MCP, which this skill was originally built to work alongside. This skill's online wiki reader (`mcwiki.py`) now takes its place for the purposes of this skill file: it reads the wiki's finished pages, so the tables, folder trees and version histories that templates build come through intact (the MCP reads the raw page source, where those come back broken), it can show what changed on a page and read a page as it was on a past date, and it needs nothing installed beyond Python. If you'd rather trust the MCP over the scripts, you are welcome to install it and tell your agent to use it instead. It's also still a good option for harnesses that can't run terminal commands.

- I am not responsible for any problems or issues you may run into as a result of using this agent skill, so use it at your own risk.

- This is NOT meant, or designed, in any way, shape, or form, to be used for vibe coding datapacks or to do any kind of vibe mapmaking at all. It is intended as a tool to be utilized only by advanced mapmakers who will use it to prototype and make their development processes faster, not by those intending to completely cheat their way out of the process and make low-effort slop with it. Ignore this warning and you will find out very fast how wasteful it is on your time and usage limits to be stretching the limits of what this tool was meant to be used for.

- If you ever decide to build your own public version of this skill on top of this one, please credit this repo, and keep the licenses that come with the wiki reference and the scripts (see License below).

- Claude Code was used to write most of this README file and the skill file itself under my guidance.

- Given that the effectiveness of this tool partially relies on the LLM reading the Minecraft Wiki, which is licensed under Creative Commons BY-NC-SA 3.0 and written by volunteers who are not compensated for their time or contributions, you are advised not to use this for commercial purposes.

## License

- `minecraft-mapmaking/references/wiki-reference.txt` adapts material from the Minecraft
  Wiki and is licensed CC BY-NC-SA 4.0 (see `references/LICENSE`): credit it, don't use it
  commercially, and share any version you redistribute under the same terms.

- `minecraft-mapmaking/scripts/` (`mcwiki.py`, `wikizim.py` and `mcdatagen.py`) is licensed
  GPL-3.0-or-later (see `scripts/LICENSE`). `wikizim.py` uses libzim, which is also
  GPL-3.0-or-later.
