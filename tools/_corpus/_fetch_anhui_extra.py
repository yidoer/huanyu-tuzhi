"""Fetch a few more 3416 (亳州) pages for gazetteer fields."""
from __future__ import annotations
import pathlib, re, sys, time, urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web_3416"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/120 Safari/537.36"}

PAGES = [
    ("bz_xingzhengquhua", "https://www.bozhou.gov.cn/News/show/104946.html"),
    ("bz_lishiyan'ge", "https://www.bozhou.gov.cn/News/show/104947.html"),
    ("bz_jingjifazhan", "https://www.bozhou.gov.cn/News/show/104948.html"),
    ("bz_wenhua", "https://www.bozhou.gov.cn/News/show/104949.html"),
    ("bz_shehuishiye", "https://www.bozhou.gov.cn/News/show/104950.html"),
    ("bz_dilihuanjing", "https://www.bozhou.gov.cn/News/show/104951.html"),
    ("bz_tongjigongbao", "https://www.bozhou.gov.cn/News/show/104952.html"),
    ("bz_about2", "https://www.bozhou.gov.cn/About/"),
]

def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, url in PAGES:
        dest = OUT / f"{name}.html"
        if dest.exists() and dest.stat().st_size > 2000:
            print("skip", name); continue
        try:
            req = urllib.request.Request(url, headers=UA)
            raw = urllib.request.urlopen(req, timeout=40).read()
        except Exception as e:
            print("ERR", name, type(e).__name__, str(e)[:70], flush=True); continue
        dest.write_bytes(raw)
        print("ok", name, len(raw), flush=True)
        time.sleep(0.6)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
