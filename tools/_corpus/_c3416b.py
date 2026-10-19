import json, re, time, urllib.parse, urllib.request
UA={"User-Agent":"huanyu-tuzhi/1.0 (gazetteer) python-urllib/3"}
API="https://commons.wikimedia.org/w/api.php"; TAG=re.compile(r"<[^>]+>")
def api(**p):
    q={"action":"query","format":"json","formatversion":"2"}; q.update(p)
    for a in range(4):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(API+"?"+urllib.parse.urlencode(q),headers=UA),timeout=40).read().decode())
        except Exception as e:
            if a==3: print("FAIL",p.get("titles") or p.get("cmtitle"),type(e).__name__); return {}
            time.sleep(5*(a+1))
def info(ts):
    d=api(prop="imageinfo",iiprop="url|size|extmetadata",titles="|".join(ts))
    for p in d.get("query",{}).get("pages",[]):
        ii=(p.get("imageinfo") or [{}])[0]; em=ii.get("extmetadata") or {}
        g=lambda k: TAG.sub("",(em.get(k) or {}).get("value","") or "")
        print("INF",p.get("title"),ii.get("width"),"x",ii.get("height"),"|",g("LicenseShortName"),"|",g("Artist")[:70],"|",g("ImageDescription")[:110])
def cat(c,limit=500):
    d=api(list="categorymembers",cmtitle=c,cmlimit=limit,cmtype="file")
    ms=[m["title"] for m in d.get("query",{}).get("categorymembers",[])]
    print("CAT",c,len(ms)); [print("   ",m) for m in ms[:50]]
for t in ["File:MengCheng.JPG","File:LiXin.JPG","File:牛肉馍.jpg","File:涡河.jpg",
          "File:20260210 Guo River in Bozhou 01.jpg","File:安徽涡阳苔干 贡菜.jpg","File:“亳”文化标识.jpg"]:
    info([t]); time.sleep(3)
for c in ["Category:Huaxilou","Category:Cao Cao","Category:Traditional buildings in Bozhou",
          "Category:Bozhou Museum","Category:Guoyang County","Category:Mengcheng County",
          "Category:Lixin County","Category:Qiaocheng District"]:
    cat(c); time.sleep(3)
