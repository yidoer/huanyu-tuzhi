"""Fetch the source corpus for a province (scratch helper).

Pulls, for every place entry under a given adcode prefix:
  - the Chinese Wikipedia plaintext extract of the place's own article
  - the wikitext of the province-level 全国重点文物保护单位 list
  - per-city 文物保护单位 list articles, when they exist
  - any extra URLs given on the command line

Output lands next to this script:
    _corpus/wiki/<name>.txt      Wikipedia plaintext
    _corpus/wiki/<title>.wiki    Wikipedia wikitext
    _corpus/web/<slug>.html      non-Wikipedia page

Usage: python fetch.py <adcode-prefix> [extra-url ...]
"""
from __future__ import annotations

import concurrent.futures
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

WIKI = "https://zh.wikipedia.org/w/api.php"
RAW = "https://zh.wikipedia.org/w/index.php"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer data collection; local repo project)"}


def get(url: str, tries: int = 4) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  retry {i} {type(e).__name__} {url[:90]}", file=sys.stderr)
            time.sleep(1.5 * (i + 1))
    return ""


def extract(title: str) -> str:
    """Plaintext of a Wikipedia article (empty string if the page does not exist)."""
    u = (WIKI + "?action=query&prop=extracts&explaintext=1&format=json&redirects=1&titles="
         + urllib.parse.quote(title))
    raw = get(u)
    if not raw:
        return ""
    try:
        d = json.loads(raw)
    except Exception:
        return ""
    for _, pg in d.get("query", {}).get("pages", {}).items():
        return pg.get("extract", "") or ""
    return ""


def wikitext(title: str) -> str:
    """Raw wikitext (keeps tables that `extracts` strips)."""
    return get(RAW + "?action=raw&title=" + urllib.parse.quote(title))


def slug(s: str) -> str:
    return re.sub(r"[^\w一-鿿.-]+", "_", s)[:80]


def main() -> int:
    prefix = sys.argv[1]
    extras = sys.argv[2:]

    wiki_dir = HERE / "_corpus" / "wiki"
    web_dir = HERE / "_corpus" / "web"
    wiki_dir.mkdir(parents=True, exist_ok=True)
    web_dir.mkdir(parents=True, exist_ok=True)

    names, cities = [], []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        names.append(o["name"])
        if o.get("level") == "city" and not o["adcode"].endswith("0000"):
            cities.append(o["name"])
    prov = {"41": "河南省", "42": "湖北省", "34": "安徽省"}.get(prefix[:2], "")

    jobs: list[tuple[str, str]] = []
    for n in names:
        jobs.append(("wiki", n))
    if prov:
        jobs.append(("wiki", prov))
        jobs.append(("wikitext", f"{prov}境内的全国重点文物保护单位列表"))
        jobs.append(("wikitext", f"{prov}文物保护单位"))
        for c in cities:
            jobs.append(("wikitext", f"{c}境内的{prov}文物保护单位列表"))
    for u in extras:
        jobs.append(("web", u))

    def run(job: tuple[str, str]) -> str:
        kind, arg = job
        if kind == "wiki":
            out = wiki_dir / f"{slug(arg)}.txt"
            if out.exists() and out.stat().st_size > 200:
                return f"skip {arg}"
            x = extract(arg)
            if x:
                out.write_text(x, encoding="utf-8")
                return f"ok   {arg} {len(x)}"
            return f"MISS {arg}"
        if kind == "wikitext":
            out = wiki_dir / f"{slug(arg)}.wiki"
            if out.exists() and out.stat().st_size > 200:
                return f"skip {arg}"
            x = wikitext(arg)
            if x and "does not exist" not in x[:400] and len(x) > 200:
                out.write_text(x, encoding="utf-8")
                return f"ok   {arg} {len(x)}"
            return f"MISS {arg}"
        out = web_dir / f"{slug(arg)}.html"
        if out.exists() and out.stat().st_size > 200:
            return f"skip {arg}"
        x = get(arg)
        if x:
            out.write_text(x, encoding="utf-8")
            return f"ok   {slug(arg)} {len(x)}"
        return f"MISS {arg}"

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        for r in ex.map(run, jobs):
            print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
