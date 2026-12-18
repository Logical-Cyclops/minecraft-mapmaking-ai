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
state.json remembers the user's answers and the date of the last update check.

Setup and upkeep (run `status` at the start of every session):
  wikizim.py status [--offline]   Python first, then the offline wiki, then this skill's own
                                  updates: what's installed and what to ask; checks for a
                                  newer snapshot and a skill update at most once per
                                  calendar day
  wikizim.py setup                create the environment and install libzim (ask first)
  wikizim.py download [--remove-old]
                                  download the newest English snapshot (~2 GB, ask first),
                                  resumable and SHA-256 verified; --remove-old deletes
                                  older snapshots after a verified download
  wikizim.py decline              the user said no: stop offering the offline wiki
  wikizim.py undecline            the user changed their mind
  wikizim.py skip-update          the user said no to this update only
  wikizim.py decline-python       the user won't install Python 3.11+: stop asking
  wikizim.py undecline-python     the user changed their mind

Updates to this skill (`status` compares its files with GitHub at most once a day):
  wikizim.py update-skill         replace the files that differ with GitHub's (ask first)
  wikizim.py skip-skill-update    the user said no to this version only
  wikizim.py decline-skill-updates    the user wants no more update offers
  wikizim.py undecline-skill-updates  the user changed their mind

Reading (newest snapshot in wiki/ unless --zim PATH is given):
  wikizim.py info                 snapshot date and newest release it covers
  wikizim.py page     TITLE       lead + numbered section list
  wikizim.py section  TITLE N|HEADING   one section, with its subsections
  wikizim.py full     TITLE       whole page as text
  wikizim.py search   QUERY [N]   full-text search (default 20 hits)
  wikizim.py suggest  QUERY [N]   title search (like a search box)
  wikizim.py category NAME        pages + subcategories in a category (exact name;
                                  `suggest "Category:Data pack"` finds it)
  wikizim.py categories TITLE     the categories a page is in
  wikizim.py redirect TITLE       where a title leads
Long output from full and section comes in pieces of up to 8000 characters, cut at line
breaks, with a note giving the --offset to continue from. mcwiki.py has the same commands for the live wiki.
"""
import base64
import errno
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
UA = {"User-Agent": "minecraft-mapmaking-ai (LLM agent skill; wikizim.py; "
                    "+https://github.com/Logical-Cyclops/minecraft-mapmaking-ai)"}
# The skill's own folder on GitHub (the README and anything else outside it don't count),
# and this installed copy of it.
REPO_API = "https://api.github.com/repos/Logical-Cyclops/minecraft-mapmaking-ai"
SKILL_PATH = "minecraft-mapmaking"
SKILL_DIR = Path(__file__).resolve().parent.parent
ZIM_RE = re.compile(r"minecraft\.wiki_en_all(?:_([a-z]+))?_(\d{4}-\d{2})\.zim")
FLAVOR_ORDER = {"nopic": 0, None: 1, "maxi": 2, "full": 3}   # same month: smallest first
# Printed (by all three scripts) with any result that a sandbox could have caused: scripts
# can't tell a blocked network or a hidden folder from a real outage or a first run.
SANDBOX_NOTE = (
    "NOTE: if your commands run in a sandbox, it may be blocking the network or hiding "
    "folders. Before acting on this, run this same command once more outside the sandbox, "
    "through your normal approval prompt. If that works, run this skill's scripts that way "
    "for the rest of the session. If it says the same thing, or there's no sandbox, it's real.")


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
    except (OSError, ValueError) as e:
        if isinstance(e, OSError) and access_denied(e):
            raise   # there, but blocked: don't treat the user as new or forget their answers
        s = {}
    s.setdefault("offline_wiki", {})
    s.setdefault("python", {})
    s.setdefault("skill_updates", {})
    return s


def save_state(s):
    data_dir().mkdir(parents=True, exist_ok=True)
    (data_dir() / "state.json").write_text(json.dumps(s, indent=2), encoding="utf-8")


def access_denied(e):
    """Was this OSError a blocked folder (no permission, read-only), not a missing file?"""
    return isinstance(e, PermissionError) or e.errno == errno.EROFS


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
    sys.exit("LIBZIM MISSING: run `wikizim.py status` and offer `wikizim.py setup` to the user.\n"
             + SANDBOX_NOTE)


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


def git_hash(b):
    """The fingerprint git and GitHub give a file's contents (its blob SHA-1)."""
    return hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()


def github(path):
    with get(f"{REPO_API}/{path}", headers={"Accept": "application/vnd.github+json"}) as r:
        return json.loads(r.read().decode("utf-8"))


def remote_skill():
    """The skill's folder on GitHub's main branch: (folder id, {path in it: fingerprint})."""
    t = github("git/trees/main?recursive=1")
    if t.get("truncated"):
        raise RuntimeError("GitHub's file list came back incomplete")
    folder, files = None, {}
    for e in t["tree"]:
        if e["path"] == SKILL_PATH and e["type"] == "tree":
            folder = e["sha"]
        elif e["type"] == "blob" and e["path"].startswith(SKILL_PATH + "/"):
            rel = e["path"][len(SKILL_PATH) + 1:]
            if ".." in Path(rel).parts:
                raise RuntimeError(f"unexpected file path on GitHub: {rel}")
            files[rel] = e["sha"]
    if not folder or not files:
        raise RuntimeError("the skill's folder isn't on GitHub's main branch")
    return folder, files


def matches(rel, sha):
    """Does this copy's file have that fingerprint? None if the file isn't here. Windows line
    endings don't count as a difference (a git clone on Windows may add them)."""
    try:
        b = (SKILL_DIR / rel).read_bytes()
    except FileNotFoundError:
        return None
    return sha in (git_hash(b), git_hash(b.replace(b"\r\n", b"\n")))


def differing(files):
    """GitHub's files whose copy here differs or is missing. Files only this copy has are
    ignored: they may be the user's own (removed skill files are handled by leftovers())."""
    return [rel for rel, sha in sorted(files.items()) if not matches(rel, sha)]


def note_removed(su, folder, files):
    """Save GitHub's latest file list, first noting the files that were on the previous one
    but aren't any more: removed from the skill. Each keeps its old fingerprint until it's
    dealt with, so an unedited copy here can be told apart from the user's own files."""
    removed = su.get("removed", {})
    for rel, sha in (su.get("files") or {}).items():
        if rel not in files:
            removed[rel] = sha
    su.update(remote=folder, files=files, removed={
        rel: sha for rel, sha in removed.items()
        if rel not in files and matches(rel, sha) is not None})


def leftovers(su):
    """Files removed from the skill that this copy still has: (unedited, edited by the user)."""
    unedited, edited = [], []
    for rel, sha in sorted(su.get("removed", {}).items()):
        m = matches(rel, sha)
        if m is not None:
            (unedited if m else edited).append(rel)
    return unedited, edited


def git_checkout():
    """Is this copy the repo itself (a clone)? Then git updates it, not update-skill."""
    return (SKILL_DIR.parent / ".git").exists()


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


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def snapshot_month(name):
    """'minecraft.wiki_en_all_full_2026-11.zim' -> 'November 2026'."""
    m = ZIM_RE.fullmatch(name or "")
    if not m:
        return name
    y, mo = m.group(2).split("-")
    return f"{MONTHS[int(mo) - 1]} {y}"


def cmd_status(offline=False):
    first_run = not (data_dir() / "state.json").exists()
    s = load_state()
    w, py = s["offline_wiki"], s["python"]
    today = date.today().isoformat()
    print(f"DATA DIR: {data_dir()}")
    if first_run:
        print("FIRST RUN: yes (include the data-folder and update-check paragraphs in your "
              "message)")
    asks = []
    changed = False            # state to save at the end
    maybe_hidden = first_run   # something looks missing; a sandbox may be hiding it
    incomplete = False         # the check couldn't finish: no connection, or couldn't save

    # 1. Python comes first: the live wiki reader and the ID checker need it too, whatever
    #    the user said about the offline wiki.
    py_ok = sys.version_info >= (3, 11)
    ver = sys.version.split()[0]
    if py_ok:
        print(f"PYTHON: {ver} OK (mcwiki.py and the ID checker can run)")
    elif py.get("declined"):
        print(f"PYTHON: {ver} TOO OLD; the user declined installing 3.11+ on {py['declined']}. "
              "Don't ask again. Wiki lookups: a Minecraft Wiki MCP if installed, otherwise a "
              "web fetch; no ID checker; no offline wiki.")
    else:
        print(f"PYTHON: {ver} TOO OLD (the scripts need 3.11+)")
        asks.append("PYTHON: install Python 3.11 or newer (python.org). "
                    "On no: `wikizim.py decline-python`.")

    # 2. The offline wiki, asked separately.
    if not py_ok and py.get("declined"):
        print("OFFLINE WIKI: needs Python 3.11+, which the user declined; ask about it only "
              "once Python works")
    elif w.get("declined"):
        print(f"OFFLINE WIKI: declined by the user on {w['declined']}. Don't offer it. If the "
              "user asks for it later, run `wikizim.py undecline`, then `status` again.")
    else:
        lib = py_ok and (have_libzim() or venv_has_libzim())
        print("LIBZIM: " + ("installed" if lib else "missing"))
        snaps = local_snapshots()
        snap = snaps[0] if snaps else None
        if snap:
            cov = covers_up_to(snap) if lib else None
            print(f"SNAPSHOT: {snap.name}" + (f" (covers releases up to JE {cov})" if cov else ""))
        else:
            print("SNAPSHOT: none")
        maybe_hidden = maybe_hidden or not snap or (py_ok and not lib)
        newer = None
        if offline:
            print("UPDATE CHECK: skipped (--offline)")
        elif snap and w.get("last_update_check") == today:
            print(f"UPDATE CHECK: already done today ({today})")
            newer = (w.get("latest_available"), w.get("latest_size"))
        else:
            try:
                name, size, _, _ = latest_remote()
                newer = (name, size)
                print(f"UPDATE CHECK: newest snapshot is {name} ({size / 1e9:.1f} GB, checked "
                      f"{today})")
            except (urllib.error.URLError, OSError, RuntimeError, AttributeError) as e:
                incomplete = True
                print(f"UPDATE CHECK: couldn't reach download.kiwix.org ({e}); try again next "
                      "session")
            if newer:
                w.update(last_update_check=today, latest_available=name, latest_size=size)
                changed = True
        name, size = newer or (None, None)
        gb = f"{size / 1e9:.1f} GB" if size else "size unknown"
        if not snap and name:
            needs = "" if py_ok else " Needs Python from the PYTHON question."
            steps = "`wikizim.py download`" if lib else "`wikizim.py setup`, then `wikizim.py download`"
            asks.append(f"OFFLINE WIKI: Kiwix's snapshot from {snapshot_month(name)}, about {gb}"
                        + ("" if lib else ", plus the libzim reading library (about 25 MB)")
                        + f".{needs} On yes: {steps}; after the download, tell the user the "
                        "\"covers releases up to\" version it prints. On no: `wikizim.py decline`.")
        elif snap and not lib and py_ok:
            asks.append("OFFLINE WIKI LIBRARY: the snapshot is here but libzim (about 25 MB) is "
                        "missing. On yes: `wikizim.py setup`. On no: `wikizim.py decline`.")
        elif snap and name and zim_key(name) > zim_key(snap.name) and w.get("skipped") != name:
            asks.append(f"UPDATE: a newer snapshot, from {snapshot_month(name)} ({gb}), "
                        f"replaces {snap.name}. On yes: `wikizim.py download --remove-old` (the "
                        "old file is deleted only after the new one is verified); then tell the "
                        "user the \"covers releases up to\" version it prints. On no: "
                        "`wikizim.py skip-update`.")
        elif not snap and not name and not offline:
            print("OFFLINE WIKI: can't offer it this session (download server unreachable)")

    # 3. Updates to this skill: its own folder compared with GitHub, once a day.
    su = s["skill_updates"]
    files = None
    if su.get("declined"):
        print(f"SKILL UPDATES: turned off by the user on {su['declined']}. Don't mention them; "
              "if the user asks for them, run `wikizim.py undecline-skill-updates`.")
    elif not py_ok:
        print("SKILL UPDATES: not checked (needs Python 3.11+, like the rest of the tools)")
    elif git_checkout():
        print("SKILL UPDATES: not checked (this copy is a git clone; update it with git)")
    elif offline:
        print("SKILL UPDATE CHECK: skipped (--offline)")
    elif su.get("last_check") == today and su.get("files"):
        folder, files, when = su.get("remote"), su["files"], "already checked today"
    else:
        try:
            folder, files = remote_skill()
            when = f"checked {today}"
            note_removed(su, folder, files)
            su["last_check"] = today
            changed = True
        except (urllib.error.URLError, OSError, RuntimeError, ValueError, KeyError) as e:
            incomplete = True
            print(f"SKILL UPDATE CHECK: couldn't reach GitHub ({e}); try again next session")
    if files is not None:
        unedited, edited = leftovers(su)
        groups = [(label, fs) for label, fs in (
            ("Updated", differing(files)),
            ("Removed from the skill (will be deleted)", unedited),
            ("Removed from the skill, but changed in this copy (will be kept)", edited)) if fs]
        diff = [f for _, fs in groups for f in fs]
        if not diff:
            print(f"SKILL UPDATE CHECK: up to date with GitHub ({when})")
        elif su.get("skipped") == folder:
            print(f"SKILL UPDATE CHECK: {len(diff)} file(s) differ from GitHub, but the user said "
                  "no to this version; don't mention it")
        else:
            print(f"SKILL UPDATE CHECK: {len(diff)} file(s) differ from GitHub ({when})")
            asks.append("SKILL UPDATE: the latest version on GitHub differs from this copy.\n"
                        + "".join(f"      {label}: {', '.join(fs)}\n" for label, fs in groups)
                        + "      On yes: `wikizim.py update-skill`. On no: "
                        "`wikizim.py skip-skill-update`. If they want no more update offers: "
                        "`wikizim.py decline-skill-updates`.")

    if changed:
        try:
            save_state(s)
        except OSError as e:
            incomplete = True
            print(f"COULDN'T SAVE to the data folder ({e}): answers and today's update checks "
                  "won't be remembered")

    if maybe_hidden or incomplete:
        print("\n" + SANDBOX_NOTE)
    if asks:
        print("\nASK THE USER, in one message (number the questions when there's more than one; "
              "never run these unasked):")
        for n, a in enumerate(asks, 1):
            print(f"  ({n}) {a}" if len(asks) > 1 else f"  - {a}")
    elif incomplete:
        print("\nCHECK INCOMPLETE: once the note above is settled, go straight to the task; the "
              "next session checks again.")
    else:
        print("\nREADY")


def cmd_update_skill():
    if sys.version_info < (3, 11):
        sys.exit("PYTHON TOO OLD: updating the skill needs Python 3.11+.")
    if git_checkout():
        sys.exit("NOT UPDATED: this copy is a git clone; update it with `git pull` instead.")
    s = load_state()
    su = s["skill_updates"]
    folder, files = remote_skill()
    note_removed(su, folder, files)
    diff = differing(files)
    unedited, edited = leftovers(su)
    if diff:
        new = {}
        for rel in diff:   # everything is downloaded and checked before anything is replaced
            b = base64.b64decode(github(f"git/blobs/{files[rel]}")["content"])
            if git_hash(b) != files[rel]:
                raise RuntimeError(f"{rel} came back damaged")
            new[rel] = b
        tmp = []
        try:
            for rel, b in new.items():
                dest = SKILL_DIR / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                t = dest.with_name(dest.name + ".new")
                t.write_bytes(b)
                tmp.append((t, dest))
        except OSError:
            for t, _ in tmp:
                t.unlink(missing_ok=True)
            raise
        for n, (t, dest) in enumerate(tmp):
            try:
                os.replace(t, dest)
            except OSError as e:   # very unlikely once every new file is written
                for t2, _ in tmp[n:]:
                    t2.unlink(missing_ok=True)
                sys.exit(f"UPDATE INCOMPLETE: couldn't replace {dest.name} ({e}); "
                         f"{n} of {len(tmp)} files were replaced. Run `wikizim.py update-skill` "
                         f"again.\n{SANDBOX_NOTE}")
    for rel in unedited:   # removed from the skill, and never edited here: a leftover
        try:
            (SKILL_DIR / rel).unlink()
        except FileNotFoundError:
            pass
        except OSError as e:
            sys.exit(f"UPDATE INCOMPLETE: the changed files were replaced, but {rel} (removed "
                     f"from the skill) couldn't be deleted ({e}). Run `wikizim.py update-skill` "
                     f"again.\n{SANDBOX_NOTE}")
        d = (SKILL_DIR / rel).parent
        while d != SKILL_DIR and d.is_dir() and not any(d.iterdir()):
            d.rmdir()   # a folder the removal left empty
            d = d.parent
    su.update(last_check=date.today().isoformat(), removed={})
    su.pop("skipped", None)
    try:
        save_state(s)
    except OSError:
        pass   # the files are updated either way; the next check just looks again
    if not (diff or unedited or edited):
        print("UP TO DATE: the installed skill already matches GitHub; nothing was changed.")
        return
    if diff:
        print(f"UPDATED in {SKILL_DIR}: {', '.join(diff)}.")
    if unedited:
        print(f"DELETED (removed from the skill): {', '.join(unedited)}.")
    if edited:
        print(f"KEPT: {', '.join(edited)}. These were removed from the skill, but the user had "
              "changed them, so they were left in place; tell the user, who can delete them.")
    if "SKILL.md" in diff:
        print("SKILL.md changed: read it again now and follow the new version from here on.")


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
                 "Windows x64, macOS 13+, Linux x86-64/arm64).\n" + SANDBOX_NOTE)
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
        if have_libzim() or venv_has_libzim():
            cov = covers_up_to(dest)
            print(f"covers releases up to: JE {cov}" if cov else "covers releases up to: unknown")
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

    def __init__(self, skip_classes=None):
        super().__init__(convert_charrefs=True)
        self.skip_classes = SKIP_CLASSES if skip_classes is None else skip_classes
        self.sections = [[1, "", "(lead)", []]]
        self.stack = []          # open tags; entries are (tag, skipping)
        self.skip_depth = 0
        self.in_content = False
        self.heading = None      # [level, id, [text]]
        self.pre = 0
        self.list_depth = 0
        self.rows = []           # open table rows (nested tables nest rows), each a cell list
        self.cols = []           # column reached in each open row
        self.spans = []          # per open table: {column: [rows left, cell, width]}
        self.footer = []
        self.in_footer = 0

    def out(self, s):
        if self.heading is not None:
            self.heading[2].append(s)
        elif self.rows and self.rows[-1]:
            self.rows[-1][-1].append(s)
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
        skipping = bool(tag in SKIP_TAGS or cls & self.skip_classes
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
            self.rows.append([])
            self.cols.append(0)
        elif tag in ("td", "th") and self.rows:
            self.fill_spans()
            cell, width = [], self.num(a.get("colspan"))
            self.rows[-1].append(cell)
            if self.num(a.get("rowspan")) > 1 and self.spans:
                self.spans[-1][self.cols[-1]] = [self.num(a.get("rowspan")) - 1, cell, width]
            self.cols[-1] += width
        elif tag == "table":
            if self.rows and self.rows[-1]:
                # a table inside a cell: print what the outer row has so far, then the inner
                # rows (indented) as their own lines, instead of losing the outer row
                self.emit_row(self.rows[-1], len(self.rows) - 1)
                self.rows[-1] = []
            self.spans.append({})
            self.nl()
        elif tag in BLOCK:
            self.nl()

    @staticmethod
    def num(v):
        try:
            return max(int(v), 1)
        except (TypeError, ValueError):
            return 1

    def fill_spans(self, trailing=False):
        """Repeat cells from rows above that span down into this row (rowspan), so every
        row carries its own version/group label instead of leaving it to the reader."""
        spans = self.spans[-1] if self.spans else {}
        while spans:
            col = self.cols[-1]
            if col not in spans:
                later = [c for c in spans if c > col]
                if not trailing or not later:
                    return
                col = self.cols[-1] = min(later)
            left, cell, width = spans[col]
            self.rows[-1].append(cell)
            self.cols[-1] += width
            if left > 1:
                spans[col][0] = left - 1
            else:
                del spans[col]

    def emit_row(self, cells, depth):
        row = [re.sub(r"\s+", " ", "".join(c)).strip() for c in cells]
        if any(row):
            self.sections[-1][3].append("\n" + "  " * depth + "| " + " | ".join(row) + " |")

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
        elif tag == "tr" and self.rows:
            self.fill_spans(trailing=True)
            self.cols.pop()
            self.emit_row(self.rows.pop(), len(self.rows))
        elif tag == "table":
            if self.spans:
                self.spans.pop()
            self.nl()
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
    text = re.sub(r"\n[ \t]+(?=[^ \t|-])", "\n", text)   # keep list and nested-row indents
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


PIECE = 8000   # characters per piece: fits every harness tested (Antigravity shows ~10 KB)


def emit(text, offset=0):
    """Print text[offset:] in a piece of up to PIECE characters with a note on how to
    continue. The cut goes at the last line break, so no table row is split; a piece that is
    all one line is cut at its last space (no word split), and only a line with no spaces at
    all is cut at exactly PIECE. The note says when a line carries on into the next piece."""
    part, midline = text[offset:offset + PIECE], False
    if offset + PIECE < len(text):
        nl = part.rfind("\n")
        if nl >= 0:
            part = part[:nl + 1]
        else:
            midline = True
            sp = part.rfind(" ")
            if sp > 0:
                part = part[:sp + 1]
    print(part.rstrip("\n"))
    end = offset + len(part)
    if end < len(text):
        carry = " This piece ends mid-line; the line carries on there." if midline else ""
        print(f"\n[piece of {len(part)} chars, {len(text) - end} more to go; continue with "
              f"--offset {end}.{carry}]")


def find_section(secs, key):
    """Section index from a number or a heading/anchor name; exits when there's none."""
    if key.isdigit():
        idx = int(key)
        if not 0 < idx < len(secs):
            sys.exit(f"no section {idx}; run 'page' for the list")
        return idx
    k = key.lower().replace("_", " ")
    hits = [n for n, s in enumerate(secs[1:], 1)
            if s[2].lower() == k or s[1].lower().replace("_", " ") == k]
    if not hits:
        sys.exit(f"no section {key!r}; run 'page' for the list")
    return hits[0]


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


def read(cmd, args, zim, offset=0):
    rerun_in_venv()
    if zim is None:
        snaps = local_snapshots()
        if not snaps:
            sys.exit(f"NO SNAPSHOT in {wiki_dir()}: run `wikizim.py status`.\n{SANDBOX_NOTE}")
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
        idx = find_section(secs, args[1]) if cmd == "section" else None
        print(w.header(e, chain, prov))
        if cmd == "full":
            emit(render(secs), offset)
        elif cmd == "page":
            print(secs[0][3][:3000])
            print("\nSections:")
            for n, (l, hid, t, body) in enumerate(secs[1:], 1):
                print(f"  {n:>3}. {'  ' * (l - 2)}{t}  [{len(body)} chars]")
        else:
            emit(render(section_slice(secs, idx)), offset)
    elif cmd == "redirect":
        e, chain = w.resolve(args[0])
        if e is None:
            sys.exit(f"NOT IN SNAPSHOT: {args[0]!r} (try suggest / search, then the live wiki)")
        if chain:
            print(" -> ".join([args[0]] + [c.replace("_", " ") for c in chain]))
        else:
            print(f"{e.title} is not a redirect.")
    elif cmd == "categories":
        e, chain, _, prov = w.parse(args[0])
        print(w.header(e, chain, prov))
        html = bytes(e.get_item().content).decode("utf-8", "replace")
        box = html.split('id="mw-normal-catlinks"', 1)[-1].split("</div>", 1)[0]
        for t in re.findall(r'<a [^>]*title="(Category:[^"]+)"', box):
            print(" ", unescape(t))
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
            sys.exit(f"NO CATEGORY CALLED {name[9:]!r} IN THE SNAPSHOT. Category names are often "
                     f"plural; find the exact name with `suggest \"{name}\"`.")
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


READ_NEED = {"info": 0, "page": 1, "full": 1, "section": 2, "search": 1, "suggest": 1,
             "category": 1, "categories": 1, "redirect": 1}


def main(argv):
    zim, rest, flags, it = None, [], set(), iter(argv[1:])
    offset = 0
    for a in it:
        if a == "--zim":
            zim = next(it, None)
        elif a == "--offset":
            v = next(it, "")
            if not v.isdigit():
                sys.exit("--offset needs a number")
            offset = int(v)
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
            sys.exit(f"DOWNLOAD FAILED: {e}\n{SANDBOX_NOTE}")
    elif cmd == "decline":
        w["declined"] = date.today().isoformat()
        save_state(s)
        print("OK: won't offer the offline wiki again (undo with `wikizim.py undecline`).")
    elif cmd == "undecline":
        w.pop("declined", None)
        save_state(s)
        print("OK: run `wikizim.py status` to see what to set up.")
    elif cmd == "decline-python":
        s["python"]["declined"] = date.today().isoformat()
        save_state(s)
        print("OK: won't ask about installing Python again (undo with "
              "`wikizim.py undecline-python`). If Python 3.11+ turns up later, the tools just work.")
    elif cmd == "undecline-python":
        s["python"].pop("declined", None)
        save_state(s)
        print("OK: run `wikizim.py status` again.")
    elif cmd == "skip-update":
        w["skipped"] = w.get("latest_available")
        save_state(s)
        print(f"OK: won't offer {w['skipped']} again; a later snapshot will still be offered.")
    elif cmd == "update-skill":
        try:
            cmd_update_skill()
        except OSError as e:
            if isinstance(e, urllib.error.HTTPError) and e.code in (403, 429):
                sys.exit(f"UPDATE FAILED: GitHub refused (HTTP {e.code}), probably its hourly "
                         "limit for requests without an account. Nothing was changed; try again "
                         "in an hour.")
            if not isinstance(e, urllib.error.URLError) and access_denied(e):
                sys.exit(f"SKILL FOLDER BLOCKED: couldn't write in {SKILL_DIR} ({e}). Nothing "
                         f"was changed.\n{SANDBOX_NOTE}")
            sys.exit(f"UPDATE FAILED: {e}. Nothing was changed.\n{SANDBOX_NOTE}")
        except (RuntimeError, ValueError, KeyError) as e:
            sys.exit(f"UPDATE FAILED: {e}. Nothing was changed.")
    elif cmd == "skip-skill-update":
        su = s["skill_updates"]
        su["skipped"] = su.get("remote")
        save_state(s)
        print("OK: won't offer this version of the skill again; a later one will still be offered.")
    elif cmd == "decline-skill-updates":
        s["skill_updates"]["declined"] = date.today().isoformat()
        save_state(s)
        print("OK: won't check for updates to this skill again (undo with "
              "`wikizim.py undecline-skill-updates`).")
    elif cmd == "undecline-skill-updates":
        s["skill_updates"].pop("declined", None)
        save_state(s)
        print("OK: run `wikizim.py status` to check for an update now.")
    elif cmd in READ_NEED:
        if len(args) < READ_NEED[cmd]:
            sys.exit(__doc__)
        read(cmd, args, zim, offset)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except OSError as e:
        if not access_denied(e):
            raise
        sys.exit(f"DATA FOLDER BLOCKED: couldn't read or save in {data_dir()} ({e}). Nothing was "
                 f"saved.\n{SANDBOX_NOTE}")
