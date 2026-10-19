from __future__ import annotations
import pathlib, re
HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki_cn"
MISS = "440106 440111 440112 440204 440304 440804 440811 440902 441200 441202 441203 441223 441284 441704 445302 445303".split()
KW = ("年例|飘色|飄色|醒狮|醒獅|舞狮|舞獅|龙舟|龍舟|庙会|廟會|祭祖|祠堂|宗祠|方言|语言|語言|民族|客家|潮汕|广府|廣府|疍|瑶|壯|壮|畲|侨|僑|"
      "山歌|渔歌|漁歌|粤剧|粵劇|潮剧|潮劇|汉剧|漢劇|采茶戏|採茶戲|木偶|英歌|锣鼓|鑼鼓|凉茶|涼茶|茶楼|茶樓|早茶|饮茶|飲茶|"
      "婚|丧|喪|节庆|節慶|习俗|習俗|传统|傳統|手艺|手藝|工艺|工藝|非物|非遗|非遺|饮食|飲食|小吃|美食|特产|特產|贡品|貢品|"
      "圩|赶集|趕集|社|庙|廟|塔|醮|游神|遊神|迎神|祈|风俗|風俗|民俗")
def clean(t):
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S); t = re.sub(r"<ref[^>]*/>", "", t)
    t = re.sub(r"^\s*[|!].*$", "", t, flags=re.M)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]|]*)\]\]", r"\1", t)
    return t
for ad in MISS:
    f = list(WIKI.glob(f"{ad}_*.txt"))[0]
    t = clean(f.read_text(encoding="utf-8"))
    print(f"\n{'#'*70}\n{ad} {f.name[7:-4]}")
    seen=set()
    for s in re.split(r"[。\n]", t):
        s = s.strip()
        if len(s) < 10: continue
        m = re.search(KW, s)
        if m and s not in seen:
            seen.add(s); print(f"  [{m.group(0)}] {s[:170]}")
