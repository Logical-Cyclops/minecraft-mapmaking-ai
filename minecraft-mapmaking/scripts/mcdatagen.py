#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minecraft Java Edition data-generator reports: the game's own lists, per version.

Runs Mojang's built-in data generator (in every server.jar since 1.13) and caches
its reports, then answers lookups from them. Standard library only. Needs Java to
generate (the version the game requires; `generate` says which).

Reports are cached in <data dir>/reports/<version>/, where the data dir is
~/minecraft-mapmaking-data (override with the MINECRAFT_MAPMAKING_DATA environment
variable). The server.jar is downloaded to a temporary folder and deleted afterwards.

Usage:
  mcdatagen.py list                          versions with cached reports, and each one's
                                             data/resource pack_format (from the jar)
  mcdatagen.py generate VERSION [--jar PATH] [--java PATH] [--yes]
                                             make the reports (asks nothing itself:
                                             without --yes it only says what it would
                                             download, so the agent can ask the user)
  mcdatagen.py check    VERSION PACK_DIR     flag IDs, command names and game rules in a
                                             pack that don't exist in VERSION
  mcdatagen.py lookup   VERSION ID           where an ID exists (registry, block, data)
  mcdatagen.py registry VERSION [NAME [FILTER]]   registry names, or one registry's entries
  mcdatagen.py block    VERSION BLOCK        a block's state properties and values
  mcdatagen.py command  VERSION NAME [DEPTH] a command's syntax, from the command tree
  mcdatagen.py folders  VERSION              data-pack folders (datapack.json, 1.21.2 and later)
  mcdatagen.py example  VERSION PATH         print a vanilla data file as the game ships it,
                                             e.g. worldgen/feature/large_dripstone
  mcdatagen.py examples VERSION FOLDER [TEXT]  vanilla files in a folder, only those
                                             containing TEXT if given
"""
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wikizim import SANDBOX_NOTE, access_denied  # noqa: E402

MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
UA = {"User-Agent": "minecraft-mapmaking-ai (LLM agent skill; mcdatagen.py; "
                    "+https://github.com/Logical-Cyclops/minecraft-mapmaking-ai)"}
KEEP_REPORTS = ("registries.json", "blocks.json", "commands.json", "datapack.json",
                "items.json", "json-rpc-api-schema.json", "loot_context_requirements.json")
VANILLA = "vanilla_data.json.gz"   # the jar's data/**/*.json, keyed by path after data/


def data_dir():
    return Path(os.environ.get("MINECRAFT_MAPMAKING_DATA")
                or Path.home() / "minecraft-mapmaking-data")


def report_dir(version):
    return data_dir() / "reports" / version


def fetch_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


# --- generate ------------------------------------------------------------------

FIRST_GENERATOR = "18w01a"   # the 1.13 snapshot that exposed the data generator


def version_info(version):
    m = fetch_json(MANIFEST)
    v = next((x for x in m["versions"] if x["id"] == version), None)
    if v is None:
        sys.exit(f"UNKNOWN VERSION: {version!r} is not in Mojang's version list "
                 f"(latest release {m['latest']['release']}, snapshot {m['latest']['snapshot']}). "
                 "Use the exact id, e.g. 26.3, 1.21.11, 1.20.4, 26.4-rc-1.")
    first = next((x for x in m["versions"] if x["id"] == FIRST_GENERATOR), None)
    if first and v["releaseTime"] < first["releaseTime"]:
        sys.exit(f"NO DATA GENERATOR: {version} predates the data generator (added in 1.13, "
                 f"snapshot {FIRST_GENERATOR}), so there are no reports to make. For pre-1.13 "
                 "versions use the wiki: History sections and \"Java Edition pre-flattening data "
                 "values\" (reference part 13).")
    d = fetch_json(v["url"])
    server = d.get("downloads", {}).get("server")
    if not server:
        sys.exit(f"NO SERVER JAR: Mojang publishes no server.jar for {version}.")
    return {"id": version, "server": server,
            "java": d.get("javaVersion", {}).get("majorVersion", 8),
            "released": d.get("releaseTime", "")[:10]}


def java_major(java):
    try:
        p = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'version "(\d+)(?:\.(\d+))?', p.stderr + p.stdout)
    if not m:
        return None
    major = int(m.group(1))
    return int(m.group(2) or 0) if major == 1 else major   # "1.8.0_x" -> 8


def find_java(explicit):
    if explicit:
        return explicit
    home = os.environ.get("JAVA_HOME")
    if home:
        for name in ("java", "java.exe"):
            p = Path(home) / "bin" / name
            if p.exists():
                return str(p)
    return shutil.which("java")


def download(url, dest, sha1):
    h = hashlib.sha1()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, \
            open(dest, "wb") as f:
        while chunk := r.read(1 << 20):
            h.update(chunk)
            f.write(chunk)
    if h.hexdigest() != sha1:
        sys.exit("DOWNLOAD FAILED: checksum mismatch on server.jar; try again.")


def game_zip(jar):
    """The jar holding the game's own files: the server.jar itself, or from 1.18 the
    inner jar the bundler server.jar carries."""
    z = zipfile.ZipFile(jar)
    if "META-INF/versions.list" in z.namelist():
        line = z.read("META-INF/versions.list").decode().split("\n")[0]
        inner = "META-INF/versions/" + line.split("\t")[2]
        z = zipfile.ZipFile(io.BytesIO(z.read(inner)))
    return z


def jar_version(jar):
    """The version id in the jar's version.json (absent in 1.13), or None."""
    z = zipfile.ZipFile(jar)
    if "version.json" not in z.namelist():
        return None
    v = json.loads(z.read("version.json"))
    return v.get("id") or v.get("name")


def save_vanilla(jar, out):
    """Keep the contents of the vanilla JSON data files (about 1.5 MB compressed in
    26.3); structure .nbt files are skipped. Returns how many files were saved."""
    z = game_zip(jar)
    files = {n[len("data/"):]: z.read(n).decode("utf-8", errors="replace")
             for n in z.namelist() if n.startswith("data/") and n.endswith(".json")}
    with gzip.open(out / VANILLA, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(files, f, separators=(",", ":"))
    return len(files)


def data_index(jar):
    """IDs of the vanilla data files (loot tables, enchantments, tags, worldgen...)."""
    z = game_zip(jar)
    names = z.namelist()
    index = {}
    for n in names:
        if not n.startswith("data/") or n.endswith("/"):
            continue
        parts = n.split("/")
        ns, rest = parts[1], parts[2:]
        if len(rest) < 2:
            continue
        depth = 2 if rest[0] in ("tags", "worldgen") and len(rest) > 2 else 1
        if rest[0] == "tags" and len(rest) > 3 and rest[1] == "worldgen":
            depth = 3
        category = "/".join(rest[:depth])
        ident = "/".join(rest[depth:]).rsplit(".", 1)[0]
        index.setdefault(category, []).append(f"{ns}:{ident}")
    for v in index.values():
        v.sort()
    return index


def pack_formats(jar):
    """The pack_format numbers Mojang wrote into the jar's version.json.

    Three layouts so far (checked against real jars): 1.14-1.16.5 a single number
    (data and resource were equal then); 1.17-1.21.8 {"resource", "data"};
    1.21.9+ {"resource_major", "resource_minor", "data_major", "data_minor"}.
    1.13 has no version.json. Any other layout is reported as unknown, never guessed.
    """
    z = zipfile.ZipFile(jar)
    if "version.json" not in z.namelist():
        return {"data": None, "resource": None,
                "note": "no version.json in this jar (1.13); use the reference's tables"}
    pv = json.loads(z.read("version.json")).get("pack_version")
    if isinstance(pv, int) and not isinstance(pv, bool):
        return {"data": str(pv), "resource": str(pv)}
    if isinstance(pv, dict):
        if all(isinstance(pv.get(k), int) for k in ("data", "resource")):
            return {"data": str(pv["data"]), "resource": str(pv["resource"])}
        parts = ("data_major", "data_minor", "resource_major", "resource_minor")
        if all(isinstance(pv.get(k), int) for k in parts):
            return {"data": f"{pv['data_major']}.{pv['data_minor']}",
                    "resource": f"{pv['resource_major']}.{pv['resource_minor']}"}
    return {"data": None, "resource": None,
            "note": "unrecognized pack_version layout in version.json (Mojang may have "
                    "changed it); use the reference's tables or the wiki"}


def check_jar(jar, version):
    v = jar_version(jar)
    if v is not None and v != version:
        sys.exit(f"WRONG JAR: {jar} is version {v}, not {version}.")


def add_vanilla(version, out, jar=None, yes=False):
    """Reports made before the vanilla files were saved: fetch the jar again for them
    only (no Java needed)."""
    info = version_info(version)
    size_mb = round(info["server"]["size"] / 1e6)
    if not yes:
        print(f"PLAN for {version}: the reports exist, but the vanilla data files aren't saved "
              "(reports made before they were). To add them:")
        print("  " + (f"use the jar at {jar}" if jar else
                      f"download server.jar from Mojang ({size_mb} MB, deleted afterwards)"))
        print("  no Java needed. Re-run with --yes once the user agrees.")
        return
    with tempfile.TemporaryDirectory(prefix="mcdatagen-") as tmp:
        if jar:
            server = Path(jar).resolve()
            check_jar(server, version)
        else:
            server = Path(tmp) / "server.jar"
            print(f"downloading server.jar ({size_mb} MB)...", file=sys.stderr)
            download(info["server"]["url"], server, info["server"]["sha1"])
        n = save_vanilla(server, out)
    meta = json.loads((out / "meta.json").read_text(encoding="utf-8"))
    meta["files"] = sorted(f.name for f in out.iterdir() if f.name != "meta.json")
    (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"OK: saved {n} vanilla data files for {version} to {out / VANILLA}")


def cmd_generate(version, jar=None, java=None, yes=False):
    out = report_dir(version)
    if (out / "meta.json").exists():
        if (out / VANILLA).exists():
            print(f"CACHED: reports for {version} already exist in {out}")
            return
        return add_vanilla(version, out, jar, yes)
    info = version_info(version)
    java = find_java(java)
    have = java_major(java) if java else None
    need = info["java"]
    size_mb = round(info["server"]["size"] / 1e6)
    if not yes:
        print(f"PLAN for {version} (released {info['released']}):")
        print(f"  needs Java {need}; found: {f'Java {have} at {java}' if have else 'no java'}")
        print("  " + (f"use the jar at {jar}" if jar else
                      f"download server.jar from Mojang ({size_mb} MB, deleted afterwards)"))
        print(f"  reports go to {out}")
        print("Re-run with --yes once the user agrees.")
        return
    if have is None:
        sys.exit(f"NO JAVA: Java {need} is required for {version}. Ask the user to install "
                 f"Java {need} (e.g. Eclipse Temurin from adoptium.net), or pass --java PATH.")
    if have < need:
        sys.exit(f"JAVA TOO OLD: {version} needs Java {need}; found Java {have} at {java}. "
                 f"Install Java {need} or pass --java PATH to one.")
    with tempfile.TemporaryDirectory(prefix="mcdatagen-") as tmp:
        tmp = Path(tmp)
        if jar:
            server = Path(jar).resolve()
            check_jar(server, version)
        else:
            server = tmp / "server.jar"
            print(f"downloading server.jar ({size_mb} MB)...", file=sys.stderr)
            download(info["server"]["url"], server, info["server"]["sha1"])
        bundler = "META-INF/versions.list" in zipfile.ZipFile(server).namelist()
        args = ([java, "-DbundlerMainClass=net.minecraft.data.Main", "-jar", str(server)]
                if bundler else [java, "-cp", str(server), "net.minecraft.data.Main"])
        print("running the data generator...", file=sys.stderr)
        p = subprocess.run(args + ["--reports"], cwd=tmp, capture_output=True, text=True)
        reports = tmp / "generated" / "reports"
        if p.returncode != 0 or not reports.is_dir():
            tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-15:])
            hint = f" It may need exactly Java {need} (found {have})." if have != need else ""
            sys.exit(f"GENERATOR FAILED (exit {p.returncode}).{hint}\n{tail}")
        out.mkdir(parents=True, exist_ok=True)
        for name in KEEP_REPORTS:
            if (reports / name).exists():
                shutil.copy2(reports / name, out / name)
        comp = reports / "minecraft" / "components" / "item"
        if comp.is_dir():
            merged = {f"minecraft:{f.stem}": json.loads(f.read_text(encoding="utf-8"))
                      for f in sorted(comp.glob("*.json"))}
            (out / "item_components.json").write_text(json.dumps(merged), encoding="utf-8")
        (out / "data_index.json").write_text(json.dumps(data_index(server)), encoding="utf-8")
        save_vanilla(server, out)
        meta = {"version": version, "released": info["released"], "java": have,
                "generated": date.today().isoformat(), "bundler_jar": bundler,
                "pack_format": pack_formats(server),
                "files": sorted(f.name for f in out.iterdir())}
        (out / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"OK: reports for {version} saved to {out}")
    print("  " + ", ".join(meta["files"]))
    print("  " + format_summary(meta))


def format_summary(meta):
    pf = meta.get("pack_format")
    if pf is None:
        return "pack_format: not recorded (reports made before this was added)"
    if pf.get("data") is None:
        return "pack_format: unknown (" + pf.get("note", "") + ")"
    return f"pack_format: data {pf['data']}, resource {pf['resource']}"


# --- loading reports -------------------------------------------------------------

class Reports:
    def __init__(self, version):
        self.version = version
        self.dir = report_dir(version)
        if not (self.dir / "meta.json").exists():
            sys.exit(f"NO REPORTS for {version}: run `mcdatagen.py generate {version}` first "
                     f"(ask the user before it downloads anything).\n{SANDBOX_NOTE}")
        self._cache = {}

    def load(self, name):
        if name not in self._cache:
            p = self.dir / name
            self._cache[name] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        return self._cache[name]

    @property
    def partial(self):
        """1.13 has no registries.json (it starts in 1.14): only blocks, items, commands."""
        return self.load("registries.json") is None

    def incomplete(self, why):
        sys.exit(f"REPORTS INCOMPLETE for {self.version}: {why} Mojang may have changed the "
                 "report format, so this script may need updating. IDs were NOT checked: "
                 "verify them against the wiki instead.")

    def registries(self):
        r = self.load("registries.json")
        if r is None:
            # Only 1.13 legitimately lacks registries.json, and its generator writes
            # items.json instead. Neither file means the format changed: fail loudly
            # rather than silently checking only items and blocks.
            if self.load("items.json") is None:
                self.incomplete("there is no registries.json (1.14+) or items.json (1.13).")
            return {"minecraft:item": set(self.load("items.json") or {}),
                    "minecraft:block": set(self.blocks())}
        regs = {k: set(v.get("entries", {})) for k, v in r.items()}
        if not any(regs.values()):
            self.incomplete("registries.json has no readable entries.")
        return regs

    def blocks(self):
        return self.load("blocks.json") or {}

    def item_components(self):
        """Default components per item: the "Default Components" report (26.1+, saved as
        item_components.json) or, in 1.20.5-1.21.11, items.json, which holds the same
        {"components": {...}} entries. Anything else (1.13's plain item list, an unknown
        layout) gives nothing rather than a guess."""
        comp = self.load("item_components.json")
        if comp:
            return comp
        items = self.load("items.json")
        if isinstance(items, dict) and items and all(
                isinstance(v, dict) and isinstance(v.get("components"), dict)
                for v in list(items.values())[:20]):
            return items
        return {}

    def vanilla(self):
        """{path after data/: file text}, or exit if these reports predate saving them."""
        if "vanilla" not in self._cache:
            p = self.dir / VANILLA
            if not p.exists():
                sys.exit(f"NO VANILLA FILES for {self.version}: these reports were made before "
                         f"they were saved. `mcdatagen.py generate {self.version}` (without "
                         "--yes first) says what it would download to add them; ask the user.")
            with gzip.open(p, "rt", encoding="utf-8") as f:
                self._cache["vanilla"] = json.load(f)
        return self._cache["vanilla"]

    def data(self):
        return self.load("data_index.json") or {}

    def where(self, ident):
        ident = norm(ident)
        hits = [f"registry {k}" for k, v in self.registries().items() if ident in v]
        if ident in self.blocks():
            hits.append("blocks.json")
        hits += [f"data {k}" for k, v in self.data().items()
                 if not k.startswith("tags/") and ident in v]
        return hits

    def tag_exists(self, ident):
        ident = norm(ident)
        return any(ident in v for k, v in self.data().items() if k.startswith("tags/"))


def norm(ident):
    ident = ident.strip().lstrip("#")
    return ident if ":" in ident else "minecraft:" + ident


# --- check -------------------------------------------------------------------------

NS_ID = re.compile(r"(#?)minecraft:([a-z0-9_./-]+)")
# command -> (index of the ID token after the command name, kind)
COMMAND_IDS = {
    "summon": [(0, "entity")],
    "give": [(1, "item")],
    "setblock": [(3, "block")],
    "fill": [(6, "block")],
    "particle": [(0, "particle")],
    "playsound": [(0, "sound")],
    "enchant": [(1, "enchantment")],
}


def tokens(cmd):
    """Split a command on spaces, keeping [..], {..} and quoted text together."""
    out, cur, depth, quote = [], "", 0, None
    for ch in cmd:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote, cur = ch, cur + ch
        elif ch in "[{(":
            depth, cur = depth + 1, cur + ch
        elif ch in "]})":
            depth, cur = max(depth - 1, 0), cur + ch
        elif ch == " " and depth == 0:
            if cur:
                out.append(cur)
            cur = ""
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out


def bare_id(tok):
    """'minecraft:stone[facing=up]{..}' / 'diamond_sword[...]' -> 'minecraft:stone'."""
    m = re.match(r"#?[a-z0-9_.-]+(?::[a-z0-9_./-]+)?", tok)
    return m.group(0) if m else None


def command_heads(line):
    """Yield (command name, arguments) for a function line and for each command it runs
    through `execute ... run` or `return run`."""
    t = tokens(line.lstrip("/"))
    while t:
        yield t[0], t[1:]
        if t[0] not in ("execute", "return") or "run" not in t:
            return
        t = t[t.index("run") + 1:]


def logical_lines(text):
    """Yield (first line number, line) for a function file, joining lines that end in a
    backslash with the next one (allowed since 1.20.2; leading spaces of the continued
    line are dropped)."""
    buf, start = None, 0
    for n, line in enumerate(text.splitlines(), 1):
        if buf is None:
            buf, start = line.rstrip(), n
        else:
            buf += line.strip()
        if buf.endswith("\\"):
            buf = buf[:-1]
            continue
        yield start, buf
        buf = None
    if buf is not None:
        yield start, buf


def command_tree(rep):
    """Top-level command names and /gamerule names from commands.json, or None for each
    part that can't be read. Game rules are literal words under /gamerule in every
    version since 1.13 (26.x lists both advance_time and minecraft:advance_time)."""
    tree = rep.load("commands.json")
    roots = tree.get("children") if isinstance(tree, dict) else None
    if not isinstance(roots, dict) or not roots:
        return None, None
    rules = roots.get("gamerule", {}).get("children") or {}
    if not rules or any(c.get("type") != "literal" for c in rules.values()):
        rules = None
    return set(roots), (set(rules) if rules else None)


MACRO_KEY = re.compile(r"[A-Za-z0-9_]+")


def macro_warnings(line):
    """Likely macro mistakes in one function line (wiki: Function (Java Edition) § Macros).
    A line without the leading $ keeps $(key) as literal text: a load error in most
    commands, printed as-is in say/tellraw text, so it's a warning, not an error."""
    if "$(" not in line:
        return []
    if not line.startswith("$"):
        return ["has $(...) but doesn't start with $, so $(...) stays literal text (a load "
                "error in most commands, printed as-is in say/tellraw text); add $ if it's "
                "meant as a macro line"]
    out = []
    for m in re.finditer(r"\$\(", line):
        close = line.find(")", m.end())
        if close == -1:
            out.append("unclosed $( in a macro line")
            break
        key = line[m.end():close]
        if not MACRO_KEY.fullmatch(key):
            out.append(f"$({key}) isn't a valid macro key (only a-z, A-Z, 0-9 and _)")
    return out


def command_checks(line):
    """Yield (kind, id) for IDs in known command argument positions."""
    if line.startswith("$") or "$(" in line:
        return
    segment = line.split(" run ")[-1].strip().lstrip("/")
    t = tokens(segment)
    if not t:
        return
    name, args = t[0], t[1:]
    if name == "effect" and len(args) >= 3 and args[0] == "give":
        yield "effect", bare_id(args[2])
    for idx, kind in COMMAND_IDS.get(name, []):
        if len(args) > idx:
            ident = bare_id(args[idx])
            if ident and not ident.startswith("#"):
                yield kind, ident


def selector_types(line):
    for m in re.finditer(r"@[aenprs]\[", line):
        i, depth, j = m.end(), 1, m.end()
        while j < len(line) and depth:
            depth += {"[": 1, "]": -1}.get(line[j], 0)
            j += 1
        for arg in re.split(r",(?![^\[{]*[\]}])", line[i:j - 1]):
            k, _, v = arg.partition("=")
            if k.strip() == "type":
                yield v.strip().lstrip("!")


KIND_REGISTRY = {"entity": "minecraft:entity_type", "item": "minecraft:item",
                 "block": "minecraft:block", "particle": "minecraft:particle_type",
                 "sound": "minecraft:sound_event", "effect": "minecraft:mob_effect"}


def own_ids(pack):
    """IDs the user's own content defines, so they aren't flagged as missing.

    Every file under a data/<namespace>/ folder in the pack folder (a single pack or a
    folder of packs), recorded under each of its trailing paths, plus structures saved
    in the world's generated/ folder (structure blocks write there) when the packs sit
    inside a world. Over-accepting here only risks missing a typo in the user's own IDs;
    vanilla IDs are still checked against the reports.
    """
    ids = set()
    roots = [pack]
    world = next((d for d in [pack, *pack.parents][:4] if (d / "level.dat").exists()), None)
    if world is not None and (world / "generated").is_dir():
        roots.append(world / "generated")
    for root in roots:
        for f in root.rglob("*"):
            if not f.is_file():
                continue
            parts = f.relative_to(root).with_suffix("").parts
            if root.name == "generated":           # generated/<ns>/structure(s)/<path>.nbt
                if len(parts) >= 3:
                    ids.add(f"{parts[0]}:{'/'.join(parts[2:])}")
                continue
            if "data" not in parts:
                continue
            i = parts.index("data")
            ns, rest = parts[i + 1:i + 2], parts[i + 2:]
            if not ns or len(rest) < 2:
                continue
            for j in range(1, len(rest)):
                ids.add(f"{ns[0]}:{'/'.join(rest[j:])}")
    return ids


def known_id(ident, everything, rep, components, own):
    """True if ident exists: directly, as a vanilla or pack-defined tag referenced
    without '#', as the user's own content, or as a data component followed by an NBT
    path (minecraft:profile.name)."""
    if ident in everything or ident in own or rep.tag_exists(ident):
        return True
    base = ident
    while "." in base.split(":", 1)[1]:
        base = base.rsplit(".", 1)[0]
        if base in components:
            return True
    return False


def cmd_check(version, pack):
    rep = Reports(version)
    regs = rep.registries()
    data = rep.data()
    everything = set().union(*regs.values()) | set(rep.blocks())
    for k, v in data.items():
        if not k.startswith("tags/"):
            everything |= set(v)
    problems = []
    macro = []
    if rep.partial:
        print(f"NOTE: {version} reports have no registries.json (it starts in 1.14), so only "
              "item and block IDs in commands are checked; entity types, effects, selectors and "
              "JSON IDs can't be.\n")
    pack = Path(pack).resolve()
    own = own_ids(pack)
    components = regs.get("minecraft:data_component_type", set())
    roots, rules = command_tree(rep)
    if roots is None:
        print(f"NOTE: no readable commands.json in the {version} reports, so command names and "
              "game rules were NOT checked.\n")
    elif rules is None:
        print(f"NOTE: /gamerule in {version}'s commands.json isn't a plain list of rule names, "
              "so game rules were NOT checked (Mojang may have changed the format).\n")
    files = [p for p in pack.rglob("*") if p.suffix in (".mcfunction", ".json") and p.is_file()]
    if not files:
        sys.exit(f"NOTHING CHECKED: no .mcfunction or .json files found in {pack}. Check the "
                 f"path.\n{SANDBOX_NOTE}")
    for f in files:
        rel = f.relative_to(pack)
        text = f.read_text(encoding="utf-8", errors="replace")
        for n, line in (logical_lines(text) if f.suffix == ".mcfunction"
                        else enumerate(text.splitlines(), 1)):
            s = line.strip()
            if not s or s.startswith("#") and f.suffix == ".mcfunction":
                continue
            found = []
            for hash_, path in ([] if rep.partial else NS_ID.findall(s)):
                ident = "minecraft:" + path.rstrip("./")
                if hash_:
                    if not rep.tag_exists(ident) and ident not in own:
                        found.append((ident, "#tag", f"no tag #{ident} in {version} or in the packs"))
                elif not known_id(ident, everything, rep, components, own):
                    found.append((ident, "id", f"not in any {version} registry, block list or "
                                               "vanilla data"))
            if f.suffix == ".mcfunction":
                for why in macro_warnings(s):
                    macro.append(f"{rel}:{n}: {why}\n    {s[:160]}")
                for t in ([] if rep.partial else selector_types(s)):
                    if "$(" in t:
                        continue
                    if t.startswith("#"):
                        if not rep.tag_exists(t) and norm(t) not in own:
                            found.append((norm(t), "#tag", f"no vanilla entity-type tag {t}"))
                    elif norm(t) not in regs.get("minecraft:entity_type", set()):
                        found.append((norm(t), "type=", f"not a {version} entity type"))
                for name, args in ([] if s.startswith("$") or roots is None else command_heads(s)):
                    if "$(" in name:
                        break
                    if name not in roots:
                        found.append(("/" + name, "command", f"no /{name} command in {version} "
                                      "(removed or renamed, or a mod/plugin command)"))
                        break
                    if name == "gamerule" and rules and args and "$(" not in args[0] \
                            and args[0] not in rules:
                        found.append(("gamerule " + args[0], "game rule",
                                      f"not a {version} game rule (renamed or removed); "
                                      f"`command {version} gamerule 1` lists them"))
                for kind, ident in command_checks(s):
                    if not ident or rep.partial and kind not in ("item", "block"):
                        continue
                    if kind == "enchantment":    # data-driven from 1.21, a registry before
                        ok = (norm(ident) in data.get("enchantment", [])
                              or norm(ident) in regs.get("minecraft:enchantment", set()))
                    else:
                        ok = norm(ident) in regs.get(KIND_REGISTRY[kind], set())
                    if not ok:
                        found.append((norm(ident), kind, f"not a {version} {kind}"))
            seen = set()
            # specific checks (type=, command arguments) come last; report each ID once,
            # preferring the specific explanation
            for ident, kind, why in reversed(found):
                if ident in seen:
                    continue
                seen.add(ident)
                # other namespaces are the pack's own
                if kind in ("command", "game rule") or ident.split(":", 1)[0] == "minecraft":
                    problems.append(f"{rel}:{n}: {ident} ({kind}) — {why}\n    {s[:160]}")
    print(f"Checked {len(files)} files in {pack} against {version} reports.")
    if not problems:
        print("No unknown minecraft: IDs, commands or game rules found. (This checks names "
              "only, not syntax or logic;"
              " still smoke-test in game.)")
    else:
        print(f"{len(problems)} possible problems — each ID, command or game rule is absent "
              f"from {version}'s own lists "
              "and from the packs' own files, so it was likely renamed, split or removed (or "
              "is a resource-pack ID, which this can't see):\n")
        print("\n".join(problems))
    if macro:
        print(f"\n{len(macro)} macro warnings (macro lines are only parsed when the function "
              "runs, so a clean load doesn't prove them; call the function in game):\n")
        print("\n".join(macro))


# --- lookups ------------------------------------------------------------------------

def cmd_lookup(version, ident):
    rep = Reports(version)
    hits = rep.where(ident)
    tag = rep.tag_exists(ident)
    i = norm(ident)
    if not hits and not tag:
        print(f"{i}: NOT FOUND in {version} (registries, blocks, vanilla data, tags).")
        close = sorted({x for v in rep.registries().values() for x in v
                        if i.split(":")[1] in x})[:20]
        if close:
            print("Similar IDs: " + ", ".join(close))
        return
    for h in hits:
        print(f"{i}: {h}")
    if tag:
        print(f"#{i}: vanilla tag ({', '.join(k for k, v in rep.data().items() if k.startswith('tags/') and i in v)})")
    b = rep.blocks().get(i)
    if b and b.get("properties"):
        print("block states: " + "; ".join(f"{k}={'|'.join(v)}" for k, v in b["properties"].items()))
    if f"registry minecraft:context_key_set" in hits:
        ctx = (rep.load("loot_context_requirements.json") or {}).get(i)
        if isinstance(ctx, dict):
            fmt = lambda k: ", ".join(x.replace("minecraft:", "") for x in ctx.get(k, [])) or "none"
            print(f"loot context: allowed {fmt('allowed')}; required {fmt('required')}")
        else:
            print("loot context values: not in these reports (the report starts in 26.4; 26.4 "
                  "reports made before mcdatagen kept it need regenerating, so ask first)")
    comp = rep.item_components().get(i)
    if comp:
        print("default item components: " + json.dumps(comp)[:1500])


def cmd_registry(version, name=None, flt=None):
    rep = Reports(version)
    regs = rep.registries()
    if not name:
        print(f"{len(regs)} registries in {version} (static; data-driven ones like enchantment "
              "are under `data` in lookup results):")
        for k in sorted(regs):
            print(f"  {k}  ({len(regs[k])})")
        return
    entries = regs.get(norm(name))
    if entries is None:
        data = rep.data().get(name.replace("minecraft:", ""))
        if data is None:
            sys.exit(f"no registry {name!r}; run `registry {version}` for the list")
        entries = set(data)
    rows = sorted(e for e in entries if not flt or flt in e)
    print("\n".join(rows))
    print(f"({len(rows)} entries)")


def cmd_block(version, block):
    rep = Reports(version)
    b = rep.blocks().get(norm(block))
    if b is None:
        sys.exit(f"{norm(block)} is not a block in {version}")
    for k, v in (b.get("properties") or {}).items():
        print(f"{k}: {', '.join(v)}")
    default = next((s.get("properties") for s in b.get("states", []) if s.get("default")), None)
    print(f"default: {default or '(no properties)'}")


def cmd_command(version, name, depth=6):
    tree = Reports(version).load("commands.json")
    if not tree:
        sys.exit("no commands.json in these reports")
    node = tree["children"].get(name.lstrip("/"))
    if node is None:
        sys.exit(f"no command /{name} in {version}")
    lines = []
    unknown = []

    def label(n, key):
        if n["type"] == "literal":
            return key
        # Up to 26.3: "parser": "minecraft:entity". From 26.4: "argument": {"type": ...}.
        arg = n.get("argument") if isinstance(n.get("argument"), dict) else {}
        p = n.get("parser") or arg.get("type")
        if not isinstance(p, str):
            unknown.append(key)
            p = "?"
        # 26.4+: loot-related arguments name the loot context they run in
        ctx = arg.get("context")
        ctx = f" @{ctx.replace('minecraft:', '')}" if isinstance(ctx, str) else ""
        return f"<{key}:{p.replace('minecraft:', '').replace('brigadier:', '')}{ctx}>"

    def walk(n, parts, d):
        if len(lines) > 300:
            return
        if n.get("executable"):
            lines.append(" ".join(parts))
        if "redirect" in n:
            lines.append(" ".join(parts) + f"  -> continues as /{' '.join(n['redirect'])} ...")
        if d >= depth:
            if n.get("children"):
                lines.append(" ".join(parts) + " ...")
            return
        for k, c in n.get("children", {}).items():
            walk(c, parts + [label(c, k)], d + 1)

    walk(node, [name.lstrip("/")], 0)
    print("\n".join(dict.fromkeys(lines)))
    if unknown:
        print(f"\nWARNING: the argument type of {len(set(unknown))} argument(s) couldn't be read "
              "(shown as '?'). Mojang may have changed the commands.json format; check the "
              "command's wiki page for those arguments.")


def vanilla_key(path, files, folder=False):
    """'worldgen/feature/large_dripstone' -> 'minecraft/worldgen/feature/large_dripstone.json'.
    Also accepts data/..., a .json ending, a namespace folder or ns:path."""
    p = path.strip().replace("\\", "/").strip("/")
    if p.startswith("data/"):
        p = p[len("data/"):]
    if ":" in p.split("/")[0]:
        ns, _, rest = p.partition(":")
        p = ns + "/" + rest
    namespaces = {k.split("/", 1)[0] for k in files}
    if p.split("/", 1)[0] not in namespaces:
        p = "minecraft/" + p
    if folder:
        return p.removesuffix(".json").rstrip("/") + "/"
    return p if p.endswith(".json") else p + ".json"


def shown(key):
    return key.removeprefix("minecraft/").removesuffix(".json")


def cmd_example(version, path):
    files = Reports(version).vanilla()
    key = vanilla_key(path, files)
    if key in files:
        print(f"# data/{key} in {version} (vanilla files leave out optional fields at their "
              "defaults)")
        print(files[key])
        return
    name = key.rsplit("/", 1)[-1]
    close = [k for k in files if k.endswith("/" + name)] or \
            [k for k in files if name.removesuffix(".json") in k.rsplit("/", 1)[-1]]
    print(f"no vanilla file data/{key} in {version}.")
    if close:
        here = key.rsplit("/", 1)[0] + "/"
        close.sort(key=lambda k: (not k.startswith(here), k))
        print("Similar files:\n  " + "\n  ".join(shown(k) for k in close[:20]))


def cmd_examples(version, folder, text=None):
    files = Reports(version).vanilla()
    prefix = vanilla_key(folder, files, folder=True)
    inside = sorted(k for k in files if k.startswith(prefix))
    if not inside:
        # list what the nearest existing parent folder holds, so a renamed folder shows up
        # (e.g. worldgen/feature in 1.21.11 lists worldgen/configured_feature)
        parent = prefix.rstrip("/").split("/")
        while len(parent) > 1:
            parent = parent[:-1]
            base = "/".join(parent) + "/"
            subs = sorted({base + k[len(base):].split("/")[0] for k in files
                           if k.startswith(base) and "/" in k[len(base):]})
            if subs:
                where = shown(base.rstrip("/")) if len(parent) > 1 else "data/minecraft"
                sys.exit(f"no vanilla files under data/{prefix} in {version}. Folders in "
                         f"{where}: " + ", ".join(shown(t) for t in subs))
        sys.exit(f"no vanilla files under data/{prefix} in {version}.")
    hits = [k for k in inside if text is None or text in files[k]]
    what = f" containing {text!r}" if text is not None else ""
    print(f"{len(hits)} of {len(inside)} vanilla files in data/{prefix}{what} ({version}):")
    for k in hits[:200]:
        print("  " + shown(k))
    if len(hits) > 200:
        print(f"  ... and {len(hits) - 200} more; add TEXT to narrow it down")


def cmd_folders(version):
    d = Reports(version).load("datapack.json")
    if not d:
        sys.exit(f"no datapack.json for {version} (the folder report starts in 1.21.2); use "
                 "reference part 11 instead: the core folders, the pre-1.21 plural names and "
                 "Data pack § History")
    print("Folders under data/<namespace>/ for " + version + ". 'experimental' = Mojang's "
          "stable:false, the folders the wiki marks with *\n(they need a world rejoin or "
          "restart, not /reload; see reference part 12).\n")
    print(f"  {'folder':40} {'status':13} tags")
    unknown = False
    for group in ("registries", "others"):
        for k, v in sorted(d.get(group, {}).items()):
            if group == "registries" and not v.get("elements"):
                continue
            folder = k.replace("minecraft:", "")
            if "stable" not in v:                  # don't guess: a wrong "stable" means a
                flag, unknown = "unknown", True    # useless /reload instead of a rejoin
            else:
                flag = "stable" if v["stable"] else "experimental"
            print(f"  {folder:40} {flag:13} {'yes' if v.get('tags') else 'no'}")
    if unknown:
        print("\n'unknown' = this version's datapack.json doesn't say (Mojang may have changed "
              "its format).\nUse the reference's folder table (part 11) or the wiki; if still "
              "unsure, tell the user to\nrejoin or restart rather than rely on /reload.")


def cmd_list():
    root = data_dir() / "reports"
    vs = sorted(p.name for p in root.iterdir() if (p / "meta.json").exists()) if root.is_dir() else []
    print("cached report versions:" + ("" if vs else " (none)"))
    for v in vs:
        meta = json.loads((root / v / "meta.json").read_text(encoding="utf-8"))
        saved = "vanilla files saved" if (root / v / VANILLA).exists() else "no vanilla files"
        print(f"  {v:12} {format_summary(meta)}; {saved}")
    if not vs:
        print(SANDBOX_NOTE)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    opts = {}
    it = iter(argv[1:])
    for a in it:
        if a in ("--jar", "--java"):
            opts[a[2:]] = next(it, None)
        elif a == "--yes":
            opts["yes"] = True
    args = [a for a in args if a not in (opts.get("jar"), opts.get("java"))]
    if not args:
        sys.exit(__doc__)
    cmd, rest = args[0], args[1:]
    try:
        if cmd == "list":
            cmd_list()
        elif cmd == "generate" and rest:
            cmd_generate(rest[0], opts.get("jar"), opts.get("java"), opts.get("yes", False))
        elif cmd == "check" and len(rest) == 2:
            cmd_check(*rest)
        elif cmd == "lookup" and len(rest) == 2:
            cmd_lookup(*rest)
        elif cmd == "registry" and rest:
            cmd_registry(*rest[:3])
        elif cmd == "block" and len(rest) == 2:
            cmd_block(*rest)
        elif cmd == "command" and len(rest) >= 2:
            cmd_command(rest[0], rest[1], int(rest[2]) if len(rest) > 2 else 6)
        elif cmd == "folders" and rest:
            cmd_folders(rest[0])
        elif cmd == "example" and len(rest) == 2:
            cmd_example(*rest)
        elif cmd == "examples" and len(rest) in (2, 3):
            cmd_examples(*rest)
        else:
            sys.exit(__doc__)
    except urllib.error.URLError as e:
        sys.exit(f"NETWORK ERROR: {e.reason}. Generating needs internet once per version; "
                 f"lookups on cached reports work offline.\n{SANDBOX_NOTE}")
    except OSError as e:
        if not access_denied(e):
            raise
        sys.exit(f"FOLDER BLOCKED: couldn't read or write {e.filename or data_dir()} "
                 f"({e.strerror}).\n{SANDBOX_NOTE}")


if __name__ == "__main__":
    main(sys.argv)
