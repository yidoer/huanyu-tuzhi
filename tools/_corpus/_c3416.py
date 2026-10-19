"""Probe Wikimedia Commons for freely-licensed images of Bozhou (3416)."""
import json, re, time, urllib.parse, urllib.request
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer; contact gazetteer@example.org) python-urllib/3"}
API = "https://commons.wikimedia.org/w/api.php"
TAG = re.compile(r"<[^>]+>")

def api(**p):
    q = {"action": "query", "format": "json", "formatversion": "2"}
    q.update(p)
    for attempt in range(4):
        try:
            req = urllib.request.Request(API + "?" + urllib.parse.urlencode(q), headers=UA)
            return json.loads(urllib.request.urlopen(req, timeout=40).read().decode("utf-8"))
        except Exception as e:
            if attempt == 3:
                print("APIFAIL", p.get("titles") or p.get("cmtitle") or p.get("gsrsearch"), type(e).__name__, e)
                return {}
            time.sleep(4 * (attempt + 1))

def info(titles):
    d = api(prop="imageinfo", iiprop="url|size|extmetadata", titles="|".join(titles))
    out = []
    for p in d.get("query", {}).get("pages", []):
        ii = (p.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata") or {}
        def g(k):
            return TAG.sub("", (em.get(k) or {}).get("value", "") or "")
        out.append({"title": p.get("title"), "w": ii.get("width"), "h": ii.get("height"),
                    "url": ii.get("url"), "license": g("LicenseShortName"),
                    "artist": g("Artist"), "desc": g("ImageDescription")[:150]})
    return out

def catmembers(cat, limit=500):
    d = api(list="categorymembers", cmtitle=cat, cmlimit=limit, cmtype="file")
    return [m["title"] for m in d.get("query", {}).get("categorymembers", [])]

for t in ["File:20260210 Huaxilou 01.jpg", "File:20260210 Tombs of Cao Cao's Clan 03.jpg",
          "File:20260210 Ancient Tunnels of Bozhou 02.jpg", "File:20260210 Xuege Pagoda 01.jpg"]:
    for r in info([t]):
        print("INF", r["title"], r["w"], r["h"], "|", r["license"], "|", r["artist"][:60], "|", r["desc"][:90])
    time.sleep(3)
for c in ["Category:Bo Prefecture", "Category:Bozhou", "Category:Qiaocheng District",
          "Category:Mengcheng County", "Category:Guoyang County", "Category:Lixin County"]:
    ms = catmembers(c)
    print(f"CAT {c}: {len(ms)}")
    for m in ms[:40]:
        print("   ", m)
    time.sleep(3)
