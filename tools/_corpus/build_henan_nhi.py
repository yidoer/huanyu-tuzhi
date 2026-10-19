"""build_henan_nhi.py — 河南省全国重点文物保护单位机械落库（v1，2026-10-14）。

背景：河南条目是早期建的，境内国保只落了约六成；`_tmp_hn_audit.py` 对账
（420 行名录 vs 落库 sight）显示 144 行完全未落库、22 行落库但 level 未标国保。
本脚本按 `build_province_city.py` 的机械层口径补齐，逻辑与该引擎一致：

  - 名录项 → 条目 sights：name 用名录正式名，level 为
    「全国重点文物保护单位（第N批，YYYY）」，desc 为「{era}；{category}。」，
    source 指向名录条目 [_corpus/_corpus/wiki/河南省境内的全国重点文物保护单位列表.wiki]；
  - 已存在的同名项（同名或基名相同）**跳过**，不覆盖既有内容层文字；
  - 既有项 name 相同但 level 未标国保的（对账里的「A 半落库」22 行）→ 只补
    写 level，保留原有 desc/source 不动；
  - 只在 41* 条目上作业，写前整文件 JSON 解析校验，写成幂等。

绝不编造：名录没有的一律不写；where 解析不出即报错退出（见 _hn_where_map.py）。

用法：
    uv run --project .. python -I build_henan_nhi.py --dry    # 只报告
    uv run --project .. python -I build_henan_nhi.py          # 落库
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

PROVINCE_BUCKET = "河南省"
LIST_TITLE = "河南省境内的全国重点文物保护单位列表"
LIST_URL = "https://zh.wikipedia.org/wiki/" + LIST_TITLE
ACCESSED = "2026-10-14"
BATCH_YEAR = {"1": "1961", "2": "1982", "3": "1988", "4": "1996",
              "5": "2001", "6": "2006", "7": "2013", "8": "2019"}


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def base_name(s: str) -> str:
    return re.split(r"[（(]", s or "")[0].strip()


def level_of(r: dict) -> str:
    lvl = "全国重点文物保护单位"
    b = r.get("batch") or ""
    y = BATCH_YEAR.get(b, "")
    if b and y:
        lvl += f"（第{b}批，{y}）"
    elif b:
        lvl += f"（第{b}批）"
    elif y:
        lvl += f"（{y}）"
    return lvl


def desc_of(r: dict) -> str:
    era = (r.get("era") or "").strip()
    cat = (r.get("category") or "").strip()
    return f"{era}；{cat}。" if (era or cat) else ""


def main() -> int:
    dry = "--dry" in sys.argv
    audit = load("_tmp_hn_audit")
    wmap = load("_hn_where_map")

    files = sorted(PLACES.glob("41*.json"))
    entries = {}
    for f in files:
        j = json.loads(f.read_text(encoding="utf-8"))
        entries[j["adcode"]] = (f, j)
    names = {j["name"]: ad for ad, (f, j) in entries.items()}

    rows = audit.register()
    by_ad: dict[str, list[dict]] = {}
    for r in rows:
        for nm in wmap.resolve(r["where"], set(names), PROVINCE_BUCKET):
            by_ad.setdefault(names[nm], []).append(r)

    added = upgraded = 0
    touched_files = []
    for ad, rs in sorted(by_ad.items()):
        f, j = entries[ad]
        sights = j.setdefault("sights", [])
        idx: dict[str, dict] = {}
        for s in sights:
            idx.setdefault(s.get("name", ""), s)
            idx.setdefault(base_name(s.get("name", "")), s)
        dirty = False
        for r in rs:
            lvl = level_of(r)
            hit = idx.get(r["name"]) or idx.get(base_name(r["name"]))
            if hit is not None:
                cur = (hit.get("level") or "").strip()
                if "全国重点文物保护单位" in cur:
                    continue                      # 已标国保，不动
                if cur and "世界文化遗产" in cur:
                    # 双料身份：保留世遗，另起一段写国保批次，不丢信息
                    hit["level"] = f"{cur}；{lvl}"
                    upgraded += 1
                    dirty = True
                elif cur:
                    hit["level"] = lvl             # 旧标为省保/空 → 以名录为准改写
                    upgraded += 1
                    dirty = True
                else:
                    hit["level"] = lvl
                    upgraded += 1
                    dirty = True
                continue
            item = {
                "name": r["name"],
                "level": lvl,
                "where": r.get("where") or "",
                "desc": desc_of(r),
                "source": LIST_URL,
            }
            sights.append(item)
            idx[item["name"]] = item
            idx.setdefault(base_name(item["name"]), item)
            added += 1
            dirty = True
        if dirty and not dry:
            f.write_text(json.dumps(j, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
            touched_files.append(f.name)

    print(f"名录行 {len(rows)}；涉及条目 {len(by_ad)}")
    print(f"新增 sights：{added}")
    print(f"补写 level：{upgraded}")
    print(f"写入文件：{len(touched_files)}" + ("（dry-run，未写盘）" if dry else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
