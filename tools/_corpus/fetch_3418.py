"""Fetch source pages for 3418 (宣城市) and its counties.

Output: tools/_corpus/_corpus/web_3418/<slug>.html
"""
from __future__ import annotations

import pathlib
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web_3418"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120 Safari/537.36"}

PAGES = [
    ("xc_about", "https://www.xuancheng.gov.cn/About/"),
    ("xc_xzqh", "https://www.xuancheng.gov.cn/Content/show/611325.html"),
    ("lx_about", "https://www.ahlx.gov.cn/About/"),
    ("jx_about", "https://www.jixi.gov.cn/About/"),
    ("ng_about", "https://www.ningguo.gov.cn/About/"),
    ("gd_about", "https://www.guangde.gov.cn/About/"),
    ("ah_nhi", "https://ct.ah.gov.cn/gzhd/wdzsk/8450772.html"),
]

EXTRA = [
    ("jxj_about", "https://www.ahjx.gov.cn/About/"),
    ("jxj2_about", "https://www.jingxian.gov.cn/About/"),
    ("jd_about", "https://www.ahjd.gov.cn/About/"),
    ("jd2_about", "https://www.jingde.gov.cn/About/"),
]


def fetch(u: str) -> bytes | None:
    try:
        req = urllib.request.Request(u, headers=UA)
        return urllib.request.urlopen(req, timeout=20).read()
    except Exception as exc:  # noqa: BLE001
        print("  ERR", u, type(exc).__name__, str(exc)[:80])
        return None


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for slug, url in PAGES + EXTRA:
        p = OUT / (slug + ".html")
        if p.exists() and p.stat().st_size > 500:
            print("skip", slug)
            continue
        data = fetch(url)
        if data:
            p.write_bytes(data)
            print("ok", slug, len(data))
        time.sleep(0.4)


if __name__ == "__main__":
    main()
