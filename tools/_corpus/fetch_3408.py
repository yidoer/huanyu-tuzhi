"""Scratch: fetch extra S1 pages for the 3408 (安庆市) enrichment.

Wikipedia is network-blocked in this environment, so this only pulls
government / ihchina pages. Output lands in _corpus/web3/.
"""
from __future__ import annotations

import concurrent.futures
import pathlib
import re
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web3"
UA = {"User-Agent": "Mozilla/5.0 (gazetteer data collection; local repo project)"}

URLS = {
    "aq_gk": "https://www.anqing.gov.cn/zjaq/aqgk/index.html",
    "aq_lsaq": "https://www.anqing.gov.cn/zjaq/lsaq1/index.html",
    "aq_hmzx": "https://www.anqing.gov.cn/zjaq/hmzx/index.html",
    "th_gk": "https://www.thx.gov.cn/zjth/thgk/index.html",
    "th_lswh_wbdw": "https://www.thx.gov.cn/zjth/lswh/wbdw/index.html",
    "th_ly": "https://www.thx.gov.cn/zjth/lyzy/index.html",
    "qs_gk": "https://www.qss.gov.cn/zjqs/qsgk/index.html",
    "qs_lsyg": "https://www.qss.gov.cn/zjqs/lsyg/index.html",
    "qs_ly": "https://www.qss.gov.cn/zjqs/lyqs/index.html",
    "ss_gk": "https://www.susong.gov.cn/zjss/ssgk/index.html",
    "yx_gk": "https://www.yuexi.gov.cn/mlyx/yxjj/index.html",
    "hn_gk": "https://www.ahhn.gov.cn/zjhn/hngk/index.html",
    "hn_lsyg": "https://www.ahhn.gov.cn/zjhn/lswh/index.html",
    "hn_fjms": "https://www.ahhn.gov.cn/zjhn/fjms/index.html",
    "wj_gk": "https://www.wangjiang.gov.cn/dmwj/xqgk/index.html",
    "tc_jj": "https://www.tongcheng.gov.cn/zjtc/tcgl/tcjj/index.html",
    "tc_mrmj": "https://www.tongcheng.gov.cn/zjtc/tcgl/mrmj/index.html",
}

EXTRA = sys.argv[1:]


def slug(s: str) -> str:
    return re.sub(r"[^\w一-鿿.-]+", "_", s)[:80]


def get(url: str, tries: int = 3) -> str:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
        except Exception as e:
            print(f"  retry {i} {type(e).__name__} {url[:80]}", file=sys.stderr)
            time.sleep(1.5 * (i + 1))
    return ""


def run(item: tuple[str, str]) -> str:
    name, url = item
    out = OUT / f"{name}.html"
    if out.exists() and out.stat().st_size > 500:
        return f"skip {name}"
    x = get(url)
    if not x:
        return f"MISS {name} {url}"
    out.write_text(x, encoding="utf-8")
    return f"ok   {name} {len(x)}"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = list(URLS.items()) + [(slug(u), u) for u in EXTRA]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for r in ex.map(run, jobs):
            print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
