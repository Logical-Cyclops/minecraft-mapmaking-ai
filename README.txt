===============================================================================
ABOUT
===============================================================================
A Claude skill (minecraft-mapmaking) that turns Claude into a Minecraft Java
Edition mapmaking assistant. It pairs a curated Minecraft Wiki reference
(bundled inside the skill folder as references/wiki-reference.txt) with the
minecraft-wiki MCP server and WebFetch so Claude writes datapack and
resource-pack content against live, verified wiki data instead of relying on
whatever it happened to memorize during training.

This repo contains a top-level README.txt and the installable skill folder
minecraft-mapmaking/ (which holds SKILL.md and references/wiki-reference.txt).

Intended for advanced mapmakers speeding up an existing workflow — not for
beginners vibe-coding a datapack from a one-line prompt.


-------------------------------------------------------------------------------
WHAT THE AI CAN DO WITH THIS SKILL
-------------------------------------------------------------------------------
- Write syntactically correct, current-version datapack content: functions
  (.mcfunction), loot tables, advancements, item modifiers, predicates,
  recipes, tags, custom dimensions/worldgen, enchantments, dialogs, trial
  spawners, and the rest of the data-driven registries.

- Author resource-pack content: models, blockstates, item/predicate models,
  fonts, atlases, sounds.

- Write and reason about a correct pack.mcmeta (pack_format / min_format /
  max_format) and the correct, current folder structure for a target version.

- Look up commands, block/item/entity IDs, data components (1.20.5+) or the
  legacy NBT item format (pre-1.20.5), server config (RCON, MSMP,
  server.properties, ops/permissions), ticks, and timing mechanics — pulling
  the actual wiki page rather than guessing.

- Help with practical technique: raycasting via local (caret) coordinates,
  falling-block mechanics, offline multiplayer testing, and generating
  authoritative JSON reports straight from the game jar via the data generator.

- Know when to tell you "/reload will pick this up" vs. "this needs a world/
  server restart" (experimental / dynamic-registry content).

- Read the actual project you already have and scaffold new content from it,
  rather than inventing structure from scratch.


-------------------------------------------------------------------------------
LIMITATIONS (READ THIS)
-------------------------------------------------------------------------------
- NOT a beginner "make me a datapack" button. It assumes you know what you
  want and is at its best refining, extending, or converting existing work.

- The wiki reference snapshots (pack_format table, folder structure, reload
  behavior) are point-in-time. When a Minecraft version or registry newer than
  the wiki reference snapshot comes up, Claude is instructed to re-verify live rather than
  trust the snapshot — but that only works if it actually does so.

- Legacy conversion has a floor and a gradient (see below).

- Claude reads the wiki mostly through the minecraft-wiki MCP, and only falls
  back to WebFetch for the few template-heavy pages the MCP can't render (the
  pack_format table, folder trees, version-history changelogs). This is NOT a
  "fact-check everything Claude writes" situation, and it isn't meant to be:
  the high-stakes values from those pages (pack_format numbers, current folder
  names) are already verified and baked into the bundled reference, so Claude
  reads them from there rather than re-deriving them live. A fresh WebFetch only
  happens for something newer than the reference's tables, and even then the
  skill has Claude cross-check that value against a second wiki page on its own.
  So the risk of a mis-transcribed value is real but narrow and mostly
  self-handled — not a standing manual-review burden on you. The review that is
  worth your time is the next point (a glance at Claude's plan before
  green-lighting big or autonomous changes), not line-by-line checking of what
  it pulled from the wiki.

- Even with the MCP, skill file, and the wiki reference snapshot file
  combined, Claude may still make minor logical mistakes or miss some things
  due to edge cases. The likelihood of this occurring increases the more it
  does at once autonomously. So keep the scope limited where practical, and
  always review what Claude plans to do in your project before you give it the
  green light to modify or create any datapack files or logic.

-------------------------------------------------------------------------------
LEGACY CONVERSION SCOPE
-------------------------------------------------------------------------------
- Supported back to Minecraft 1.8 (The Bountiful Update). Requests to convert
  anything older are declined.

- 1.12 and later: smoothest — command logic already lives as text (.mcfunction).

- 1.9-1.11: high confidence — command blocks carry chain/repeat/conditional
  logic as structured data that can be extracted cleanly.

- 1.8: harder. Loops and conditionals were built from redstone (clocks, logic
  gates, comparator/scoreboard tricks), which isn't clean per-block data. Claude
  can extract command text automatically, but for anything beyond simple single-
  fire sequences you'll be asked to describe the intended mechanic in plain
  language so the behavior can be reconstructed reliably.


-------------------------------------------------------------------------------
WHICH CLAUDE MODEL TO USE (if you're on Claude)
-------------------------------------------------------------------------------
All three models write correct datapack code — the difference is when to
reach for which. Sonnet 5 handles anything you can hold in your head. Opus 5
takes over once too many files are in play to track manually, or you're
converting from a legacy version. Fable 5 is reserved for one specific
problem: reconstructing 1.8 command-block logic from a world save, where the
answer isn't written down anywhere and has to be inferred from the redstone
around it. Rough guide for mapmaking work specifically:

  SONNET 5  — fast, cost-effective, and near-Opus quality on coding and
              agentic tasks. Use it for anything in the current version: one
              loot table, one advancement, one predicate, one function with
              straightforward logic, a quick wiki lookup, or iterating on
              something you're actively watching turn-by-turn. Any legacy
              conversion, even a single file, goes to Opus 5 instead —
              version-drift traps like renamed or split registry IDs and
              changed data-component syntax are easy to carry over silently,
              and Opus's larger reasoning margin catches those more
              reliably.

  OPUS 5    — use it when coordinating several interlocking files that all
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

  FABLE 5   — converting 1.8 command block logic into a modern datapack means
              Claude has to read the raw 1.8 world file itself: extracting
              command text from block-entity NBT in the region files, while
              also examining adjacent redstone-related blocks (comparators,
              hoppers, repeaters, dust, etc.) to infer the emergent
              timing/logic those blocks encode, since pre-1.9 command blocks
              are single-fire and never store loops or conditionals as clean
              per-block data. It's priced well above Opus-tier, so treat it
              as a break-glass option for that scenario specifically — not a
              step you should expect to need otherwise.


-------------------------------------------------------------------------------
INSTALLATION STEPS
-------------------------------------------------------------------------------

(1) Ensure you have Claude Code installed in your command line interface (aka terminal).

(2) Have Claude connect to this MCP:
https://github.com/L3-N0X/Minecraft-Wiki-MCP

(3) Install the skill: copy the minecraft-mapmaking/ folder from this repo (it contains SKILL.md and references/wiki-reference.txt) into your Claude skills directory, ~/.claude/skills/. You can also just ask Claude to do this for you.

(4) Confirm that Claude can reach the wiki MCP and that the minecraft-mapmaking skill is installed — it should appear among Claude's available skills, with its SKILL.md and references/wiki-reference.txt in place.

After completing those steps, you are ready to begin getting Claude to augment your mapmaking workflow — you should find yourself fixing and shipping features meaningfully faster than was practical without it.

You can watch some examples of me using the tool here:
https://www.youtube.com/playlist?list=PLDro7Rr0m9_I

-------------------------------------------------------------------------------
DISCLAIMERS
-------------------------------------------------------------------------------

-This skill was created, optimized, and tested to work best with Claude Code in its command line interface form. You might not get as good of results in other AI models, or using Claude Code sans command line interface.

-I am not the creator of the Minecraft Wiki Model Context Protocol that I link to in this repo. So I cannot answer any technically detailed questions about it or give any support of any kind that pertains to it.

-No support will be given for any issues you may run into as a result of using this skill. Use this at your own risk.

-It should be worth repeating again so the point is made clear, that this is NOT a tool meant for, or designed, in any way shape or form, to be a tool for vibe coding datapacks or to do any kind of vibe mapmaking. It is meant for advanced mapmakers who are pretty seasoned in what they do with their craft already and know what they're doing. Ignoring this warning will just cause you to burn through your usage limits to the ground very fast.

-If you are going to make a better or more comprehensive version of this skill using the skill file as a scaffold, please be sure to credit this as a resource you have used that aided you in crafting it.

-Claude Code was used to write most of this README file and the skill file itself under my guidance.
