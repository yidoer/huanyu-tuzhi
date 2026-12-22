"""dedupe_fragments.py — 同一 adcode 出现在多个片段时，只保留内容较丰富的一份

并行补写时同一个单位会被两条 lane 各写一遍（俄罗斯的 RU-SPE…RU-UD 就被
`batch-v-ru-e` 与 `batch-w-ru` 各写了一次）。`merge_europe_content.py` 按文件名
顺序合并，后写的**静默覆盖**先写的，于是最终留下的可能是较差的那份。

本脚本按「信息量」打分挑出较好的版本，写进**文件名排序靠后**的那个片段，
并从其余片段里删掉该键——这样无论合并顺序如何，结果都确定且是较优的那份。

打分只看字段的体积与条数，不看内容质量：
summary/history/layout/customs 的字数 + 列表字段的条数 + stats/climate 的键数。

用法：
    uv run python dedupe_fragments.py --dry
    uv run python dedupe_fragments.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "tools" / "_europe_content"


def score(frag: dict) -> int:
    n = sum(len(frag.get(k) or "") for k in ("summary", "history", "layout", "customs"))
    n += sum(len(frag.get(k) or []) for k in
             ("timeline", "sights", "people", "heritage", "foods", "images"))
    n += len(frag.get("stats") or {}) + len(frag.get("climate") or {})
    return n


def main() -> int:
    ap = argparse.ArgumentParser(description="去重欧洲内容片段")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    files = sorted(SRC.glob("batch-*.json"))
    data: dict[str, dict] = {}
    for f in files:
        try:
            data[f.name] = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"✗ {f.name} 解析失败：{e}", file=sys.stderr)
            return 1

    where: dict[str, list[str]] = {}
    for name, d in data.items():
        for k in d:
            where.setdefault(str(k), []).append(name)

    dups = {k: v for k, v in where.items() if len(v) > 1}
    if not dups:
        print("没有重复 adcode")
        return 0

    # 目标文件：文件名排序靠后的那个（合并顺序上它本来就会赢，直接让它赢在内容上）
    for code, names in sorted(dups.items()):
        names = sorted(names)
        best_name = max(names, key=lambda n: score(data[n][code]))
        dest = names[-1]
        best = data[best_name][code]
        losers = [n for n in names if n != dest]
        print(f"{code}: 取 {best_name}（分 {score(best)}）→ 写入 {dest}，从 {', '.join(losers)} 删除")
        data[dest][code] = best
        for n in losers:
            data[n].pop(code, None)

    if not args.dry:
        for name, d in data.items():
            (SRC / name).write_text(
                json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"\n{'（dry）' if args.dry else ''}处理 {len(dups)} 个重复 adcode")
    return 0


if __name__ == "__main__":
    sys.exit(main())
