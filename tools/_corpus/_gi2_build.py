"""中国农产品地理标志登记列表（农业部）山东省 -> foods 提案。"""
import json,pathlib,re
from zhconv import convert
HERE=pathlib.Path(".").resolve(); ROOT=HERE.parents[1]
t=pathlib.Path("_gi_中国农产品地理标志登记列表.wiki").read_text(encoding="utf-8")
i=t.find("山东省]]"); seg=t[i:]
nxt=re.search(r"\n\*\[\[[^\]|]*(省|自治区|市)\]\]",seg[5:])
prods=re.findall(r"\*\*\[\[([^\]|]+)",seg[:(5+nxt.start()) if nxt else len(seg)])
E={}
for f in (ROOT/"data/places").glob("37*.json"):
    d=json.loads(f.read_text(encoding="utf-8")); E[d["adcode"]]=d
# 地名别名/旧称 -> 条目名（省/市/县改名或驻地）
ALIAS={"苍山":"兰陵县","黄河口":"东营市","新村":"郯城县","柘山":"安丘市","马山":"济南市"}
def corpus(nm):
    for p in (HERE/"_corpus/wiki"/f"{nm}.txt", HERE/"wiki2"/f"{nm}.md"):
        if p.exists(): return convert(p.read_text(encoding="utf-8"),"zh-hans")
    return ""
def ctx(ad):
    d=E[ad]; txt=corpus(d["name"])
    if d.get("parent"):
        pf=ROOT/f"data/places/{d['parent']}.json"
        if pf.exists(): txt+="\n"+corpus(json.loads(pf.read_text(encoding="utf-8"))["name"])
    return txt
prop={}; un=[]
for p in prods:
    ad=None
    for a,d in E.items():
        stem=re.sub(r"(市|区|县|州|自治县)$","",d["name"])
        if len(stem)>=2 and p.startswith(stem): ad=a; break
    if not ad:
        for k,tgt in ALIAS.items():
            if p.startswith(k):
                for a,d in E.items():
                    if d["name"]==tgt: ad=a; break
            if ad: break
    if not ad:
        hits=[a for a in E if p in ctx(a)]
        if len(hits)==1: ad=hits[0]
        else: un.append((p,len(hits)))
    if ad: prop.setdefault(ad,[]).append(p)
pathlib.Path("_gi2_proposal.json").write_text(json.dumps(prop,ensure_ascii=False,indent=1),encoding="utf-8")
print("匹配",len(prop),"条 /",sum(len(v) for v in prop.values()),"项")
for a,v in sorted(prop.items()): print(f"  {a} {E[a]['name']:8} {v}")
print("未匹配:",un)
