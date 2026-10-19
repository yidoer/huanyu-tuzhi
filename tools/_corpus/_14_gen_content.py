"""_14_gen_content.py — 山西条目的**生成层**内容（只填人工层空着的字段）。

产出 content_14XX_gen.py，由 build_shanxi_city.py 合并；合并语义是
「人工层优先，生成层只补空」，故可反复重跑、也不会覆盖别人写的字。

两种内容，都严格照来源写：
  1. climate —— 中文维基 {{Weather box}}，Template:<市>气候数据。山西县级条目
     正文几乎不写气候表，表体是 transclude 的。只有本市/本县模板的（11 个地级市
     与介休、原平、侯马）用模板原值；其余县退回父市模板，每个数值后明标
     「（<市>域值）」，不冒充本县实测。极端最高/最低气温只取 record high/low，
     绝不拿月平均高温冒名。
  2. customs（仅 `--customs` 时）—— 只写 _index/shanxi_ich_by_county.json 里
     该县**实际列入**的国家级非遗项目名称、类别与批次，数据源 S1（ihchina）。
     这是「本地确有哪些民俗/技艺获国家级认定」的断言，不是「当地怎么过节」的
     叙述；条目自己的维基正文若写过民俗，人工层会覆盖本字段，生成层自动让位。

用法：python -I _14_gen_content.py [--customs]
"""
from __future__ import annotations
import glob, json, pathlib, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

prop = json.loads((HERE / "_climate_prop_14.json").read_text(encoding="utf-8"))
ich = json.loads((HERE / "_index" / "shanxi_ich_by_county.json").read_text(encoding="utf-8"))
places = {}
for f in glob.glob(str(PLACES / "14*.json")):
    o = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
    places[o["adcode"]] = o
CITY_NAME = {a: o["name"] for a, o in places.items() if o["level"] == "city"}

def mark_parent(val: str, tag: str) -> str:
    """给父市市域值标注来源，且不与值里已有的括号串成「）（）（」。

    "455.1 毫米（1981—2010）（各月合计）" → "455.1 毫米（临汾市域值；1981—2010）（各月合计）"
    """
    i = val.find("（")
    if i < 0:
        return f"{val}（{tag}）"
    return f"{val[:i]}（{tag}；{val[i + 1:]}"


# 个别条目的人工层还没写、又确实有来源可据的民俗/饮食民俗句，逐条抄自其维基条目正文。
# 只收条目正文原话所述者；拿不准的一律不写（见报告「因无来源留空」一节）。
CUSTOMS_EXTRA = {
    "140931": "保德地方小吃有碗托、灌肠、油糕粉条。",
}


def customs_from_ich(ad: str) -> str:
    rows = ich.get(ad) or []
    if not rows:
        return ""
    parts = []
    seen = set()
    for r in rows:
        nm = (r.get("name") or "").strip()
        if not nm or nm in seen:
            continue
        seen.add(nm)
        lvl = "扩展项目" if (r.get("cate") or "").strip() == "扩展项目" else "新增项目"
        parts.append(f"{nm}（{r.get('type') or '传统'}，{r.get('batch') or ''}"
                     f"{('，' + r['year']) if r.get('year') else ''}，{lvl}）")
    return ("境内列入国家级非物质文化遗产代表性项目名录的有：" + "、".join(parts)
            + "。以上项目为文化和旅游部公布的国家级名录项目（数据源 ihchina.cn）；"
              "本节只据名录写明项目名称、类别与批次，未据地方志补叙其活动方式。")

by_city: dict[str, dict] = {}
for ad, o in sorted(places.items()):
    if ad.endswith("0000"):
        continue
    ent: dict = {}
    v = prop.get(ad)
    if v:
        gen_cl, gen_tmpl = dict(v["climate"]), v["template"]
    else:
        pv = prop.get(ad[:4] + "00")
        if pv:
            tag = CITY_NAME.get(ad[:4] + "00", "父市") + "域值"
            gen_cl = {k: mark_parent(val, tag) for k, val in pv["climate"].items()}
            gen_tmpl = pv["template"]
        else:
            gen_cl, gen_tmpl = None, None
    if gen_cl:
        # 一律写入；人工层若为该条写了 climate，引擎会在合并时优先采用人工层
        # （见 build_shanxi_city.load_content），此时连模板来源都不会登记。
        ent["_climate_template"] = gen_tmpl
        ent["climate"] = gen_cl
    if "--customs" in sys.argv:
        # 一律生成；人工层若为该条写了 customs，引擎合并时人工层优先。
        cu = customs_from_ich(ad) or CUSTOMS_EXTRA.get(ad, "")
        if cu:
            ent["customs"] = cu
    if ent:
        by_city.setdefault(ad[:4] + "00", {})[ad] = ent

for city, items in sorted(by_city.items()):
    L = [f'# content_{city}_gen.py — 由 _14_gen_content.py 生成，勿手改',
         '# climate: 中文维基 {{Weather box}} Template:<市>气候数据（S2）',
         '# customs: _index/shanxi_ich_by_county.json ← 国家级非遗名录（S1）',
         'CONTENT = {']
    for ad, v in sorted(items.items()):
        L.append(f'    "{ad}": {{')
        for k, val in v.items():
            if k == "climate":
                L.append('        "climate": {')
                for kk, vv in val.items():
                    L.append(f'            {json.dumps(kk, ensure_ascii=False)}: {json.dumps(vv, ensure_ascii=False)},')
                L.append('        },')
            else:
                L.append(f'        {json.dumps(k, ensure_ascii=False)}: {json.dumps(val, ensure_ascii=False)},')
        L.append('    },')
    L.append('}')
    dst = HERE / f"content_{city}_gen.py"
    dst.write_text("\n".join(L) + "\n", encoding="utf-8")
    ncl = sum(1 for v in items.values() if v.get("climate"))
    ncu = sum(1 for v in items.values() if v.get("customs"))
    print(f"  {dst.name}: {len(items)} 条（climate {ncl} / customs {ncu}）")
print("done")
