# _fix_wiki_src.py — 把「来源标题等于条目名、但该裸名指向消歧义页/别处」的
# sources 改成正确的维基条目名。只改 title 和 url 两个字段，别的字段一律不动。
#
# 修的是引擎构建的 32/33/35/44：这些条目的 JSON 是 build_province_city.py 的产物，
# 而 TITLES 表已同步补好，所以下次重建也会得到同样的正确 URL——本脚本只是让**当前
# 工作区**立刻正确，不必等重建。
#
# 用法：python -I _fix_wiki_src.py [--dry-run]
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
PLACES = ROOT / "data" / "places"
WIKI = "https://zh.wikipedia.org/wiki/"

# adcode -> 正确维基条目名（与 build_province_city.py 的 TITLES 保持一致，
# 另加金门县：裸名是繁体重定向，来源其实正确，故**不修**）。
FIX = {
    "320106": "鼓楼区 (南京市)",
    "320302": "鼓楼区 (徐州市)",
    "350102": "鼓楼区 (福州市)",
    "320706": "海州区 (连云港市)",
    "330205": "江北区 (宁波市)",
    "330903": "普陀区 (舟山市)",
    "440111": "白云区 (广州市)",
    "350803": "永定区 (龙岩市)",
    "441502": "城区 (汕尾市)",
    "440309": "龙华区 (深圳市)",
    "320411": "新北区 (常州市)",
}


def main() -> int:
    dry = "--dry-run" in sys.argv
    n = 0
    for ad, title in FIX.items():
        f = PLACES / f"{ad}.json"
        if not f.exists():
            print(f"  ? {ad} 无条目")
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        name = o["name"]
        hit = 0
        for s in o.get("sources") or []:
            u = s.get("url", "")
            m = re.match(r"https://zh\.wikipedia\.org/wiki/(.+)$", u)
            if not m:
                continue
            if m.group(1) != name:
                continue                      # 不是按裸名拼出来的那条
            s["url"] = WIKI + title
            # 标题形如「鼓楼区 — 维基百科」，保留后缀，只换地名部分
            s["title"] = s.get("title", "").replace(name, title, 1) \
                if name in s.get("title", "") else f"{title} — 维基百科"
            hit += 1
        if not hit:
            print(f"  - {ad} {name} 未找到裸名来源，跳过")
            continue
        if not dry:
            f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
        print(f"  ✓ {ad} {name} -> {title}")
        n += 1
    print(f"{n} 条已修{'（预览）' if dry else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
