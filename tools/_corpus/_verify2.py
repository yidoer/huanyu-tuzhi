"""Verify the remaining Commons file pages (paced, one batch)."""
import json, re, time, urllib.parse, urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer; local project) python-urllib/3"}

TITLES = [
    "File:青山公园1.JPG",
    "File:Wuhan Guanggu Pedestrian Street.jpg",
    "File:Hannan Shamao Square.JPG",
    "File:蔡甸钟子期墓.jpg",
    "File:明楚王墓01.jpg",
    "File:盘龙城遗址博物院.jpg",
    "File:A perspective of the twin towers of Yangluo Bridge.jpg",
    "File:Wuhan Yangtze River Bridge.jpg",
    "File:槐山矶驳岸 20240314.jpg",
]


def fetch(batch):
    q = {"action": "query", "prop": "imageinfo",
         "iiprop": "url|extmetadata|size", "format": "json",
         "formatversion": "2", "titles": "|".join(batch)}
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(q), headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        return json.loads(r.read().decode())


for i in range(0, len(TITLES), 5):
    batch = TITLES[i:i + 5]
    for attempt in range(12):
        try:
            d = fetch(batch)
            break
        except Exception as e:
            print("retry", attempt, e, flush=True)
            time.sleep(20 * (attempt + 1))
    else:
        print("GIVEUP", batch, flush=True)
        continue
    for p in d["query"]["pages"]:
        if "missing" in p:
            print("MISSING", p["title"], flush=True)
            continue
        info = p["imageinfo"][0]
        em = info.get("extmetadata", {})
        art = re.sub("<[^>]+>", "", (em.get("Artist") or {}).get("value", "")).strip()
        print(p["title"], flush=True)
        print("   lic:", (em.get("LicenseShortName") or {}).get("value"), flush=True)
        print("   artist:", art, flush=True)
        print("   size:", info["width"], "x", info["height"], flush=True)
        print("   url:", info["url"].split("?")[0], flush=True)
        print("   page:", info["descriptionurl"], flush=True)
    time.sleep(25)
