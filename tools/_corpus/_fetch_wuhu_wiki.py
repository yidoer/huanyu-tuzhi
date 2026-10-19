"""Fetch the missing Wuhu Wikipedia articles through the Wikimedia REST API.

zh.wikipedia.org is unreachable from this network, but api.wikimedia.org serves the
same content. Retries until every title lands. Scratch helper.
"""
from __future__ import annotations

import json
import pathlib
import time
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer data collection; local repo project)"}
API = "https://api.wikimedia.org/core/v1/wikipedia/zh/page/"

TITLES = ["芜湖市", "镜湖区", "鸠江区", "芜湖市镜湖区", "芜湖市鸠江区"]


def get(url: str, tries: int = 6) -> str:
    for i in range(tries):
        try:
            return urllib.request.urlopen(
                urllib.request.Request(url, headers=UA), timeout=45).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  retry {i} {type(e).__name__}", flush=True)
            time.sleep(3 * (i + 1))
    return ""


def main() -> int:
    WIKI.mkdir(parents=True, exist_ok=True)
    for t in TITLES:
        out = WIKI / f"{t}.txt"
        if out.exists() and out.stat().st_size > 200:
            print(f"skip {t}")
            continue
        raw = get(API + urllib.parse.quote(t.replace(" ", "_")))
        if not raw:
            print(f"MISS {t}")
            continue
        try:
            d = json.loads(raw)
        except Exception:
            print(f"BAD  {t}")
            continue
        src = d.get("source")
        if not src:
            print(f"MISS {t} (no source field)")
            continue
        out.write_text(src, encoding="utf-8")
        print(f"ok   {t} {len(src)}")
        time.sleep(1.5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
