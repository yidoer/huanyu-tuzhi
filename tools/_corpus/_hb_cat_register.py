"""把 _hb_cat_proposal.json 落成登记表 _index/hubei_people_by_category.json。

格式与 shandong_people_by_category.json 一致：{adcode: {place, cat, people:[...]}}。
audit_hubei_fabrication.py 认这条回溯路径——条目的维基条目指向 Category:<地名>人，
其成员即该地名人，籍贯由其本人条目首段自述。
"""
import json, pathlib

HERE = pathlib.Path(__file__).resolve().parent
prop = json.loads((HERE / "_hb_cat_proposal.json").read_text(encoding="utf-8"))
out = {}
for ad, v in prop.items():
    out[ad] = {"place": v["place"], "cat": v["cat"],
               "people": [{"name": c["name"], "era": c["era"], "note": c["note"],
                           "source": c["source"]} for c in v["cand"]]}
(HERE / "_index" / "hubei_people_by_category.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("登记表条目", len(out), "人物", sum(len(v["people"]) for v in out.values()))
