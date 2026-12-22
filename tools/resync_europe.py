"""resync_europe.py — 让条目里由片段派生的字段与片段**完全一致**（含删除）

`merge_europe_content.py` 只做加法：字符串非空才覆盖、列表按 name 去重后并集。
这对增量补写是对的，但有一条它治不了的病：

    子代理先写了 A，合并进条目；之后它发现自己写错了、把 A 从片段里删掉，
    于是片段变干净了，条目里那条错的还在。**重跑合并也清不掉**——
    并集永远保留旧项。

实测就发生过：`EE-44` 里一条自译的「皮赫蒂察修道院」被删出片段后仍留在条目上，
而它的来源只是子代理自己的音译（违反「不音译」的硬规则）。

本脚本按「片段是派生字段的唯一真相」重算：对片段里出现的每个 adcode，
把 LIST_FIELDS 的列表**整体替换**为片段的版本（片段没有该字段则以空列表覆盖），
字符串字段同理，但**只碰片段声明过的字段**——没声明的字段（如骨架的 center、
districts、以及别的批次写的 stats）保持不动。`sources` 仍按 url 并集，
因为边界来源 S0 与正文来源 S2 都是对的，谁都不该删。

用法：
    uv run python resync_europe.py --dry     # 先看会改哪些条目
    uv run python resync_europe.py
    uv run python resync_europe.py --only EE-44,LU-EC
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
SRC = ROOT / "tools" / "_europe_content"

STR_FIELDS = ("summary", "history", "layout", "customs", "alias", "admin")
DICT_FIELDS = ("stats", "climate")
LIST_FIELDS = ("timeline", "sights", "people", "heritage", "foods")


def main() -> int:
    ap = argparse.ArgumentParser(description="按片段重算欧洲条目字段")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--only", help="只处理这些 adcode（逗号分隔）")
    args = ap.parse_args()
    only = {s.strip() for s in args.only.split(",")} if args.only else None

    files = sorted(SRC.glob("batch-*.json")) if SRC.exists() else []
    if not files:
        print("没有片段")
        return 0

    # 后写的片段覆盖先写的（按文件名排序，批次前缀有意设计成有序的）
    merged_frag: dict[str, dict] = {}
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"✗ {f.name} 解析失败：{e}", file=sys.stderr)
            return 1
        for adcode, frag in d.items():
            merged_frag[str(adcode)] = frag

    changed, missing = [], []
    for adcode, frag in sorted(merged_frag.items()):
        if only and adcode not in only:
            continue
        f = PLACES / f"{adcode}.json"
        if not f.exists():
            missing.append(adcode)
            continue
        old = json.loads(f.read_text(encoding="utf-8"))
        new = json.loads(json.dumps(old, ensure_ascii=False))

        for k in STR_FIELDS:
            if k in frag:
                v = frag[k]
                new[k] = v.strip() if isinstance(v, str) else ""
        for k in DICT_FIELDS:
            if k in frag:
                new[k] = dict(frag[k] or {})
        for k in LIST_FIELDS:
            if k in frag:
                new[k] = list(frag[k] or [])
        # sources 仍按 url 并集：骨架的 S0 边界来源必须留着
        srcs = new.get("sources") or []
        seen = {s.get("url") for s in srcs if isinstance(s, dict)}
        for s in frag.get("sources") or []:
            if isinstance(s, dict) and s.get("url") not in seen:
                srcs.append(s)
                seen.add(s.get("url"))
        new["sources"] = srcs

        order = {"待补充": 0, "草稿": 1, "已核实": 2}
        st = frag.get("status")
        if st in order and order[st] > order.get(new.get("status", "待补充"), 0):
            new["status"] = st

        if new != old:
            new["updated"] = date.today().isoformat()
            changed.append(adcode)
            if not args.dry:
                f.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")

    print(f"{'（dry）' if args.dry else ''}重算 {len(changed)} 条条目："
          f"{', '.join(changed[:20])}{' …' if len(changed) > 20 else ''}")
    if missing:
        print(f"片段有但条目不存在：{', '.join(missing)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
