#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline Minecraft Wiki: set up, update and read a Kiwix .zim snapshot of the English wiki.

Mirrors the minecraft-wiki MCP workflow (page -> section) on a local snapshot. Reading
needs Python 3.11+ and libzim (GPL-3.0-or-later), which `setup` installs into a private
virtual environment; every command re-runs itself inside that environment when needed,
so always call it with any Python 3.11+. HTML is turned into text with the standard
library: tables become "| a | b |" rows, lists become indented "- " items.

Everything lives in ~/minecraft-mapmaking-data (override with the MINECRAFT_MAPMAKING_DATA
environment variable): wiki/ holds the snapshot and wiki/venv the environment, and
state.json remembers a decline and the date of the last update check.

Setup and upkeep (run `status` at the start of every session):
  wikizim.py status [--offline]   what's installed, what to offer; checks for a newer
                                  snapshot at most once per calendar day
  wikizim.py setup                create the environment and install libzim (ask first)
  wikizim.py download [--remove-old]
                                  download the newest English snapshot (~2 GB, ask first),
                                  resumable and SHA-256 verified; --remove-old deletes
                                  older snapshots after a verified download
  wikizim.py decline              the user said no: stop offering the offline wiki
  wikizim.py undecline            the user changed their mind
  wikizim.py skip-update          the user said no to this update only

Reading (newest snapshot in wiki/ unless --zim PATH is given):
  wikizim.py info                 snapshot date and newest release it covers
  wikizim.py page     TITLE       lead + numbered section list
  wikizim.py section  TITLE N|HEADING   one section, with its subsections
  wikizim.py full     TITLE       whole page as text
  wikizim.py search   QUERY [N]   full-text search (default 20 hits)
  wikizim.py suggest  QUERY [N]   title search (like a search box)
  wikizim.py category NAME        pages + subcategories in a category
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

KIWIX_DIR = "https://download.kiwix.org/zim/other/"
UA = {"User-Agent": "minecraft-mapmaking-skill/1 (wikizim.py)"}
ZIM_RE = re.compile(r"minecraft\.wiki_en_all(?:_([a-z]+))?_(\d{4}-\d{2})\.zim")
FLAVOR_ORDER = {"nopic": 0, None: 1, "maxi": 2, "full": 3}   # same month: smallest first


# --- paths and state -----------------------------------------------------------------

def data_dir():
    return Path(os.environ.get("MINECRAFT_MAPMAKING_DATA")
                or Path.home() / "minecraft-mapmaking-data")


def wiki_dir():
    return data_dir() / "wiki"


def venv_python():
    v = wiki_dir() / "venv"
    return v / "Scripts" / "python.exe" if os.name == "nt" else v / "bin" / "python"


def load_state():
    try:
        s = json.loads((data_dir() / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        s = {}
    s.setdefault("offline_wiki", {})
    return s


def save_state(s):
    data_dir().mkdir(parents=True, exist_ok=True)
    (data_dir() / "state.json").write_text(json.dumps(s, indent=2), encoding="utf-8")


def zim_key(name):
    m = ZIM_RE.fullmatch(name)
    return (m.group(2), -FLAVOR_ORDER.get(m.group(1), 9)) if m else ("", 0)


def local_snapshots():
    d = wiki_dir()
    zims = [p for p in d.glob("*.zim") if ZIM_RE.fullmatch(p.name)] if d.is_dir() else []
    return sorted(zims, key=lambda p: zim_key(p.name), reverse=True)


def have_libzim():
    try:
        import libzim  # noqa: F401
        return True
    except ImportError:
        return False


def venv_has_libzim():
    vp = venv_python()
    if not vp.exists():
        return False
    return subprocess.run([str(vp), "-c", "import libzim"], capture_output=True).returncode == 0


def rerun_in_venv():
    """Re-run this command inside wiki/venv when libzim isn't importable here."""
    vp = venv_python()
    if have_libzim():
        return
    if vp.exists() and Path(sys.executable).resolve() != vp.resolve():
        sys.exit(subprocess.run([str(vp), str(Path(__file__).resolve())] + sys.argv[1:]).returncode)
    sys.exit("LIBZIM MISSING: run `wikizim.py status` and offer `wikizim.py setup` to the user.")


# --- network -------------------------------------------------------------------------

def get(url, timeout=15, headers=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    return urllib.request.urlopen(req, timeout=timeout)


def latest_remote():
    """Newest English snapshot on download.kiwix.org: (filename, size_bytes, sha256, urls)."""
    with get(KIWIX_DIR) as r:
        listing = r.read().decode("utf-8", "replace")
    names = sorted(set(m.group(0) for m in ZIM_RE.finditer(listing)), key=zim_key, reverse=True)
    if not names:
        raise RuntimeError("no English Minecraft Wiki snapshot listed on download.kiwix.org")
    name = names[0]
    with get(KIWIX_DIR + name + ".meta4") as r:
        meta = r.read().decode("utf-8", "replace")
    size = int(re.search(r"<size>(\d+)</size>", meta).group(1))
    sha = re.search(r'<hash type="sha-256">([0-9a-f]{64})</hash>', meta).group(1)
    urls = [u for _, u in sorted(
        (int(p), unescape(u)) for p, u in
        re.findall(r'<url[^>]*priority="(\d+)"[^>]*>([^<]+)</url>', meta))]
    return name, size, sha, urls or [KIWIX_DIR + name]


# --- status --------------------------------------------------------------------------

def covers_up_to(zim):
    """Newest Java Edition release the snapshot knows about, cached per snapshot file."""
    s = load_state()
    cache = s["offline_wiki"].setdefault("covers", {})
    if zim.name in cache:
        return cache[zim.name]
    py = sys.executable if have_libzim() else str(venv_python())
    p = subprocess.run([py, str(Path(__file__).resolve()), "info", "--zim", str(zim)],
                       capture_output=True, text=True)
    m = re.search(r"covers releases up to: JE (\S+)", p.stdout)
    if not m:
        return None
    cache[zim.name] = m.group(1)
    save_state(s)
    return m.group(1)


def update_offer(old, new, size):
    gb = f" ({size / 1e9:.1f} GB)" if size else ""
    return (f"`wikizim.py download --remove-old` replaces {old} with {new}{gb}; "
            "drop --remove-old to keep both")


def cmd_status(offline=False):
    s = load_state()
    w = s["offline_wiki"]
    today = date.today().isoformat()
    print(f"DATA DIR: {data_dir()}")
    if w.get("declined"):
        print(f"OFFLINE WIKI: declined by the user on {w['declined']}. Don't offer it. If the "
              "user asks for it later, run `wikizim.py undecline`, then `status` again.")
        return
    offers = []
    py_ok = sys.version_info >= (3, 11)
    print(f"PYTHON: {sys.version.split()[0]} " + ("OK" if py_ok else "TOO OLD (libzim needs 3.11+)"))
    if not py_ok:
        offers.append("install Python 3.11 or newer (python.org), then run status again")
    lib = have_libzim() or venv_has_libzim()
    print("LIBZIM: " + ("installed" if lib else "missing"))
    if py_ok and not lib:
        offers.append("`wikizim.py setup` installs libzim into a private environment "
                      f"({wiki_dir() / 'venv'}), about 25 MB")
    snaps = local_snapshots()
    snap = snaps[0] if snaps else None
    if snap:
        cov = covers_up_to(snap) if lib else None
        print(f"SNAPSHOT: {snap.name}" + (f" (covers releases up to JE {cov})" if cov else ""))
    else:
        print("SNAPSHOT: none")
    if offline:
        print("UPDATE CHECK: skipped (--offline)")
    elif snap and w.get("last_update_check") == today:
        newer = w.get("latest_available")
        print(f"UPDATE CHECK: already done today ({today})")
        if newer and zim_key(newer) > zim_key(snap.name) and w.get("skipped") != newer:
            offers.append(update_offer(snap.name, newer, w.get("latest_size")))
    else:
        try:
            name, size, _, _ = latest_remote()
        except (urllib.error.URLError, OSError, RuntimeError, AttributeError) as e:
            print(f"UPDATE CHECK: couldn't reach download.kiwix.org ({e}); try again next session")
            name = None
        if name:
            w.update(last_update_check=today, latest_available=name, latest_size=size)
            save_state(s)
            gb = f"{size / 1e9:.1f} GB"
            if not snap:
                print(f"UPDATE CHECK: newest snapshot is {name} ({gb})")
                offers.append(f"`wikizim.py download` gets the offline wiki {name} ({gb})")
            elif zim_key(name) > zim_key(snap.name):
                print(f"UPDATE CHECK: newer snapshot available: {name} ({gb})")
                if w.get("skipped") != name:
                    offers.append(update_offer(snap.name, name, size))
            else:
                print(f"UPDATE CHECK: up to date (checked {today})")
    if not snap and offline:
        offers.append("no snapshot yet; downloading one needs an internet connection")
    if offers:
        print("\nOFFER THE USER (ask first; never run these unasked):")
        for o in offers:
            print(f"  - {o}")
        print("If they say no to the offline wiki: `wikizim.py decline`. "
              "No to just an update: `wikizim.py skip-update`.")
    else:
        print("\nREADY" if snap and lib else "")


def cmd_setup():
    if sys.version_info < (3, 11):
        sys.exit("PYTHON TOO OLD: libzim needs Python 3.11+.")
    v = wiki_dir() / "venv"
    if not venv_python().exists():
        wiki_dir().mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, "-m", "venv", str(v)], check=True)
    r = subprocess.run([str(venv_python()), "-m", "pip", "install", "--upgrade", "libzim"])
    if r.returncode or not venv_has_libzim():
        sys.exit("SETUP FAILED: pip couldn't install libzim (needs internet; wheels exist for "
                 "Windows x64, macOS 13+, Linux x86-64/arm64).")
    print(f"OK: libzim installed in {v}")


def cmd_download(remove_old=False):
    name, size, sha, urls = latest_remote()
    dest = wiki_dir() / name
    if dest.exists():
        print(f"ALREADY HAVE {name}")
    else:
        wiki_dir().mkdir(parents=True, exist_ok=True)
        part = dest.with_suffix(".zim.part")
        url = fastest_mirror(urls)
        fetch_resumable(url, urls, part, size)
        print("verifying SHA-256...", file=sys.stderr)
        h = hashlib.sha256()
        with open(part, "rb") as f:
            while chunk := f.read(1 << 22):
                h.update(chunk)
        if h.hexdigest() != sha:
            part.unlink()
            sys.exit("DOWNLOAD CORRUPT: checksum mismatch, partial file deleted; try again.")
        part.rename(dest)
        print(f"OK: {dest} ({size / 1e9:.1f} GB, verified)")
    s = load_state()
    w = s["offline_wiki"]
    w.update(last_update_check=date.today().isoformat(), latest_available=name,
             latest_size=size, skipped=None)
    save_state(s)
    if remove_old:
        for old in local_snapshots():
            if old.name != name:
                old.unlink()
                print(f"removed {old.name}")


def fastest_mirror(urls):
    best, best_rate = urls[0], 0.0
    for u in urls[:5]:
        try:
            t = time.monotonic()
            with get(u, timeout=10, headers={"Range": "bytes=0-2097151"}) as r:
                n = len(r.read())
            rate = n / max(time.monotonic() - t, 1e-3)
        except (urllib.error.URLError, OSError):
            continue
        if rate > best_rate:
            best, best_rate = u, rate
    print(f"mirror: {best} (~{best_rate / 1e6:.1f} MB/s)", file=sys.stderr)
    return best


def fetch_resumable(url, urls, part, size):
    tries = [url] + [u for u in urls if u != url]
    for attempt in range(8):
        u = tries[attempt % len(tries)]
        have = part.stat().st_size if part.exists() else 0
        if have >= size:
            return
        try:
            with get(u, timeout=60, headers={"Range": f"bytes={have}-"}) as r:
                mode = "ab" if r.status == 206 else "wb"
                done = have if mode == "ab" else 0
                last = -1
                with open(part, mode) as f:
                    while chunk := r.read(1 << 20):
                        f.write(chunk)
                        done += len(chunk)
                        pct = done * 100 // size
                        if pct // 5 != last:
                            last = pct // 5
                            print(f"  {pct}% ({done / 1e9:.2f} of {size / 1e9:.2f} GB)",
                                  file=sys.stderr)
        except (urllib.error.URLError, OSError) as e:
            print(f"  interrupted ({e}); resuming...", file=sys.stderr)
            time.sleep(3)
    if not part.exists() or part.stat().st_size < size:
        sys.exit(f"DOWNLOAD INCOMPLETE: kept {part}; run `wikizim.py download` again to resume.")


# --- reading ----------------------------------------------------------------------------

BLOCK = {"p", "div", "table", "ul", "ol", "dl", "pre", "blockquote", "figure",
         "section", "details", "summary", "tbody", "thead", "caption"}
SKIP_TAGS = {"script", "style", "noscript", "template"}
SKIP_CLASSES = {"navbox", "mw-editsection", "catlinks", "zim-footer",
                "printfooter", "mw-jump-link", "toc", "noprint", "reference"}
HEADINGS = {"h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6}
VOID = {"br", "img", "hr", "meta", "link", "input", "wbr", "source", "col"}


class Extract(HTMLParser):
    """Split an article into [(level, id, title, text)] (lead has level 1)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sections = [[1, "", "(lead)", []]]
        self.stack = []          # open tags; entries are (tag, skipping)
        self.skip_depth = 0
        self.in_content = False
        self.heading = None      # [level, id, [text]]
        self.pre = 0
        self.list_depth = 0
        self.cells = None        # current table row cells
        self.footer = []
        self.in_footer = 0

    def out(self, s):
        if self.heading is not None:
            self.heading[2].append(s)
        elif self.cells is not None and self.cells:
            self.cells[-1].append(s)
        else:
            self.sections[-1][3].append(s)

    def nl(self):
        self.out("\n")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = set((a.get("class") or "").split())
        if "zim-footer" in cls:
            self.in_footer = 1
        elif self.in_footer and tag not in VOID:
            self.in_footer += 1
        if a.get("id") == "mw-content-text":
            self.in_content = True
        skipping = bool(tag in SKIP_TAGS or cls & SKIP_CLASSES
                        or a.get("id") in ("toc", "catlinks"))
        if tag not in VOID:
            self.stack.append((tag, skipping))
            if skipping:
                self.skip_depth += 1
        if self.skip_depth or not self.in_content:
            return
        if tag in HEADINGS:
            self.heading = [HEADINGS[tag], a.get("id", ""), []]
        elif tag == "br":
            self.nl()
        elif tag == "pre":
            self.pre += 1
            self.nl()
        elif tag in ("ul", "ol", "dl"):
            self.list_depth += 1
            self.nl()
        elif tag in ("li", "dd", "dt"):
            self.nl()
            self.out("  " * max(self.list_depth - 1, 0) + ("- " if tag == "li" else ""))
        elif tag == "tr":
            self.cells = []
        elif tag in ("td", "th") and self.cells is not None:
            self.cells.append([])
        elif tag in BLOCK:
            self.nl()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        while self.stack:                    # pop to the matching tag (tolerate sloppy HTML)
            t, skipping = self.stack.pop()
            if skipping:
                self.skip_depth -= 1
            if t == tag:
                break
        if self.in_footer:
            self.in_footer -= 1
        if self.skip_depth or not self.in_content:
            return
        if tag in HEADINGS and self.heading is not None:
            lvl, hid, txt = self.heading
            self.heading = None
            title = re.sub(r"\s+", " ", "".join(txt)).strip()
            self.sections.append([lvl, hid, title, []])
        elif tag == "pre":
            self.pre -= 1
            self.nl()
        elif tag in ("ul", "ol", "dl"):
            self.list_depth -= 1
            self.nl()
        elif tag == "tr" and self.cells is not None:
            row = [re.sub(r"\s+", " ", "".join(c)).strip() for c in self.cells]
            self.cells = None
            if any(row):
                self.out("\n| " + " | ".join(row) + " |")
        elif tag in BLOCK:
            self.nl()

    def handle_data(self, data):
        if self.in_footer:
            self.footer.append(data)
        if self.skip_depth or not self.in_content:
            return
        if not self.pre:
            data = re.sub(r"\s+", " ", data)
        self.out(data)


def clean(text):
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+(?=[^ \t-])", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


class Wiki:
    def __init__(self, path):
        from libzim.reader import Archive
        self.z = Archive(str(path))

    def meta(self, key):
        try:
            return bytes(self.z.get_metadata(key)).decode("utf-8", "replace")
        except (KeyError, RuntimeError):
            return ""

    def resolve(self, title):
        """Title -> (entry, redirect chain). Accepts spaces or underscores."""
        p = title.strip().replace(" ", "_")
        cands = [p, p[:1].upper() + p[1:]]
        for c in cands:
            if self.z.has_entry_by_path(c):
                e, chain = self.z.get_entry_by_path(c), []
                while e.is_redirect:
                    e = e.get_redirect_entry()
                    chain.append(e.path)
                return e, chain
        for c in cands:                      # fall back to the title index
            if self.z.has_entry_by_title(c.replace("_", " ")):
                e, chain = self.z.get_entry_by_title(c.replace("_", " ")), []
                while e.is_redirect:
                    e = e.get_redirect_entry()
                    chain.append(e.path)
                return e, chain
        return None, None

    def parse(self, title, quiet=False):
        e, chain = self.resolve(title)
        if e is None:
            if quiet:
                return None
            sys.exit(f"NOT IN SNAPSHOT: {title!r}. It may be newer than the snapshot or renamed "
                     "(try suggest / search, then the live wiki); it does NOT mean the page "
                     "doesn't exist.")
        html = bytes(e.get_item().content).decode("utf-8", "replace")
        x = Extract()
        x.feed(html)
        x.close()
        secs = [(l, i, t, clean("".join(b))) for l, i, t, b in x.sections]
        m = re.search(r'title="Last edited on ([0-9-]+)"', html)
        rev = re.search(r"oldid=(\d+)", html)
        prov = (f"[offline snapshot {self.meta('Date')} | page last edited "
                f"{m.group(1) if m else '?'} | rev {rev.group(1) if rev else '?'}]")
        return e, chain, secs, prov

    def covers(self):
        r = self.parse("Java Edition", quiet=True)
        if not r:
            return None
        m = re.search(r"\| Latest version \|[^\n]*?Release:\s*([0-9][0-9A-Za-z.\-]*)", r[2][0][3])
        return m.group(1) if m else None

    def header(self, e, chain, prov):
        via = f"  (redirected -> {' -> '.join(chain)})" if chain else ""
        return f"# {e.title}{via}\n{prov}\n"


def section_slice(secs, idx):
    """Section idx plus all following deeper-level subsections."""
    lvl = secs[idx][0]
    end = idx + 1
    while end < len(secs) and secs[end][0] > lvl:
        end += 1
    return secs[idx:end]


def render(secs):
    out = []
    for l, _, t, body in secs:
        if l > 1:
            out.append("\n" + "#" * l + " " + t)
        if body:
            out.append(body)
    return "\n".join(out).strip()


def _call(obj, new, old, *a):
    """libzim >=4 uses snake_case; 3.x used camelCase."""
    return getattr(obj, new)(*a) if hasattr(obj, new) else getattr(obj, old)(*a)


def read(cmd, args, zim):
    rerun_in_venv()
    if zim is None:
        snaps = local_snapshots()
        if not snaps:
            sys.exit(f"NO SNAPSHOT in {wiki_dir()}: run `wikizim.py status`.")
        zim = snaps[0]
    w = Wiki(zim)
    z = w.z
    if cmd == "info":
        print(f"file: {Path(zim).name}")
        print(f"snapshot date: {w.meta('Date')}  articles: {z.article_count}")
        cov = w.covers()
        print(f"covers releases up to: JE {cov}" if cov else "covers releases up to: unknown")
    elif cmd in ("page", "full", "section"):
        e, chain, secs, prov = w.parse(args[0])
        print(w.header(e, chain, prov))
        if cmd == "full":
            print(render(secs))
        elif cmd == "page":
            print(secs[0][3][:3000])
            print("\nSections:")
            for n, (l, hid, t, body) in enumerate(secs[1:], 1):
                print(f"  {n:>3}. {'  ' * (l - 2)}{t}  [{len(body)} chars]")
        else:
            key = args[1]
            if key.isdigit():
                idx = int(key)
                if not 0 < idx < len(secs):
                    sys.exit(f"no section {idx}; run 'page' for the list")
            else:
                k = key.lower().replace("_", " ")
                hits = [n for n, s in enumerate(secs[1:], 1)
                        if s[2].lower() == k or s[1].lower().replace("_", " ") == k]
                if not hits:
                    sys.exit(f"no section {key!r}; run 'page' for the list")
                idx = hits[0]
            print(render(section_slice(secs, idx)))
    elif cmd == "search":
        from libzim.search import Query, Searcher
        n = int(args[1]) if len(args) > 1 else 20
        s = Searcher(z).search(Query().set_query(args[0]))
        print(_call(s, "get_estimated_matches", "getEstimatedMatches"), "matches")
        for p in _call(s, "get_results", "getResults", 0, n):
            print(" ", p)
    elif cmd == "suggest":
        from libzim.suggestion import SuggestionSearcher
        n = int(args[1]) if len(args) > 1 else 20
        s = SuggestionSearcher(z).suggest(args[0])
        for p in _call(s, "get_results", "getResults", 0, n):
            print(" ", p)
    elif cmd == "category":
        name = args[0] if args[0].lower().startswith("category:") else "Category:" + args[0]
        e, _ = w.resolve(name)
        if e is None:
            sys.exit(f"NOT IN SNAPSHOT: {name}")
        html = bytes(e.get_item().content).decode("utf-8", "replace")
        # members live in the generated blocks; above them are the description + navboxes
        body = html.split('class="mw-category-generated"', 1)[-1]
        body = body.split('class="catlinks"', 1)[0]
        # categories with >200 members are paginated into partial entries
        for kind in ("subcats", "pages"):
            n = 1
            while z.has_entry_by_path(pp := f"_categories_partials_{e.path}_{kind}_{n}"):
                body += bytes(z.get_entry_by_path(pp).get_item().content).decode("utf-8", "replace")
                n += 1
        seen = []
        for href in re.findall(r'<a [^>]*href="([^"#?]+)"', body):
            href = unescape(href)
            if href.startswith(("http", "/", "_")) or re.search(
                    r"\.(webp|png|svg|gif|css|js|ogg|mp3)$", href):
                continue
            if href not in seen:
                seen.append(href)
        for h in seen:
            print(" ", h)
        print(f"({len(seen)} links)")


def main(argv):
    zim, rest, flags, it = None, [], set(), iter(argv[1:])
    for a in it:
        if a == "--zim":
            zim = next(it, None)
        elif a.startswith("--"):
            flags.add(a)
        else:
            rest.append(a)
    if not rest:
        sys.exit(__doc__)
    cmd, args = rest[0], rest[1:]
    s = load_state()
    w = s["offline_wiki"]
    if cmd == "status":
        cmd_status(offline="--offline" in flags)
    elif cmd == "setup":
        cmd_setup()
    elif cmd == "download":
        try:
            cmd_download(remove_old="--remove-old" in flags)
        except (urllib.error.URLError, OSError, AttributeError) as e:
            sys.exit(f"DOWNLOAD FAILED: {e}")
    elif cmd == "decline":
        w["declined"] = date.today().isoformat()
        save_state(s)
        print("OK: won't offer the offline wiki again (undo with `wikizim.py undecline`).")
    elif cmd == "undecline":
        w.pop("declined", None)
        save_state(s)
        print("OK: run `wikizim.py status` to see what to set up.")
    elif cmd == "skip-update":
        w["skipped"] = w.get("latest_available")
        save_state(s)
        print(f"OK: won't offer {w['skipped']} again; a later snapshot will still be offered.")
    elif cmd in ("info", "page", "full", "section", "search", "suggest", "category"):
        need = {"info": 0, "page": 1, "full": 1, "section": 2, "search": 1,
                "suggest": 1, "category": 1}[cmd]
        if len(args) < need:
            sys.exit(__doc__)
        read(cmd, args, zim)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
