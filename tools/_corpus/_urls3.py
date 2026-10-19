import pathlib,re
D=pathlib.Path("_corpus/web_3416")
for p in ["bz_jingjifazhan","bz_huaxilou2","bz_gujingbolan","bz_wanfota","bz_weichisi2","bz_tianjinggong","bz_zhuangzici","bz_caosongmu","bz_caocaozongzu","bz_mulanci","bz_mingchan_p2","bz_huatuo","bz_caocao"]:
    f=D/(p+".html")
    if not f.exists(): print(p,"MISSING"); continue
    t=f.read_text(encoding="utf-8",errors="replace")
    nav=re.search(r"您现在位置(.{0,300})", t, re.S)
    ids=sorted(set(re.findall(r"/News/show/(\d+)\.html", t)))
    print(p,"|",re.sub(r"\s+","",nav.group(1))[:80] if nav else "", "| ids:",ids[:6])
