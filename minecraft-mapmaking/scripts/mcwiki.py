#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Live Minecraft Wiki reader: the wiki's own MediaWiki API (https://minecraft.wiki/api.php).

Pages come from the API's parse action, which returns the HTML the wiki renders itself, so
everything built by templates and Lua (tables, folder trees, version histories, command
syntax) comes through intact. The text format and the commands are the same as the offline
reader, wikizim.py, so the same workflow works on either: `page` first, then `section`.
Needs Python 3.11+ and nothing else; it stores nothing.

Same commands as wikizim.py:
  mcwiki.py page     TITLE [--at DATE]     lead + numbered section list
  mcwiki.py section  TITLE N|HEADING [--at DATE]
                                           one section, with its subsections
  mcwiki.py full     TITLE [--at DATE]     whole page as text
  mcwiki.py search   QUERY [N] [--ns LIST] full-text search (default 20 hits, articles only;
                                           --ns 0,4,12 adds project and help pages)
  mcwiki.py suggest  QUERY [N]             title search (like a search box)
  mcwiki.py category NAME                  pages + subcategories in a category (exact
                                           name; `suggest "Category:Data pack"` finds it)
  mcwiki.py categories TITLE               the categories a page is in
  mcwiki.py redirect TITLE                 where a title leads

Live only (a snapshot can't do these):
  --at YYYY-MM-DD    on page/section/full: the page as it was on that date. Old revisions
                     are drawn with today's templates, so template-built parts can show
                     errors; prose and syntax usually survive. Titles change over time too.
  mcwiki.py changes TITLE SINCE
                     what changed on a page since SINCE: a revision number (the "rev N"
                     in an offline result) or a date. Shows the edit summaries, then the
                     changed lines of the page source: "- old", "+ new", with [-removed-]
                     and {+added+} marking the exact words. Source, not the drawn page, so
                     use it to find what changed, then read that section.
  search operators   insource:"text" (the page source contains it), intitle:word,
                     incategory:Name, "exact phrase", -word

Long output comes in pieces of up to 8000 characters, cut at line breaks, with a note
giving the --offset to continue from.
"""
import sys

if sys.version_info < (3, 11):
    sys.exit("PYTHON TOO OLD: mcwiki.py needs Python 3.11 or newer (python.org). Until then, "
             "use a Minecraft Wiki MCP if one is installed, otherwise a web fetch.")

import gzip
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wikizim import (SANDBOX_NOTE, SKIP_CLASSES, Extract, clean, emit,  # noqa: E402
                     find_section, render, section_slice)

API = "https://minecraft.wiki/api.php"
UA = ("minecraft-mapmaking-ai (LLM agent skill; mcwiki.py; "
      "+https://github.com/Logical-Cyclops/minecraft-mapmaking-ai)")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
RETRY_HTTP = {429, 500, 502, 503, 504}   # busy or briefly broken: worth another try
UNREACHABLE_ADVICE = (
    "Tell the user the live wiki can't be reached and ask which they'd like: read pages with "
    "a web fetch for the rest of this session (fetched pages can come back summarized), wait "
    "and try the live wiki again when they say so, or, if the offline wiki is installed, "
    "carry on with it alone and say which details couldn't be confirmed for their version.")


def is_date(s):
    try:
        return bool(DATE_RE.fullmatch(s)) and bool(date.fromisoformat(s))
    except ValueError:
        return False


class Unreachable(Exception):
    pass


class NoConnection(Unreachable):
    """Never got through to the wiki: an outage, or a sandbox without network access."""


class ApiError(Exception):
    pass


# --- talking to the API --------------------------------------------------------------

def api(**params):
    params.update(format="json", formatversion="2")
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
            data = json.loads(body.decode("utf-8"))
            # opensearch (suggest) answers with a list; everything else with an object
            if not isinstance(data, (dict, list)):
                raise ValueError("not a JSON object or list")
            break
        except urllib.error.HTTPError as e:
            if e.code in RETRY_HTTP and attempt < 2:
                wait = (e.headers or {}).get("Retry-After", "")
                time.sleep(min(int(wait), 30) if wait.isdigit() else 5)
                continue
            if e.code == 403:
                raise Unreachable("the wiki refused the request (HTTP 403), possibly a block")
            raise Unreachable(f"HTTP {e.code} from minecraft.wiki")
        except (UnicodeDecodeError, ValueError, EOFError, zlib.error, gzip.BadGzipFile):
            # an HTML maintenance/block page, or garbled data, instead of the API's JSON
            if attempt < 2:
                time.sleep(2)
                continue
            raise Unreachable("the wiki sent an unexpected response instead of data, possibly "
                              "a maintenance or block page")
        except (urllib.error.URLError, OSError) as e:
            if attempt < 2:
                time.sleep(2)
                continue
            raise NoConnection(str(getattr(e, "reason", e)) or type(e).__name__)
    if isinstance(data, dict) and "error" in data:
        raise ApiError(f"{data['error'].get('code')}: {data['error'].get('info')}")
    return data


def revision(title, at=None):
    """Resolve redirects and pick a revision: the latest, or the last one on or before `at`.

    Returns (title, redirect chain, revid, timestamp); revid is None when the page didn't
    exist yet at `at`. Exits when there is no such page.
    """
    p = dict(action="query", titles=title, redirects="1", prop="revisions",
             rvprop="ids|timestamp")
    if at:
        p.update(rvlimit="1", rvdir="older", rvstart=at + "T23:59:59Z")
    q = api(**p)["query"]
    chain = [r["to"] for r in q.get("redirects", [])]
    page = q["pages"][0]
    if page.get("missing") or page.get("invalid"):
        sys.exit(f"NO SUCH PAGE: {title!r} isn't on the wiki. Try `suggest` or `search`.")
    revs = page.get("revisions") or [{}]
    return page["title"], chain, revs[0].get("revid"), revs[0].get("timestamp")


def load(title, at=None):
    """-> (title, chain, sections, header) for page/section/full."""
    name, chain, revid, ts = revision(title, at)
    if revid is None:
        sys.exit(f"NO REVISION OF {name!r} ON OR BEFORE {at}: the page didn't exist yet. "
                 "Pages get split and renamed over time; it may have been part of a broader "
                 "page then (Commands/execute was a section of Commands). Try `search`.")
    html = api(action="parse", oldid=revid, prop="text", disableeditsection="1",
               disabletoc="1")["parse"]["text"]
    # Template pages are often a navbox, so keep navboxes there; elsewhere they're clutter.
    skip = SKIP_CLASSES - {"navbox"} if name.startswith("Template:") else SKIP_CLASSES
    x = Extract(skip_classes=skip)
    x.feed(f'<div id="mw-content-text">{html}</div>')
    x.close()
    secs = [(lv, i, t, clean("".join(b))) for lv, i, t, b in x.sections]
    via = f"  (redirected -> {' -> '.join(chain)})" if chain else ""
    when = (f"live wiki as of {at} | revision from {ts[:10]} | rev {revid} | old revision, "
            "drawn with today's templates" if at else
            f"live wiki | page last edited {ts[:10]} | rev {revid}")
    return name, chain, secs, f"# {name}{via}\n[{when}]\n"


def strip_tags(s):
    return unescape(re.sub(r"<[^>]+>", "", s or ""))


# --- changes: a revision diff as text ------------------------------------------------

class Diff(HTMLParser):
    """MediaWiki's diff table -> '@@ Line N @@', '- old', '+ new', '  context' lines."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.cell, self.kind, self.row = [], None, None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "tr":
            self.row = []
        elif tag == "td":
            kind = next((k for k in ("lineno", "deletedline", "addedline", "context")
                         if "diff-" + k in cls), None)
            self.kind, self.cell = kind, ([] if kind else None)
        elif self.cell is not None and tag == "del":
            self.cell.append("[-")
        elif self.cell is not None and tag == "ins":
            self.cell.append("{+")

    def handle_endtag(self, tag):
        if self.cell is not None and tag == "del":
            self.cell.append("-]")
        elif self.cell is not None and tag == "ins":
            self.cell.append("+}")
        elif tag == "td" and self.cell is not None:
            self.row.append((self.kind, "".join(self.cell)))
            self.cell = None
        elif tag == "tr":
            kinds = [k for k, _ in self.row]
            if "lineno" in kinds:
                self.lines.append(f"\n@@ {self.row[0][1].strip()} @@")
            else:
                for k, text in self.row:
                    if k == "deletedline":
                        self.lines.append("- " + text)
                    elif k == "addedline":
                        self.lines.append("+ " + text)
                if kinds and all(k == "context" for k in kinds):
                    self.lines.append("  " + self.row[0][1])

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def changes(title, since, offset):
    name, chain, latest, latest_ts = revision(title)
    if since.isdigit():
        fromrev = int(since)
    elif is_date(since):
        fromrev = revision(name, since)[2]
        if fromrev is None:
            sys.exit(f"{name!r} didn't exist on {since}; read the current page instead.")
    else:
        sys.exit("SINCE must be a revision number or a date (YYYY-MM-DD).")
    via = f"  (redirected -> {' -> '.join(chain)})" if chain else ""
    print(f"# {name}{via}\n[live wiki | changes from rev {fromrev} to rev {latest} "
          f"({latest_ts[:10]})]\n")
    if fromrev == latest:
        print("No changes: that is the current revision.")
        return
    edits = api(action="query", prop="revisions", titles=name, rvprop="ids|timestamp|comment",
                rvlimit="50", rvstartid=latest, rvendid=fromrev)["query"]["pages"][0]
    edits = [r for r in edits.get("revisions", []) if r["revid"] != fromrev]
    print(f"Edits since rev {fromrev} ({len(edits)}{'+' if len(edits) == 50 else ''}), "
          "newest first:")
    for r in edits:
        print(f"  {r['timestamp'][:10]}  rev {r['revid']}  {r.get('comment') or '(no summary)'}")
    try:
        body = api(action="compare", fromrev=fromrev, torev=latest,
                   prop="diff")["compare"].get("body", "")
    except ApiError as e:
        sys.exit(f"COULDN'T COMPARE: {e}")
    d = Diff()
    d.feed(body)
    d.close()
    print("\nChanged lines of the page source:")
    emit("\n".join(d.lines).strip() or "(no text changes)", offset)


# --- commands ------------------------------------------------------------------------

def run(cmd, args, opts):
    at, offset = opts["at"], opts["offset"]
    if at and cmd not in ("page", "section", "full"):
        sys.exit("--at works with page, section and full.")
    if at and not is_date(at):
        sys.exit("--at needs a date: YYYY-MM-DD.")
    if cmd in ("page", "section", "full"):
        name, chain, secs, header = load(args[0], at)
        idx = find_section(secs, args[1]) if cmd == "section" else None
        print(header)
        if cmd == "full":
            emit(render(secs), offset)
        elif cmd == "page":
            print(secs[0][3][:3000])
            print("\nSections:")
            for n, (lv, _, t, body) in enumerate(secs[1:], 1):
                print(f"  {n:>3}. {'  ' * (lv - 2)}{t}  [{len(body)} chars]")
        else:
            emit(render(section_slice(secs, idx)), offset)
    elif cmd == "search":
        n = args[1] if len(args) > 1 else "20"
        q = api(action="query", list="search", srsearch=args[0], srlimit=n,
                srnamespace=opts["ns"].replace(",", "|"), srprop="snippet")["query"]
        print(q.get("searchinfo", {}).get("totalhits", "?"), "matches")
        for r in q["search"]:
            snip = re.sub(r"\s+", " ", strip_tags(r.get("snippet"))).strip()
            print(f"  {r['title']}" + (f"  — {snip}" if snip else ""))
    elif cmd == "suggest":
        n = args[1] if len(args) > 1 else "20"
        titles = api(action="opensearch", search=args[0], limit=n, namespace="0")[1]
        for t in titles:
            print(" ", t)
        if not titles:
            print(f"No titles start with '{args[0]}'. Try `search` to look inside pages.")
    elif cmd == "category":
        name = args[0] if args[0].lower().startswith("category:") else "Category:" + args[0]
        members, cont = [], {}
        while True:
            r = api(action="query", list="categorymembers", cmtitle=name, cmlimit="max",
                    cmprop="title|type", **cont)
            members += r["query"]["categorymembers"]
            if "continue" not in r:
                break
            cont = {"cmcontinue": r["continue"]["cmcontinue"]}
        if not members:
            sys.exit(f"NO CATEGORY CALLED {name[9:]!r} (or it's empty). Category names are often "
                     f"plural; find the exact name with `suggest \"{name}\"`.")
        members.sort(key=lambda m: (m["type"] != "subcat", m["title"]))
        for m in members:
            print(" ", m["title"])
        print(f"({len(members)} members)")
    elif cmd == "categories":
        q = api(action="query", titles=args[0], redirects="1", prop="categories",
                clshow="!hidden", cllimit="max")["query"]
        page = q["pages"][0]
        if page.get("missing"):
            sys.exit(f"NO SUCH PAGE: {args[0]!r}")
        print(f"# {page['title']}")
        for c in page.get("categories", []):
            print(" ", c["title"])
    elif cmd == "redirect":
        q = api(action="query", titles=args[0], redirects="1")["query"]
        page = q["pages"][0]
        if page.get("missing") or page.get("invalid"):
            sys.exit(f"NO SUCH PAGE: {args[0]!r}")
        hops = q.get("redirects", [])
        if hops:
            for h in hops:
                frag = f"#{h['tofragment']}" if h.get("tofragment") else ""
                print(f"{h['from']} -> {h['to']}{frag}")
        else:
            print(f"{page['title']} is not a redirect.")
    elif cmd == "changes":
        changes(args[0], args[1], offset)


NEED = {"page": 1, "full": 1, "section": 2, "search": 1, "suggest": 1, "category": 1,
        "categories": 1, "redirect": 1, "changes": 2}


def main(argv):
    opts = {"at": None, "offset": 0, "ns": "0"}
    rest, it = [], iter(argv[1:])
    for a in it:
        if a in ("--at", "--offset", "--ns"):
            v = next(it, None)
            if v is None:
                sys.exit(f"{a} needs a value")
            key = a[2:].replace("-", "_")
            if key == "offset" and not v.isdigit():
                sys.exit("--offset needs a number")
            opts[key] = int(v) if key == "offset" else v
        elif a.startswith("--"):
            sys.exit(f"unknown option {a}\n\n{__doc__}")
        else:
            rest.append(a)
    if not rest or rest[0] not in NEED or len(rest) - 1 < NEED[rest[0]]:
        sys.exit(__doc__)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        run(rest[0], rest[1:], opts)
    except NoConnection as e:
        sys.exit(f"LIVE WIKI UNREACHABLE ({e}).\n{SANDBOX_NOTE}\nIf it's real: "
                 f"{UNREACHABLE_ADVICE[0].lower()}{UNREACHABLE_ADVICE[1:]}")
    except Unreachable as e:
        sys.exit(f"LIVE WIKI UNREACHABLE ({e}). {UNREACHABLE_ADVICE}")
    except (KeyError, IndexError, TypeError) as e:
        sys.exit(f"LIVE WIKI UNREACHABLE (the wiki's reply was missing expected data: "
                 f"{type(e).__name__} {e}). {UNREACHABLE_ADVICE}")
    except ApiError as e:
        sys.exit(f"WIKI API ERROR: {e}. The wiki answered, so the connection is fine: the "
                 "title or revision is the problem. Check the title with `suggest`.")


if __name__ == "__main__":
    main(sys.argv)
