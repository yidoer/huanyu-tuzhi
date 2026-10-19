"""_climate_fix_dead_urls.py — 修掉 climate 来源里的死链。

历史事故：早期生成层把 `_climate_template` 写成「<地名>条目内 {Weather box}（…）」，
引擎据此拼出 `https://zh.wikipedia.org/wiki/<地名>条目内_{Weather_box}…` ——这不是
真实存在的维基页面，是死链。气候表真正的数据出处是承载那个 {{Weather box}} 的
**条目本身**（本条目或父市条目），而多数条目的来源表里本来就有那个条目的 URL。

修法（AGENTS 硬规则 2：来源必须真实可达）：
  - 气候表取自**本条目**自己的 {{Weather box}}（<地名> == 条目名）：
    条目 URL 已在来源表里 → 直接删掉死链那条。
  - 取自**父市条目**的（<地名> != 条目名，9 个地级市的市辖区）：
    把死链那条**改写**成父市条目 URL，标题对齐「市域值」兜底来源的写法
    （build_province_city.py:432 的「<市> — 维基百科（气候数据来源）」）。
  - 只动 climate 相关的死链（条目内 {Weather box}），其他来源一律不碰。
  - 幂等：没有死链的条目原样跳过。

用法：python -I _climate_fix_dead_urls.py [--dry-run]
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = "https://zh.wikipedia.org/wiki/"
ACCESSED = "2026-10-14"

DEAD_MARK = "条目内 {Weather box}"
NAME_RE = re.compile(r"(.+?)条目内 \{Weather box\}")


def fix_file(f: pathlib.Path, dry: bool) -> str:
    o = json.loads(f.read_text(encoding="utf-8"))
    srcs = o.get("sources", [])
    dead = [s for s in srcs if DEAD_MARK in s.get("title", "") or DEAD_MARK in s.get("url", "")]
    if not dead:
        return ""
    changed = ""
    for d in dead:
        m = NAME_RE.search(d.get("title", "") + " " + d.get("url", ""))
        src_name = m.group(1).strip() if m else ""
        art_url = WIKI + src_name
        if src_name and src_name != o["name"]:
            # 父市条目的 Weather box：改写成真实条目 URL
            d["title"] = f"{src_name} — 维基百科（气候数据来源）"
            d["url"] = art_url
            changed = f"rewrite→{src_name}"
        else:
            # 本条目自己的 Weather box：条目 URL 已在来源表，删死链
            srcs.remove(d)
            changed = "drop"
    if not dry:
        f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
    return changed


def main() -> int:
    dry = "--dry-run" in sys.argv
    n_drop = n_rew = 0
    for f in sorted(PLACES.glob("*.json")):
        r = fix_file(f, dry)
        if r == "drop":
            n_drop += 1
        elif r.startswith("rewrite"):
            n_rew += 1
    print(f"死链清理：本条目删 {n_drop} 条，父市改写 {n_rew} 条"
          + ("（dry-run）" if dry else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
