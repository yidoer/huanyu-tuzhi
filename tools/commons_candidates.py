"""commons_candidates.py — 为某条目查找可用的维基共享资源候选图。

按条目 center 做地理检索，并按 sights 名称做文本检索，汇总候选图片，
过滤出**自由授权**（CC0 / 公有领域 / CC BY / CC BY-SA / GFDL）且尺寸足够者，
输出 JSON 供人工/agent 挑选。**本脚本只给候选，不写入任何文件。**

用法：
    uv run python commons_candidates.py --adcode 410185
    uv run python commons_candidates.py --adcode 410185 --radius 20000 --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer; contact yidoer4@gmail.com) python-urllib/3"}

FREE_RE = re.compile(r"^(CC0|CC[- ]BY|CC[- ]BY-SA|Public domain|GFDL|PD)", re.I)
# 明显与「该县风景/名胜」无关的标题关键词
REJECT_TITLE = re.compile(r"\b(ISS|Earth|map|flag|logo|coat of arms|locator|diagram|chart)\b", re.I)
# 文档类（古籍扫描/公报），不是实物照片
REJECT_EXT = re.compile(r"\.(pdf|djvu|svg|tif|tiff|ogv|webm)$", re.I)
TAG_RE = re.compile(r"<[^>]+>")


def api(params: dict, tries: int = 5) -> dict:
    """调用 Commons API。带重试：该站在本机偶发 SSL UNEXPECTED_EOF
    （与 zh.wikipedia.org 同类的网络中断），一次失败就让整批抓取丢掉一个条目，
    故退避重试；真正持续不可达时才抛出。"""
    q = {"action": "query", "format": "json", "formatversion": "2"}
    q.update(params)
    url = API + "?" + urllib.parse.urlencode(q)
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 + 2 * i)
    raise RuntimeError(f"Commons API 连续 {tries} 次失败: {last}")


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
            "width": info.get("width"),
            "height": info.get("height"),
            "license": lic,
            "artist": clean((em.get("Artist") or {}).get("value", "")),
            "desc": clean((em.get("ImageDescription") or {}).get("value", ""))[:200],
        })
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="查找条目可用的共享资源候选图")
    ap.add_argument("--adcode", required=True)
    ap.add_argument("--radius", type=int, default=15000)
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    args = ap.parse_args()

    f = PLACES / f"{args.adcode}.json"
    if not f.exists():
        print(f"找不到 {f}", file=sys.stderr)
        return 1
    o = json.loads(f.read_text(encoding="utf-8"))
    center = o.get("center") or []
    sights = [s.get("name") for s in (o.get("sights") or []) if s.get("name")]

    found: dict[str, dict] = {}

    if len(center) == 2:
        lat, lon = center[1], center[0]
        try:
            d = api({
                "generator": "geosearch",
                "ggscoord": f"{lat}|{lon}",
                "ggsradius": str(args.radius),
                "ggslimit": str(args.limit),
                "ggsnamespace": "6",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|size",
            })
            for c in collect(d.get("query", {}).get("pages", [])):
                found[c["title"]] = c
        except Exception as e:
            print(f"  geosearch 失败: {e}", file=sys.stderr)

    for name in sights[:6]:
        try:
            d = api({
                "generator": "search",
                "gsrsearch": name,
                "gsrnamespace": "6",
                "gsrlimit": "10",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|size",
            })
            for c in collect(d.get("query", {}).get("pages", [])):
                found.setdefault(c["title"], c)
        except Exception:
            pass

    cands = list(found.values())
    if args.json:
        print(json.dumps({"adcode": args.adcode, "name": o.get("name"), "candidates": cands},
                         ensure_ascii=False, indent=2))
    else:
        print(f"{o.get('name')} ({args.adcode}) — {len(cands)} 个候选")
        for c in cands:
            print(f"  [{c['license']}] {c['title']}  ({c['width']}×{c['height']})  {c['artist']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
