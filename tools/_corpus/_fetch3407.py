"""Fetch extra S1 pages for 3407 (铜陵市) into _corpus/web3407/."""
from __future__ import annotations

import pathlib
import re
import sys
import urllib.request

UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer data collection; local repo project)"}
OUT = pathlib.Path(__file__).resolve().parent / "_corpus" / "web3407"
OUT.mkdir(parents=True, exist_ok=True)

URLS = {
    "wlj_home": "https://wlj.tl.gov.cn/",
    "wlj_lsyg": "https://wlj.tl.gov.cn/tlswhhlyj/c00046/pc/content/content_1686674959945752576.html",
    "wlj_lsrw": "https://wlj.tl.gov.cn/tlswhhlyj/c00047/pc/list.html",
    "wlj_tlwh": "https://wlj.tl.gov.cn/tlswhhlyj/c00048/pc/list.html",
    "wlj_tlfy": "https://wlj.tl.gov.cn/tlswhhlyj/c00049/pc/list.html",
    "mltd": "https://www.tl.gov.cn/tlsrmzf/mltd/pc/list.html",
    "tjj_home": "https://tjj.tl.gov.cn/",
}


def get(url: str) -> str:
    try:
        req = urllib.request.Request(url, headers=UA)
        return urllib.request.urlopen(req, timeout=45).read().decode("utf-8", "replace")
    except Exception as e:
        print(f"FAIL {type(e).__name__} {url}", file=sys.stderr)
        return ""


def main() -> int:
    for slug, url in URLS.items():
        raw = get(url)
        if not raw:
            continue
        (OUT / f"{slug}.html").write_text(raw, encoding="utf-8")
        print(f"OK {slug} {len(raw)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
