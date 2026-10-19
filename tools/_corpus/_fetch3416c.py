from __future__ import annotations
import pathlib, time, urllib.request
HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web_3416"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
IDS = {
 "341757":"bz_caocaozongzu","341756":"bz_caosongmu","341763":"bz_wanfota","341764":"bz_mulanci",
 "341775":"bz_weichisi2","341692":"bz_botong","341690":"bz_gaolujiu","341697":"bz_guantangdasuan",
 "341699":"bz_suzhaoli","341703":"bz_youzhamo",
}
def main():
    for i,name in IDS.items():
        dest = OUT / f"{name}.html"
        if dest.exists() and dest.stat().st_size>2000:
            print("skip",name); continue
        try:
            raw = urllib.request.urlopen(urllib.request.Request(f"https://www.bozhou.gov.cn/News/show/{i}.html", headers=UA), timeout=40).read()
        except Exception as e:
            print("ERR",name,i,type(e).__name__,str(e)[:50],flush=True); continue
        dest.write_bytes(raw); print("ok",name,len(raw),flush=True); time.sleep(0.5)
if __name__=="__main__": main()
