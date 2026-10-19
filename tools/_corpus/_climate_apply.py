"""_climate_apply.py — 把 _climate_prop_{prefix}.json 的提案写回条目。

规则：
  - 只补**空的** climate，已有非空的一律不动（避免覆盖人工润色过的写法）。
  - 省级条目（xx0000）的气候模板若是省会数据，会与省会条目同值；河南基准里
    省级 climate 也是 prose 描述，故省级**跳过**，只补市/县。
  - 同时把该气候模板作为 S2 来源追加到 sources（模板是条目气候表的数据源）。
  - 幂等：重复运行不重复追加来源。

用法：python -I _climate_apply.py 32 33 34 42 44
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
ACCESSED = "2026-10-14"


def apply(prefix: str, dry: bool) -> int:
    prop = json.loads((HERE / f"_climate_prop_{prefix}.json").read_text(encoding="utf-8"))
    n = 0
    for ad, v in sorted(prop.items()):
        if ad.endswith("0000"):
            continue                      # 省级条目跳过（模板是省会数据）
        f = PLACES / f"{ad}.json"
        if not f.exists():
            print(f"  {ad} 无条目文件，跳过")
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("climate"):
            continue                      # 已有气候，不动
        cl = v["climate"]
        if not cl:
            continue
        if dry:
            print(f"  [{ad}] {o['name']} 将补 {list(cl)}")
            n += 1
            continue
        o["climate"] = cl
        # 追加模板来源。条目内嵌气象表（template 含「条目内」）拼不出真实模板页，
        # 出处在承载它的条目（本条目或父市条目）——用那个条目 URL，别造死链。
        # 注意：本条目自己的气象表不需要新来源（条目 URL 引擎必已挂上），
        # 但 climate 写入**仍要执行**，不能在这里 continue。
        srcs = o.setdefault("sources", [])
        tpl = v["template"]
        if "条目内" in tpl:
            m = re.match(r"(.+?)条目内", tpl)
            src_name = (m.group(1).strip() if m else o["name"])
            if src_name and src_name != o["name"]:
                art_url = ("https://zh.wikipedia.org/wiki/"
                           + src_name.replace(" ", "_"))
                if not any(s.get("url") == art_url for s in srcs):
                    srcs.append({
                        "title": f"{src_name} — 维基百科（气候数据来源）",
                        "url": art_url,
                        "publisher": "维基百科（中文）",
                        "accessed": ACCESSED,
                        "tier": "S2",
                    })
        else:
            tpl_url = ("https://zh.wikipedia.org/wiki/"
                       + tpl.replace(" ", "_"))
            if not any(s.get("url") == tpl_url for s in srcs):
                srcs.append({
                    "title": f"{o['name']}气候数据（维基共享气象模板）",
                    "url": tpl_url,
                    "publisher": "维基百科（中文）",
                    "accessed": ACCESSED,
                    "tier": "S2",
                })
        f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        n += 1
        print(f"  ✓ [{ad}] {o['name']} {list(cl)}")
    print(f"{prefix}: {n} 条补入 climate")
    return n


def main() -> int:
    args = sys.argv[1:]
    dry = "--dry-run" in args
    for a in [x for x in args if not x.startswith("-")]:
        apply(a, dry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
