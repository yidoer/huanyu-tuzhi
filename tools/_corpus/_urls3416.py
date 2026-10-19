import pathlib, re, json
D=pathlib.Path("_corpus/web_3416")
FIX={"bz_gaikuang":"104947","bz_gaikuang_list":"showList/1345/page_1",
     "bz_mingren":"showList/1347/page_1","bz_mingsheng":"showList/1437/page_1",
     "bz_mingchan":"showList/1372/page_1"}
for p in sorted(D.glob("*.html")):
    t=p.read_text(encoding="utf-8", errors="replace")
    cands=re.findall(r"https?://(?:www\.)?(?:bozhou|bzqc|gy|mengcheng|lixin)\.gov\.cn/[^\"'<>\s)]*show/\d+\.html", t)
    title=re.search(r"<title>(.*?)</title>", t, re.S)
    print(p.stem, "|", (title.group(1).strip()[:40] if title else ""), "|", sorted(set(cands))[:2])
