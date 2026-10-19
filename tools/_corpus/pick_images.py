"""pick_images.py — find & attach free-licensed Commons photos for a province's entries.

Generalises anhui_images.py (which hardcodes 34*) to any adcode prefix, so a new
province does not need a near-copy of the whole file.

Same approach as tools/commons_candidates.py (geosearch by centre + text search
per sight name) with retry/pacing so Commons' API rate-limit does not trip.

Selection is deliberately conservative — 宁可无图: an image is attached only when
the Commons file **title contains the full sight name** (parenthetical qualifier
and administrative suffix stripped, minimum 3 chars). That keeps precision high
(for example "蓬莱阁 2015.jpg" -> 蓬莱阁) and avoids the cross-province false
positives a bare 2-char core would produce. Files are de-duplicated globally,
at most 3 per entry.

With --apply it writes the selected `images` into the entries (src = Commons
original URL; tools/fetch_images.py later downloads them into assets/img/ and
rewrites src to the in-site path). Without --apply it only writes a review report.

Usage:
    uv run --project .. python -I pick_images.py --prefix 37 [--adcode 3701] [--apply]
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
MAX_SIGHT_LOOKUPS = 12  # per-sight Commons searches; the cap keeps a province-wide
                        # run inside the API's patience (each call paces 1.2 s)
PACE = 0.6              # seconds between API calls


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


# Descriptive tails that turn a place name into a register site's full name.
# Stripping the first one yields the distinctive core used for matching.
TAIL = re.compile(
    r"(甲午战争纪念地|近现代建筑群|近代建筑群|古建筑群|建筑群|纪念地|遗址群|遗址|旧址|"
    r"墓葬群|墓群|墓地|石刻|造像|石窟|碑刻|故居|纪念馆|旧居|教堂|教堂旧址|"
    r"遗址公园|纪念塔|烈士祠|陵园|大院|庄园|城墙|牌坊|会馆|当铺|书院)$")


def core_of(s: str) -> str:
    """刘公岛甲午战争纪念地 -> 刘公岛；青岛中山路近代建筑 -> 青岛中山路."""
    c = TAIL.sub("", s or "")
    return c if len(c) >= 3 else (s or "")


def look(term: str, pool: list) -> None:
    d = api({"generator": "search", "gsrsearch": term, "gsrnamespace": "6",
             "gsrlimit": "12", "prop": "imageinfo",
             "iiprop": "url|extmetadata|size"})
    pool.extend(collect(d.get("query", {}).get("pages", [])))
    time.sleep(PACE)


def geo(lat: float, lon: float, pool: list) -> None:
    d = api({"generator": "geosearch", "ggscoord": f"{lat}|{lon}", "ggsradius": "15000",
             "ggslimit": "40", "ggsnamespace": "6", "prop": "imageinfo",
             "iiprop": "url|extmetadata|size"})
    pool.extend(collect(d.get("query", {}).get("pages", [])))
    time.sleep(PACE)


def select(o: dict, pool: list, used: set, city_keys: list[str]) -> list[dict]:
    """Pick up to 3 images; each file title must carry a sight's *distinctive core*.

    A register site is recorded under its full official name (刘公岛甲午战争纪念地,
    青岛中山路近代建筑), which no Commons file title ever carries whole — matching
    on the full name yields nothing. So the match is on the sight's distinctive
    core: the leading run before the descriptive tail (纪念地 / 旧址 / 建筑群 /
    …), which for 刘公岛甲午战争纪念地 is 刘公岛. The core must be >= 3 chars and
    appear in the file title.

    Guard against cross-province homonyms: when the core is short (< 5 chars, e.g.
    刘公岛) the file title must ALSO carry the entry's own city/county name — or
    its parent city's, since Commons titles name the well-known city, not the
    district. Longer cores (>= 5 chars, e.g. 蓬莱阁) stand alone.
    """
    picks: list[dict] = []
    seen = {c["title"]: c for c in pool}
    ranked = sorted(seen.values(), key=lambda c: -(c["width"] or 0))
    for s in o.get("sights") or []:
        sn = norm(s.get("name", ""))
        core = core_of(sn)
        if len(core) < 3:
            continue
        for c in ranked:
            if c["title"] in used:
                continue
            nt = norm(c["title"])
            if core not in nt:
                continue
            if len(core) < 5 and not any(k in nt for k in city_keys):
                continue
            picks.append({
                "src": c["url"],
                "caption": s["name"],
                "credit": c["artist"],
                "license": c["license"],
                "source": c["page"],
                "_sight": core,
            })
            used.add(c["title"])
            break
        if len(picks) >= MAX_PER_ENTRY:
            break
    return picks


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", required=True, help="adcode prefix, e.g. 37")
    ap.add_argument("--adcode", default="", help="narrow to one four-digit city")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    INDEX.mkdir(parents=True, exist_ok=True)

    files = sorted(PLACES.glob(f"{args.prefix}*.json"))
    if args.adcode:
        files = sorted(PLACES.glob(f"{args.adcode}*.json"))
    # Entry name -> its parent city's name, so a district can match a file titled
    # with the city (Commons names 威海, never 环翠区). Built from every entry under
    # the prefix so the parent city file need not be visited first.
    by_ad = {}
    for f in sorted(PLACES.glob(f"{args.prefix}*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        by_ad[d["adcode"]] = d
    report_path = INDEX / f"{args.prefix}_image_candidates.json"
    report: dict[str, dict] = {}
    used: set = set()
    total = 0
    for f in files:
        o = json.loads(f.read_text(encoding="utf-8"))
        # Province/city boundaries have no sights; skip anything with nothing to match.
        if not (o.get("sights") or []):
            continue
        if o.get("images"):
            print(f"{o['adcode']} {o['name']}: 已有 {len(o['images'])} 图，跳过")
            continue
        pool: list = []
        ctr = o.get("center") or []
        if len(ctr) == 2:
            geo(ctr[1], ctr[0], pool)
        look(o["name"], pool)
        # Keys a short sight-core may be qualified by: the entry's own name and its
        # parent city's name (both raw and admin-suffix-stripped).
        city_keys = []
        for nm in (o["name"], by_ad.get(o.get("parent", ""), {}).get("name", "")):
            for k in (nm, norm(nm)):
                if len(k) >= 2 and k not in city_keys:
                    city_keys.append(k)
        # Search the most notable sights first. build_shandong_shengbao appends the
        # 省保 list and build_shandong_nhi appends the 国保 list, so in most entries
        # the national sites — the ones Commons actually photographs — sit at the
        # END. Slicing [:N] before sorting silently threw them away (3705 yielded 0).
        ranked_sights = sorted(
            o.get("sights") or [],
            key=lambda s: 0 if "全国重点" in (s.get("level") or "") else 1)
        for s in ranked_sights[:MAX_SIGHT_LOOKUPS]:
            if s.get("name"):
                # Search the distinctive core, not the full register name: Commons'
                # search finds nothing for 「刘公岛甲午战争纪念地」 but plenty for
                # 「刘公岛」. select() then matches on that same core.
                look(core_of(norm(s["name"])) or s["name"], pool)
        picks = select(o, pool, used, city_keys)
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

    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=1),
                           encoding="utf-8")
    print(f"报告 -> {report_path}；合计 {total} 图")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
