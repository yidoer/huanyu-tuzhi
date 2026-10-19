from __future__ import annotations
import pathlib, re, sys, time, urllib.request
HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web_3416"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
PAGES = [
    ("bz_mingsheng_p2", "https://www.bozhou.gov.cn/News/showList/1437/page_2.html"),
    ("bz_mingren_p2", "https://www.bozhou.gov.cn/News/showList/1347/page_2.html"),
    ("bz_mingchan_p2", "https://www.bozhou.gov.cn/News/showList/1372/page_2.html"),
    ("mc_wanfota", "https://www.mengcheng.gov.cn/News/show/341771.html"),
    ("mc_weichisi", "https://www.mengcheng.gov.cn/News/show/341769.html"),
    ("mc_wenmiao", "https://www.mengcheng.gov.cn/News/show/341768.html"),
]
def main():
    for name,url in PAGES:
        dest = OUT / f"{name}.html"
        if dest.exists() and dest.stat().st_size>2000:
            print("skip",name); continue
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40).read()
        except Exception as e:
            print("ERR",name,type(e).__name__,str(e)[:60],flush=True); continue
        dest.write_bytes(raw); print("ok",name,len(raw),flush=True); time.sleep(0.5)
if __name__=="__main__": main()
