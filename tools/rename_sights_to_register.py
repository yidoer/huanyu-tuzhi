"""rename_sights_to_register.py — 把名胜名改成名录里的正式名称。

验收（2026-11-26）时 `audit_new_provinces.py` 报了 20 项「自称国保但名录无」。
逐条查过：**没有一条是编造**，都是同一处国保在条目里用了别名/简称/合并写法，
与湖北省国保名录或陕西省国保名录的正式名称对不上。本脚本只处理其中「一对一
改名」的部分；合并写法（「甲、乙、丙」塞进一条）不在本脚本处理范围。

每一条映射都能在对应省份的《境内的全国重点文物保护单位列表》里查到正式名，
映射写死在下面的 RENAME 里，不做猜测；对不上的宁可不改。

用法：
    uv run python rename_sights_to_register.py            # 只报告
    uv run python rename_sights_to_register.py --apply
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"

# (adcode, 条目里的写法) -> 名录正式名
RENAME = {
    ("610100", "西安钟楼"): "西安钟楼、鼓楼",
    ("610122", "公王岭蓝田猿人遗址"): "蓝田猿人遗址",
    ("610482", "开元寺塔（彬县塔）"): "彬县开元寺塔",
    ("610526", "唐桥陵"): "桥陵",
    ("610526", "唐泰陵"): "泰陵",
    ("610626", "吴起革命旧址"): "吴旗革命旧址",
    ("610723", "蔡伦墓"): "蔡伦墓和祠",
    ("610725", "武侯祠"): "勉县武侯祠",
}


def main() -> int:
    apply = "--apply" in sys.argv[1:]
    done = 0
    for (ac, old), new in sorted(RENAME.items()):
        p = PLACES / f"{ac}.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        hit = [s for s in d.get("sights") or [] if (s.get("name") or "") == old]
        if not hit:
            print(f"  跳过 {ac} {old}：条目里没有这个名字")
            continue
        if any((s.get("name") or "") == new for s in d["sights"]):
            print(f"  跳过 {ac} {old}：已有同名记录「{new}」")
            continue
        for s in hit:
            s["name"] = new
        done += len(hit)
        print(f"  {ac}: {old} -> {new}")
        if apply:
            p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    print(("[APPLY] " if apply else "[DRY] ") + f"改名 {done} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())