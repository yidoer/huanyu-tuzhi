"""anhui_images.py — find & attach free-licensed Commons photos for Anhui entries.

Same approach as tools/commons_candidates.py (geosearch by centre + text search
per sight name) with retry/pacing so Commons' API rate-limit does not trip.

Selection is deliberately conservative — 宁可无图: an image is attached only when
the Commons file **title contains the full sight name** (parenthetical qualifier
and administrative suffix stripped, minimum 3 chars). That keeps precision high
(for example "芜湖广济寺塔20230125 02.jpg" -> 芜湖广济寺塔) and avoids the
cross-province false positives a bare 2-char core would produce ("镜湖" matching
松原镜湖公园). Files are de-duplicated globally, at most 3 per entry.

Reads data/places/34*.json. With --apply it writes the selected `images` into the
entries (src = Commons original URL; tools/fetch_images.py later downloads them
into assets/img/ and rewrites src to the in-site path). Without --apply it only
writes a review report to tools/_corpus/_index/anhui_image_candidates.json.

Usage: uv run --project tools python -I anhui_images.py [--adcode X] [--apply]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
PLACES = ROOT / "data" / "places"
INDEX = pathlib.Path(__file__).resolve().parent / "_index"

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (https://github.com/yidoer; local gazetteer "
                    "project) python-urllib/3"}
FREE_RE = re.compile(r"^(CC0|CC[- ]BY|CC[- ]BY-SA|Public domain|GFDL|PD)", re.I)
REJECT_TITLE = re.compile(r"\b(ISS|Earth|map|flag|logo|coat of arms|locator|diagram|"
                          r"chart)\b", re.I)
REJECT_EXT = re.compile(r"\.(pdf|djvu|svg|tif|tiff|ogv|webm)$", re.I)
TAG_RE = re.compile(r"<[^>]+>")
PHOTO_EXT = re.compile(r"\.(jpe?g|png|webp)$", re.I)
PAREN = re.compile(r"[（(].*?[)）]")
ADMIN = re.compile(r"[市縣县區区州盟旗镇鄉乡街道]$")
MAX_PER_ENTRY = 3


def api(params: dict, tries: int = 4) -> dict:
    q = {"action": "query", "format": "json", "formatversion": "2"}
    q.update(params)
    url = API + "?" + urllib.parse.urlencode(q)
    for i in range(tries):
        try:
            with urllib.request.urlopen(
                    urllib.request.Request(url, headers=UA), timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1:
                print(f"    api give up: {type(e).__name__}", file=sys.stderr)
                return {}
            time.sleep(4 * (i + 1))
    return {}


def clean(html: str) -> str:
    return TAG_RE.sub("", html or "").strip()


def collect(pages: list[dict]) -> list[dict]:
    out = []
    for p in pages or []:
        info = (p.get("imageinfo") or [{}])[0]
        em = info.get("extmetadata") or {}
        lic = (em.get("LicenseShortName") or {}).get("value", "")
        title = p.get("title", "")
        if not FREE_RE.match(lic or ""):
            continue
        if REJECT_TITLE.search(title) or REJECT_EXT.search(title):
            continue
        if (info.get("width") or 0) < 900:
            continue
        if not PHOTO_EXT.search(title):
            continue
        out.append({
            "title": title,
            "url": info.get("url"),
            "page": info.get("descriptionurl"),
            "width": info.get("width"),
            "height": info.get("height"),
            "license": lic,
            "artist": clean((em.get("Artist") or {}).get("value", ""))[:60],
            "desc": clean((em.get("ImageDescription") or {}).get("value", ""))[:200],
        })
    return out


def norm(s: str) -> str:
    return ADMIN.sub("", PAREN.sub("", s or "").replace("File:", "").rsplit(".", 1)[0])


def look(term: str, pool: list) -> None:
    d = api({"generator": "search", "gsrsearch": term, "gsrnamespace": "6",
             "gsrlimit": "12", "prop": "imageinfo",
             "iiprop": "url|extmetadata|size"})
    pool.extend(collect(d.get("query", {}).get("pages", [])))
    time.sleep(1.2)


def geo(lat: float, lon: float, pool: list) -> None:
    d = api({"generator": "geosearch", "ggscoord": f"{lat}|{lon}", "ggsradius": "15000",
             "ggslimit": "40", "ggsnamespace": "6", "prop": "imageinfo",
             "iiprop": "url|extmetadata|size"})
    pool.extend(collect(d.get("query", {}).get("pages", [])))
    time.sleep(1.2)


def select(o: dict, pool: list, used: set) -> list[dict]:
    """Pick up to 3 images; each must be titled with a full sight name.

    Guard against cross-province homonyms (松原镜湖公园 for 芜湖's 镜湖公园): a
    sight whose name is short (<=4 chars) is accepted only when the file title
    also carries the entry's own city/county name. Longer, distinctive sight
    names (>=5 chars, e.g. 芜湖广济寺塔) stand on their own.
    """
    picks: list[dict] = []
    seen = {c["title"]: c for c in pool}
    ranked = sorted(seen.values(), key=lambda c: -(c["width"] or 0))
    name = o.get("name", "")
    city_keys = [k for k in {name, norm(name)} if len(k) >= 2]
    for s in o.get("sights") or []:
        sn = norm(s.get("name", ""))
        if len(sn) < 3:
            continue
        for c in ranked:
            if c["title"] in used:
                continue
            nt = norm(c["title"])
            if sn not in nt:
                continue
            if len(sn) < 5 and not any(k in nt for k in city_keys):
                continue
            picks.append({
                "src": c["url"],
                "caption": s["name"],
                "credit": c["artist"],
                "license": c["license"],
                "source": c["page"],
                "_sight": sn,
            })
            used.add(c["title"])
            break
        if len(picks) >= MAX_PER_ENTRY:
            break
    return picks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adcode", default="")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    INDEX.mkdir(parents=True, exist_ok=True)

    files = sorted(PLACES.glob("34*.json"))
    if args.adcode:
        files = sorted(PLACES.glob(f"{args.adcode}*.json"))
    report: dict[str, dict] = {}
    used: set = set()
    total = 0
    for f in files:
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("images"):
            # already illustrated (e.g. by a sibling agent) — never overwrite
            print(f"{o['adcode']} {o['name']}: 已有 {len(o['images'])} 图，跳过")
            continue
        pool: list = []
        ctr = o.get("center") or []
        if len(ctr) == 2:
            geo(ctr[1], ctr[0], pool)
        look(o["name"], pool)
        # Search every sight, not just the first ten: provincial-register sites
        # are appended after the national ones and carry the more distinctive
        # names (中江塔, 觉寂塔, 山谷流泉摩崖石刻 …) that actually match Commons
        # file titles. A per-entry cap of 10 silently excluded them.
        for s in (o.get("sights") or [])[:30]:
            if s.get("name"):
                look(s["name"], pool)
        picks = select(o, pool, used)
        total += len(picks)
        report[o["adcode"]] = {"name": o["name"], "picks": picks,
                               "n_candidates": len({c['title'] for c in pool})}
        print(f"{o['adcode']} {o['name']}: {len(picks)} 图 / "
              f"{len({c['title'] for c in pool})} 候选")
        for p in picks:
            print(f"    {p['_sight']} <- [{p['license']}] {p['caption']} by {p['credit']}")

    if args.apply:
        for f in files:
            o = json.loads(f.read_text(encoding="utf-8"))
            rec = report.get(o["adcode"])
            if not rec:
                continue
            picks = [{k: v for k, v in p.items() if not k.startswith("_")}
                     for p in rec["picks"]]
            if picks:
                o["images"] = picks
                f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        print(f"\n已写入 {total} 张图到条目")

    (INDEX / "anhui_image_candidates.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"报告 -> {INDEX / 'anhui_image_candidates.json'}；合计 {total} 图")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
