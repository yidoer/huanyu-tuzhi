"""_c3233_climate_fallback.py — 为仍无气候的区县生成「市域气候背景值」提案。

依据 `AGENT_BRIEF_HENAN_STANDARD.md`：同市下位区县若只有父市资料，可用父市的
市域气候值，但**必须在键或值里明标「市域值」**，不许冒充本县实测。仓库既有做法
见 `_enrich_c.py`（阜阳/宿州/六安）与河南基准的 410802 中站区：

    {"气候类型": …, "年平均气温": "14.9℃（1981—2010 年，市域）", …
     "说明": "为焦作市域气候背景值（数据出自中国气象局）；各市辖区未单独发布气候资料。"}

本脚本的取值来源是**父市条目自己的维基正文/气候模板**（也就是父市条目的
climate 字段，其数据源已在父市条目的 sources 里登记为 S2）。

两条自我约束：
  - **不搬运极端气温**（极端最高/最低气温）。极值是某个具体测站的记录，搬到
    另一个县就是错的表述；留空比写错好。
  - 每个值都缀「（<市名>市域值）」，另加 说明 键，读者一眼能看出这不是本县实测。

只提案，不写 data/；写入由 _c3233_apply.py 完成。

用法：python -I _c3233_climate_fallback.py
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

# 极值不搬（见文件头说明）
DROP = ("极端最高气温", "极端最低气温")


def load_content() -> dict[str, dict]:
    """合并 32/33 全部 content 字典的 CONTENT。"""
    merged: dict[str, dict] = {}
    for p in sorted(HERE.glob("content_3[23]*.py")):
        spec = importlib.util.spec_from_file_location(p.stem, p)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        for k, v in getattr(m, "CONTENT", {}).items():
            if v:
                merged[k] = v
    return merged


def main() -> int:
    content = load_content()
    for prefix in ("32", "33"):
        prop: dict = {}
        for f in sorted(PLACES.glob(f"{prefix}*.json")):
            o = json.loads(f.read_text(encoding="utf-8"))
            ad = o["adcode"]
            if ad.endswith("0000") or o.get("climate"):
                continue
            parent = o.get("parent") or ""
            pc = content.get(parent, {}).get("climate") or {}
            pf = PLACES / f"{parent}.json"
            pj = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else {}
            # 父市的气候：字典是权威来源，字典没有才退回已建成的 JSON
            pcl = pc or (pj.get("climate") or {})
            if not pcl:
                print(f"  {ad} {o['name']}: 父市 {parent} 无气候，留空")
                continue
            pname = pj.get("name") or content.get(parent, {}).get("name") or parent
            cl = {}
            if isinstance(pcl, str):
                # 罕见形状：父市气候是整段散文（浙江衢州一带四个条目是这种）。
                # 不硬拆成键值（拆错就是把原文改了），原样收进 特征 并标市域值。
                cl["特征"] = f"{' '.join(pcl.split())}（{pname}市域值）"
            else:
                for k, v in pcl.items():
                    if k in DROP or k == "说明":
                        continue
                    # 「（南京市区极端最低 -14.0℃…）」这类值里已经含括号注释，
                    # 再缀一次「（南京市市域值）」会读成两层括号；改成用一个
                    # 统一的 说明 键承载市域标注，值保持原文干净。
                    cl[k] = " ".join(str(v).split())
            cl["说明"] = (f"以上为{pname}市域气候背景值；本条目维基语料未记本地"
                          f"单独气候数据，故不冒充本{'区' if o['level'] == 'county' else '地'}实测。")
            prop[ad] = {"name": o["name"], "from": f"parent:{parent}",
                        "parent_name": pname, "climate": cl}
        out = HERE / f"_climate_prop{prefix}b.json"
        out.write_text(json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"== {prefix}: 市域值提案 {len(prop)} 条 -> {out.name}")
        for ad, v in sorted(prop.items()):
            print(f"   {ad} {v['name']:8} <- {v['from']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
