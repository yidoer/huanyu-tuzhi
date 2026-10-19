"""Search Commons for one image per target; print free-licensed candidates."""
import json, re, time, urllib.parse, urllib.request

API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer; local project) python-urllib/3"}
FREE = re.compile(r"^(CC0|CC[ -]BY|CC[ -]BY-SA|Public domain|GFDL|PD)", re.I)
TAG = re.compile(r"<[^>]+>")

QUERIES = [
    ("420102", "八七会议会址"),
    ("420102", "江汉关大楼"),
    ("420102", "大智门火车站"),
    ("420102", "古德寺"),
    ("420103", "江汉路"),
    ("420105", "归元寺"),
    ("420105", "古琴台"),
    ("420105", "武汉长江大桥"),
    ("420106", "黄鹤楼"),
    ("420106", "武昌起义军政府旧址"),
    ("420106", "起义门"),
    ("420106", "无影塔"),
    ("420106", "武汉大学早期建筑"),
    ("420107", "武汉钢铁"),
    ("420111", "光谷"),
    ("420111", "东湖 武汉"),
    ("420114", "沉湖湿地"),
    ("420115", "明楚王墓"),
    ("420115", "中山舰"),
    ("420116", "盘龙城遗址"),
    ("420116", "木兰山"),
    ("420117", "问津书院"),
    ("420117", "道观河"),
]


def api(params):
    q = {"action": "query", "format": "json", "formatversion": "2"}
    q.update(params)
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(q), headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode())


def clean(h):
    return TAG.sub("", h or "").strip()


for adcode, q in QUERIES:
    print(f"===== {adcode}  {q}")
    for attempt in range(4):
        try:
            d = api({"generator": "search", "gsrsearch": q, "gsrnamespace": "6",
                     "gsrlimit": "14", "prop": "imageinfo",
                     "iiprop": "url|extmetadata|size"})
            break
        except Exception as e:
            time.sleep(4 * (attempt + 1))
    else:
        print("   FAIL"); continue
    for p in d.get("query", {}).get("pages", []):
        info = (p.get("imageinfo") or [{}])[0]
        em = info.get("extmetadata") or {}
        lic = (em.get("LicenseShortName") or {}).get("value", "")
        if not FREE.match(lic or ""):
            continue
        if (info.get("width") or 0) < 800:
            continue
        if re.search(r"\.(pdf|djvu|svg|tif|tiff|ogv|webm)$", p["title"], re.I):
            continue
        print(f"   [{lic}] {p['title']}  {info.get('width')}x{info.get('height')}  "
              f"by {clean((em.get('Artist') or {}).get('value',''))[:40]}")
        print(f"        page: {info.get('descriptionurl')}")
    time.sleep(1.2)
