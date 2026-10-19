"""地理标志产品 -> foods 提案。前缀直接匹配；未匹配者用本县/父市语料锚定。"""
import json,pathlib,re
from zhconv import convert
HERE=pathlib.Path(".").resolve(); ROOT=HERE.parents[1]
t=pathlib.Path("_gi_中国地理标志产品保护列表.wiki").read_text(encoding="utf-8")
sec=t[t.find("===[[山东省]]"):t.find("===[[河南省]]")]
items=[]
for line in sec.splitlines():
    if not line.startswith("*"): continue
    yr=re.search(r"（(\d{4})年",line)
    for nm in re.findall(r"\[\[([^\]|]+)\]\]",line):
        if nm!="山东省": items.append((nm,yr.group(1) if yr else ""))
NONFOOD={"昌邑丝绸","无棣贝瓷","平阴玫瑰","平邑金银花","烟台葡萄酒"}
E={}
for f in (ROOT/"data/places").glob("37*.json"):
    d=json.loads(f.read_text(encoding="utf-8")); E[d["adcode"]]=d
def corpus(nm):
    for p in (HERE/"_corpus/wiki"/f"{nm}.txt", HERE/"wiki2"/f"{nm}.md"):
        if p.exists(): return convert(p.read_text(encoding="utf-8"),"zh-hans")
    return ""
CACHE={}
def ctx(ad):
    if ad in CACHE: return CACHE[ad]
    d=E[ad]; txt=corpus(d["name"])
    if d.get("parent"):
        pf=ROOT/f"data/places/{d['parent']}.json"
        if pf.exists(): txt+="\n"+corpus(json.loads(pf.read_text(encoding="utf-8"))["name"])
    CACHE[ad]=txt; return txt
prop={}
unmatched=[]
for prod,yr in items:
    if prod in NONFOOD: continue
    ad=None
    for a,d in E.items():                       # 1) 前缀直接匹配
        stem=re.sub(r"(市|区|县|州|自治县)$","",d["name"])
        if len(stem)>=2 and prod.startswith(stem): ad=a; break
    if not ad:                                  # 2) 语料锚定：仅当唯一一条提及
        hits=[a for a in E if prod in ctx(a)]
        if len(hits)==1: ad=hits[0]
        else: unmatched.append((prod,yr,len(hits)))
    if ad:
        prop.setdefault(ad,[]).append({"name":prod,"year":yr})
pathlib.Path("_gi_proposal.json").write_text(json.dumps(prop,ensure_ascii=False,indent=1),encoding="utf-8")
print("匹配条目",len(prop),"产品",sum(len(v) for v in prop.values()))
for a,v in sorted(prop.items()):
    print(f"  {a} {E[a]['name']:8} {[x['name'] for x in v]}")
print("\n未匹配（需人工判断，暂不用）:")
for p,y,n in unmatched: print(f"   {p} {y}  语料命中 {n}")
