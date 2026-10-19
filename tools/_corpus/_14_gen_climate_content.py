"""_14_gen_climate_content.py — 由 _climate_prop_14.json 生成 content_14XX_climate.py。

山西县级维基条目几乎不写气候表，表体 transclude 自 Template:<市>气候数据。
- 本条目/本市有自己的模板（11 个地级市 + 介休、原平、侯马）→ 直接用模板值；
- 其余县只有父市市域数据 → 每个值后明标「（<市>域值）」，不冒充本县实测。
- 已经有人工写的 climate 的条目一律跳过（引擎也只填空的），连 _climate_template
  都不写——免得那份人工数据的数字与模板不一致时凭空多出一条冲突来源。

产出 content_14XX_climate.py（build_shanxi_city.py 会自动 glob 合并），幂等可重跑。
用法：python -I _14_gen_climate_content.py
"""
from __future__ import annotations
import glob, json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

prop = json.loads((HERE / "_climate_prop_14.json").read_text(encoding="utf-8"))
places = {}
for f in glob.glob(str(PLACES / "14*.json")):
    o = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
    places[o["adcode"]] = o
CITY_NAME = {a: o["name"] for a, o in places.items() if o["level"] == "city"}

by_city: dict[str, dict] = {}
for ad, o in sorted(places.items()):
    if ad.endswith("0000"):
        continue
    if o.get("climate"):                     # 已有人工内容，不插手
        continue
    v = prop.get(ad)
    if v:                                    # 本条目有自己的气候模板
        tmpl, cl = v["template"], dict(v["climate"])
    else:                                    # 退回父市模板，逐值标注
        pv = prop.get(ad[:4] + "00")
        if not pv:
            continue
        tag = CITY_NAME.get(ad[:4] + "00", "父市")
        tmpl = pv["template"]
        cl = {k: f"{val}（{tag}域值）" for k, val in pv["climate"].items()}
    by_city.setdefault(ad[:4] + "00", {})[ad] = {"climate": cl, "tmpl": tmpl}

for city, items in sorted(by_city.items()):
    L = [f'# content_{city}_climate.py — 由 _14_gen_climate_content.py 生成，勿手改',
         '# 数据源：中文维基 {{Weather box}}，Template:<市>气候数据（S2）',
         'CONTENT = {']
    for ad, v in sorted(items.items()):
        L.append(f'    "{ad}": {{')
        L.append(f'        "_climate_template": {json.dumps(v["tmpl"], ensure_ascii=False)},')
        L.append('        "climate": {')
        for k, val in v["climate"].items():
            L.append(f'            {json.dumps(k, ensure_ascii=False)}: {json.dumps(val, ensure_ascii=False)},')
        L.append('        },')
        L.append('    },')
    L.append('}')
    dst = HERE / f"content_{city}_climate.py"
    dst.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"  {dst.name}: {len(items)} 条")
print("done")
