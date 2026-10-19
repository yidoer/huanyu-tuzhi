"""Divergent check: every 3416 image's Commons page resolves and its licence text matches."""
import json, pathlib, re, time, urllib.parse, urllib.request
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer) python-urllib/3"}
API = "https://commons.wikimedia.org/w/api.php"
TAG = re.compile(r"<[^>]+>")
PLACES = pathlib.Path("../../data/places")

def api(**p):
    q = {"action": "query", "format": "json", "formatversion": "2"}
    q.update(p)
    for a in range(4):
        try:
            return json.loads(urllib.request.urlopen(
                urllib.request.Request(API + "?" + urllib.parse.urlencode(q), headers=UA),
                timeout=40).read().decode("utf-8"))
        except Exception as e:
            if a == 3:
                print("APIFAIL", p.get("titles"), type(e).__name__)
                return {}
            time.sleep(5 * (a + 1))

bad = 0
for f in sorted(PLACES.glob("3416*.json")):
    o = json.loads(f.read_text(encoding="utf-8"))
    for im in o.get("images", []):
        page = im["source"]
        title = urllib.parse.unquote(page.split("/wiki/", 1)[1])
        d = api(prop="imageinfo", iiprop="url|size|extmetadata", titles=title)
        pages = d.get("query", {}).get("pages", [])
        if not pages or pages[0].get("missing"):
            print(f"✗ {f.stem} {title}: Commons page missing"); bad += 1; continue
        em = (pages[0].get("imageinfo") or [{}])[0].get("extmetadata") or {}
        lic = TAG.sub("", (em.get("LicenseShortName") or {}).get("value", ""))
        local = pathlib.Path("../..") / im["src"]
        exists = local.exists()
        ok = exists and lic.strip() == im["license"].strip()
        print(("✓ " if ok else "✗ ") + f"{f.stem} {title} | entry={im['license']} commons={lic} | file={exists}")
        if not ok:
            bad += 1
        time.sleep(3)
print("problems:", bad)
