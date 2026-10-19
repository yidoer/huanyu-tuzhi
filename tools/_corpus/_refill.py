"""Keep retrying the Wikipedia corpus fetch until everything lands (scratch helper).

The first pass gets rate-limited partway through, so this loops with a long backoff
until the missing articles are present, then exits. Safe to run in the background:
it skips anything already cached and stops when nothing is left.

Usage: python _refill.py [prefix]
"""
from __future__ import annotations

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
WIKI = HERE / "_corpus" / "wiki"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer data collection; local repo project)"}
API = "https://zh.wikipedia.org/w/api.php"
RAW = "https://zh.wikipedia.org/w/index.php?action=raw&title="
CN = "一二三四五六七八"


def slug(s: str) -> str:
    return re.sub(r"[^\w一-鿿.-]+", "_", s)[:80]


def get(url: str) -> str:
    try:
        return urllib.request.urlopen(
            urllib.request.Request(url, headers=UA), timeout=60).read().decode("utf-8", "replace")
    except Exception:
        return ""


def extract(title: str) -> str:
    u = (API + "?action=query&prop=extracts&explaintext=1&format=json&redirects=1&titles="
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
    return get(RAW + urllib.parse.quote(title))


def pending(prefix: str) -> list[tuple[str, str]]:
    """[(kind, title)] still missing."""
    jobs: list[tuple[str, str]] = []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        out = WIKI / f"{slug(o['name'])}.txt"
        if not (out.exists() and out.stat().st_size > 200):
            jobs.append(("wiki", o["name"]))
    prov = {"41": "河南省", "42": "湖北省", "34": "安徽省"}.get(prefix[:2], "")
    if prov:
        for t in (f"{prov}境内的全国重点文物保护单位列表", f"{prov}文物保护单位"):
            if not (WIKI / f"{slug(t)}.wiki").exists():
                jobs.append(("wikitext", t))
        # per-batch national lists (carry the batch number the province list lacks)
        for c in CN[:8]:
            t = f"第{c}批全国重点文物保护单位"
            if not (WIKI / f"{slug(t)}.wiki").exists():
                jobs.append(("wikitext", t))
    return jobs


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "34"
    WIKI.mkdir(parents=True, exist_ok=True)
    for rnd in range(1, 61):
        jobs = pending(prefix)
        if not jobs:
            print(f"[round {rnd}] nothing pending — done", flush=True)
            return 0
        print(f"[round {rnd}] {len(jobs)} pending", flush=True)
        ok = 0
        for kind, title in jobs:
            if kind == "wiki":
                x = extract(title)
                if x:
                    (WIKI / f"{slug(title)}.txt").write_text(x, encoding="utf-8")
                    ok += 1
            else:
                x = wikitext(title)
                if x and "does not exist" not in x[:400] and len(x) > 200:
                    (WIKI / f"{slug(title)}.wiki").write_text(x, encoding="utf-8")
                    ok += 1
            time.sleep(0.8)
        print(f"[round {rnd}] got {ok}", flush=True)
        if ok == 0:
            time.sleep(60)
    print("gave up after 60 rounds", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
