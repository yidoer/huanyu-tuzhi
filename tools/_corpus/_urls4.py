import pathlib,re
D=pathlib.Path("_corpus/web_3416")
for p in ["bz_huaxilou2","bz_gujingbolan","bz_jingjifazhan","bz_mingchan_p2","bz_mingsheng_p2","bz_mingren_p2","gy_home","qc_home","mc_home","lx_home","bz_about2"]:
    f=D/(p+".html")
    if not f.exists(): print(p,"MISSING"); continue
    t=f.read_text(encoding="utf-8",errors="replace")
    pairs=re.findall(r'href="([^"]*News/show/\d+\.html)"[^>]*>\s*([^<]{1,30}?)\s*<', t)
    print("#####",p)
    seen=set()
    for u,n in pairs:
        if u in seen or not n: continue
        seen.add(u); print("   ",u.split('/')[-1],"=",n)
