import pathlib, re
D=pathlib.Path("_corpus/web_3416")
for p in ["bz_mingren","bz_mingsheng","bz_mingchan","bz_gaikuang_list","bz_home","bz_about","bz_jingdian","bz_mingren_p2","bz_mingsheng_p2","bz_mingchan_p2"]:
    f=D/(p+".html")
    if not f.exists(): print(p,"MISSING"); continue
    t=f.read_text(encoding="utf-8",errors="replace")
    pairs=re.findall(r'href="([^"]*?/show/\d+\.html)"[^>]*>([^<]{1,40})<', t)
    print("#####",p)
    seen=set()
    for u,n in pairs:
        if u in seen: continue
        seen.add(u); print("   ",u,"=",n.strip())
