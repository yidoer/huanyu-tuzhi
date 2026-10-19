"""_img_candidates.py — 批量为某前缀的条目抓维基共享资源候选图，供 agent 挑选。

只做机械收集：按条目 center 地理检索 + 按 sights 名称文本检索，过滤自由授权
与尺寸，汇总成一个 JSON。**本脚本不写入任何 data/places 文件。**

用法：
    uv run python -I _img_candidates.py 32        # 江苏全省 → _img_cand_32.json
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"
HERE = pathlib.Path(__file__).resolve().parent

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer; contact yidoer4@gmail.com) python-urllib/3"}

FREE_RE = re.compile(r"^(CC0|CC[- ]BY|CC[- ]BY-SA|Public domain|GFDL|PD)", re.I)
REJECT_TITLE = re.compile(
    r"\b(ISS|Earth|map|flag|logo|coat of arms|locator|diagram|chart|seal|emblem)\b", re.I)
REJECT_EXT = re.compile(r"\.(pdf|djvu|svg|tif|tiff|ogv|webm)$", re.I)
TAG_RE = re.compile(r"<[^>]+>")


def api(params: dict, tries: int = 3) -> dict:
    q = {"action": "query", "format": "json", "formatversion": "2"}
    q.update(params)
    url = API + "?" + urllib.parse.urlencode(q)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1:
                raise
            time.sleep(1.5 * (i + 1))
    return {}


def clean(html: str) -> str:
    return TAG_RE.sub("", html or "").strip()


def collect(pages: list[dict]) -> list[dict]:
    out = []
    for p in pages or []:
        info = (p.get("imageinfo") or [{}])[0]
        em = info.get("extmetadata") or {}
        lic = (em.get("LicenseShortName") or {}).get("value", "")
        if not FREE_RE.match(lic or ""):
            continue
        title = p.get("title", "")
        if REJECT_TITLE.search(title) or REJECT_EXT.search(title):
            continue
        if (info.get("width") or 0) < 800:
            continue
        out.append({
            "title": title,
            "url": info.get("url"),
            "page": info.get("descriptionurl"),
            "w": info.get("width"), "h": info.get("height"),
            "license": lic,
            "artist": clean((em.get("Artist") or {}).get("value", ""))[:80],
            "desc": clean((em.get("ImageDescription") or {}).get("value", ""))[:160],
        })
    return out


def for_entry(o: dict) -> list[dict]:
    found: dict[str, dict] = {}
    center = o.get("center") or []
    if len(center) == 2:
        try:
            d = api({"generator": "geosearch",
                     "ggscoord": f"{center[1]}|{center[0]}",
                     "ggsradius": "15000", "ggslimit": "30", "ggsnamespace": "6",
                     "prop": "imageinfo", "iiprop": "url|extmetadata|size"})
            for c in collect(d.get("query", {}).get("pages", [])):
                found[c["title"]] = c
        except Exception:
            pass
        time.sleep(0.25)
    # 有世界遗产/国保的，优先按名胜名检索
    names = [s.get("name") for s in (o.get("sights") or []) if s.get("name")][:4]
    for name in names:
        try:
            d = api({"generator": "search", "gsrsearch": name, "gsrnamespace": "6",
                     "gsrlimit": "8", "prop": "imageinfo",
                     "iiprop": "url|extmetadata|size"})
            for c in collect(d.get("query", {}).get("pages", [])):
                found.setdefault(c["title"], c)
        except Exception:
            pass
        time.sleep(0.25)
    return list(found.values())


def main() -> int:
    prefix = sys.argv[1]
    files = sorted(PLACES.glob(f"{prefix}*.json"))
    out = {}
    for i, f in enumerate(files, 1):
        o = json.loads(f.read_text(encoding="utf-8"))
        ad = o["adcode"]
        cands = for_entry(o)
        out[ad] = {"name": o["name"], "center": o.get("center"),
                   "sights": [s.get("name") for s in (o.get("sights") or [])][:8],
                   "candidates": cands}
        print(f"[{i}/{len(files)}] {ad} {o['name']} → {len(cands)}", flush=True)
    dst = HERE / f"_img_cand_{prefix}.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("written", dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
