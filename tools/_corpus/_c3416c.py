import json,re,time,urllib.parse,urllib.request
UA={"User-Agent":"huanyu-tuzhi/1.0 (gazetteer) python-urllib/3"}
API="https://commons.wikimedia.org/w/api.php"; TAG=re.compile(r"<[^>]+>")
def api(**p):
    q={"action":"query","format":"json","formatversion":"2"}; q.update(p)
    for a in range(3):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(API+"?"+urllib.parse.urlencode(q),headers=UA),timeout=30).read().decode())
        except Exception as e:
            if a==2: print("FAIL",p.get("titles") or p.get("cmtitle") or p.get("srsearch"),type(e).__name__); return {}
            time.sleep(6)
def info(ts):
    d=api(prop="imageinfo",iiprop="url|size|extmetadata",titles="|".join(ts))
    for p in d.get("query",{}).get("pages",[]):
        ii=(p.get("imageinfo") or [{}])[0]; em=ii.get("extmetadata") or {}
        g=lambda k: TAG.sub("",(em.get(k) or {}).get("value","") or "")
        print("INF",p.get("title"),ii.get("width"),"x",ii.get("height"),"|",g("LicenseShortName"),"|",g("Artist")[:50])
info(["File:花戏楼 山门.jpg","File:花戏楼 铁旗杆.jpg","File:曹操宗族墓群画像砖.jpg","File:20260210 Bozhou Museum.jpg","File:谒汤都.jpg"])
time.sleep(3)
d=api(list="search",srsearch="蒙城",srnamespace=6,srlimit=25)
for m in d.get("query",{}).get("search",[]): print("MENG", m["title"])
time.sleep(3)
d=api(list="search",srsearch="涡阳 天静宫",srnamespace=6,srlimit=20)
for m in d.get("query",{}).get("search",[]): print("GY", m["title"])
time.sleep(3)
d=api(list="search",srsearch="利辛",srnamespace=6,srlimit=20)
for m in d.get("query",{}).get("search",[]): print("LX", m["title"])
