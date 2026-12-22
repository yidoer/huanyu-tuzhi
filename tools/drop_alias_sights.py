"""drop_alias_sights.py — 删掉与名录正名并存的别名记录。

`rename_sights_to_register.py` 处理的是「只有别名、没有正名」的情况；
本脚本处理相反的情况：条目里**同时**有正名与别名两条，指向同一处国保
（如 610100 既有「西安钟楼、鼓楼」又有「西安钟楼」）。页面上会把同一处
名胜显示两次，且别名那条的来源往往是维基条目正文而非名录。

只删别名、保留正名那一条；两条的来源不同也不合并，宁可少一条不编造。

用法：
    uv run python drop_alias_sights.py            # 只报告
    uv run python drop_alias_sights.py --apply
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"

# (adcode, 别名) -> 必须已存在的正名
ALIAS = {
    ("610100", "西安钟楼"): "西安钟楼、鼓楼",
    ("610103", "西安碑林"): None,          # 正名在父市 610100 桶，不删
    ("610122", "公王岭蓝田猿人遗址"): "蓝田猿人遗址",
    ("610482", "开元寺塔（彬县塔）"): "彬县开元寺塔",
    ("610526", "唐桥陵"): "桥陵",
    ("610626", "吴起革命旧址"): "吴旗革命旧址",
    ("610723", "蔡伦墓"): "蔡伦墓和祠",
    ("610725", "武侯祠"): "勉县武侯祠",
}


def main() -> int:
    apply = "--apply" in sys.argv[1:]
    done = 0
    for (ac, alias), canon in sorted(ALIAS.items()):
        if canon is None:
            continue
        p = PLACES / f"{ac}.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        names = [(s.get("name") or "") for s in d.get("sights") or []]
        if canon not in names or alias not in names:
            print(f"  跳过 {ac} {alias}：正名/别名不全（canon={canon in names}, alias={alias in names}）")
            continue
        d["sights"] = [s for s in d["sights"] if (s.get("name") or "") != alias]
        done += 1
        print(f"  {ac}: 删除别名「{alias}」，保留正名「{canon}」")
        if apply:
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    print(("[APPLY] " if apply else "[DRY] ") + f"删除 {done} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())