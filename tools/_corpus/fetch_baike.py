"""Fetch place articles from 快懂百科 (baike.com) into _corpus/wiki2/.

Wikipedia is blocked from this network, so this is the fallback source for the
places whose Wikipedia extract never landed. 快懂百科 is user-editable, so it is
**S2 at best** — content resting on it stays 草稿, never 已核实. Prefer the S1
registers (anhui_nhi_by_county.json, anhui_ich_by_county.json) for facts they cover.

Skips anything already cached, so it is safe to re-run.

Usage: python fetch_baike.py <adcode-prefix>
"""
from __future__ import annotations

import html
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
OUT = HERE / "_corpus" / "wiki2"

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"}
SEARCH = "https://www.baike.com/search?keyword="
PAGE = "https://www.baike.com/wiki/"


def get(url: str, tries: int = 3) -> str:
    for i in range(tries):
        try:
            return urllib.request.urlopen(
                urllib.request.Request(url, headers=UA), timeout=45).read().decode(
                "utf-8", "replace")
        except Exception as e:
            print(f"  retry {i} {type(e).__name__}", file=sys.stderr)
            time.sleep(2 * (i + 1))
    return ""


def text_of(html_src: str) -> str:
    """Article HTML -> plain text. Drops scripts/styles, collapses whitespace."""
    t = re.sub(r"<script.*?</script>", "", html_src, flags=re.S)
    t = re.sub(r"<style.*?</style>", "", t, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "\n", t))
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    return "\n".join(lines)


def fetch_article(name: str) -> str:
    """Try the direct title URL; fall back to the search result's first link."""
    u = PAGE + urllib.parse.quote(name)
    s = get(u)
    if not s:
        return ""
    body = text_of(s)
    # a wrong title lands on a generic page; the article carries the name itself
    if name in body[:4000] and len(body) > 1500:
        return body
    s2 = get(SEARCH + urllib.parse.quote(name))
    m = re.search(r'href="(/wikiid/\d+)"', s2)
    if not m:
        return ""
    s3 = get("https://www.baike.com" + m.group(1))
    body = text_of(s3)
    return body if name in body[:4000] and len(body) > 1500 else ""


def main() -> int:
    prefix = sys.argv[1] if len(sys.argv) > 1 else "34"
    OUT.mkdir(parents=True, exist_ok=True)
    wiki = HERE / "_corpus" / "wiki"

    todo = []
    for f in sorted(PLACES.glob(f"{prefix}*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        name = o["name"]
        if (OUT / f"{name}.txt").exists():
            continue
        # skip what Wikipedia already gave us — its text is preferable
        if (wiki / f"{name}.txt").exists():
            continue
        todo.append(name)

    print(f"待抓 {len(todo)} 个条目")
    ok = miss = 0
    for name in todo:
        body = fetch_article(name)
        if body:
            (OUT / f"{name}.txt").write_text(body, encoding="utf-8")
            ok += 1
            print(f"ok   {name} {len(body)}")
        else:
            miss += 1
            print(f"MISS {name}")
        time.sleep(1.0)
    print(f"\n完成：{ok} 个抓到，{miss} 个失败")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
