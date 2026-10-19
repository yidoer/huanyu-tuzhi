import json,re,time,urllib.parse,urllib.request,pathlib
UA={"User-Agent":"huanyu-tuzhi/1.0 (gazetteer) python-urllib/3"}
API="https://commons.wikimedia.org/w/api.php"; TAG=re.compile(r"<[^>]+>")
def api(**p):
    q={"action":"query","format":"json","formatversion":"2"}; q.update(p)
    for a in range(3):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(API+"?"+urllib.parse.urlencode(q),headers=UA),timeout=30).read().decode())
        except Exception as e:
            if a==2: print("FAIL",p.get("titles"),type(e).__name__); return {}
            time.sleep(6)
PICKS=["File:花戏楼 山门.jpg","File:20260210 Ancient Tunnels of Bozhou 02.jpg",
       "File:20260210 Tombs of Cao Cao's Clan 03.jpg","File:涡河.jpg","File:牛肉馍.jpg",
       "File:20260210 Xuege Pagoda 01.jpg","File:花戏楼 铁旗杆.jpg",
       "File:安徽涡阳苔干 贡菜.jpg","File:MengCheng.JPG","File:LiXin.JPG"]
out=[]
for t in PICKS:
    d=api(prop="imageinfo",iiprop="url|size|extmetadata",titles=t)
    for p in d.get("query",{}).get("pages",[]):
        ii=(p.get("imageinfo") or [{}])[0]; em=ii.get("extmetadata") or {}
        g=lambda k: TAG.sub("",(em.get(k) or {}).get("value","") or "")
        out.append({"title":p.get("title"),"url":ii.get("url"),"lic":g("LicenseShortName"),
                    "artist":g("Artist"),"desc":g("ImageDescription")})
    time.sleep(3)
pathlib.Path("_picks3416.json").write_text(json.dumps(out,ensure_ascii=False,indent=1),encoding="utf-8")
print("wrote",len(out))
