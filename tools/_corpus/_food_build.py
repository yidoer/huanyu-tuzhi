"""Category:山东小吃/鲁菜 菜品 -> foods 提案。仅收「菜名或首段明确点名某市县」者。"""
import json,pathlib,re
from zhconv import convert
F=json.loads(pathlib.Path("_food_articles.json").read_text(encoding="utf-8"))
E={}
for f in pathlib.Path("../../data/places").glob("37*.json"):
    d=json.loads(f.read_text(encoding="utf-8")); E[d["adcode"]]=d
def stem(nm): return re.sub(r"(市|区|县|州|自治县)$","",nm)
prop={}
for dish,raw in sorted(F.items()):
    ex=convert(raw,"zh-hans"); base=re.sub(r"\s*[（(].*?[）)]","",dish)
    for ad,d in E.items():
        if d["level"]=="province": continue
        s=stem(d["name"])
        if len(s)<2: continue
        # 该地名必须出现在菜名里，或作为首段的产地被点名
        if s in base or re.search(r"(产于|起源于|是|为)[^。]{0,20}"+re.escape(s),ex) or re.search(re.escape(s)+r"[^。]{0,12}(的|小吃|名吃|特产)",ex):
            prop.setdefault(ad,[]).append({"name":dish,"ex":ex[:200]})
pathlib.Path("_food_proposal.json").write_text(json.dumps(prop,ensure_ascii=False,indent=1),encoding="utf-8")
print("匹配条目",len(prop))
for ad,v in sorted(prop.items()):
    print(f"\n{ad} {E[ad]['name']}")
    for x in v: print(f"    {x['name']:12} | {x['ex'][:100]}")
