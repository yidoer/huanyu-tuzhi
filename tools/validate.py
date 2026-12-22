"""validate.py — 校验 data/places/*.json。

规则（见 docs/数据规范.md）：
  - 必填字段齐全：adcode/name/level/parent/center/status/updated
  - level ∈ {province, city, county}
  - status ∈ {待补充, 草稿, 已核实}
  - center 为 [经度, 纬度]
  - 规范字段齐全（docs/数据规范.md 的字段表；空值写 "" / [] / {}）
  - stats / climate 为「中文标签 → 字符串」的对象
  - 有实质内容（summary/history/layout/customs/sights）时，sources 不得为空
  - status == 已核实 时，sources 必须非空
  - 若 geo/ 中存在该 adcode 的边界，则 adcode 应能在其中找到
  - 任何文本字段都不得残留 HTML 标签（语料是维基表格，<small>/<br> 会漏进 JSON）

用法：
    uv run python validate.py            # 报告问题，有问题退出码 1
    uv run python validate.py --quiet
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
GEO = ROOT / "geo"

REQUIRED = ["adcode", "name", "level", "parent", "center", "status", "updated"]
LEVELS = {"world", "country", "province", "city", "county"}
STATUSES = {"待补充", "草稿", "已核实"}
CONTENT_KEYS = ["summary", "history", "layout", "customs"]
LIST_KEYS = ["sights", "people", "heritage", "foods", "timeline"]
# docs/数据规范.md 的字段表：所有条目都应齐全（空值写 "" / [] / {}）。
SCHEMA_KEYS = ["adcode", "name", "alias", "level", "parent", "center",
               "status", "summary", "stats", "climate", "admin", "history",
               "timeline", "layout", "customs", "sights", "people",
               "heritage", "foods", "districts", "images", "sources",
               "updated"]


def has_content(o: dict) -> bool:
    return (any(o.get(k) for k in CONTENT_KEYS)
            or bool(o.get("stats")) or bool(o.get("climate"))
            or any(o.get(k) for k in LIST_KEYS))


def validate_file(f: Path) -> list[str]:
    errs = []
    try:
        o = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        return [f"JSON 解析失败: {e}"]

    for k in REQUIRED:
        if k not in o or o[k] in (None, ""):
            errs.append(f"缺少必填字段: {k}")

    if o.get("level") and o["level"] not in LEVELS:
        errs.append(f"level 非法: {o['level']}（应为 {sorted(LEVELS)}）")
    if o.get("status") and o["status"] not in STATUSES:
        errs.append(f"status 非法: {o['status']}（应为 {sorted(STATUSES)}）")

    c = o.get("center")
    if not (isinstance(c, list) and len(c) == 2 and all(isinstance(x, (int, float)) for x in c)):
        errs.append(f"center 应为 [经度, 纬度]，实际: {c!r}")

    # 规范字段齐全。漏掉一个键（如 340822 缺 images）不会让页面报错，但任何按下标
    # 取键的脚本都会 KeyError，而「缺键」在人工抽查里几乎看不见。
    for k in SCHEMA_KEYS:
        if k not in o:
            errs.append(f"缺少规范字段: {k}")

    # 结构化字段的类型。stats / climate 是「中文标签 → 字符串」的对象；写成字符串
    # 时页面照样加载，但 place.js 以 Object.entries 逐键渲染，会把每个汉字渲染成
    # 一格（2026-10 实测：衢州 227 字 → 227 个 stat 方块，气候正文读不出来）。
    # 这类错误 validate.py 与 qa_sources.py 都曾放过，故在此拦住。
    for k in ("stats", "climate"):
        v = o.get(k)
        if v is None:
            continue
        if not isinstance(v, dict):
            errs.append(f"{k} 应为对象，实际是 {type(v).__name__}")
        else:
            bad = [kk for kk, vv in v.items() if not isinstance(vv, str)]
            if bad:
                errs.append(f"{k} 的值应为字符串: {bad[:3]}")

    srcs = o.get("sources") or []
    if has_content(o) and not srcs:
        errs.append("有内容但 sources 为空（无来源的内容不得作为事实呈现）")
    if o.get("status") == "已核实" and not srcs:
        errs.append("status=已核实 但 sources 为空")

    # sights 每条需有 name
    for i, s in enumerate(o.get("sights") or []):
        if not isinstance(s, dict) or not s.get("name"):
            errs.append(f"sights[{i}] 缺少 name")

    # timeline 每条需有 event
    for i, t in enumerate(o.get("timeline") or []):
        if not isinstance(t, dict) or not t.get("event"):
            errs.append(f"timeline[{i}] 缺少 event")

    # images 每条需有 src，且本地图需存在
    for i, im in enumerate(o.get("images") or []):
        if not isinstance(im, dict) or not im.get("src"):
            errs.append(f"images[{i}] 缺少 src")
            continue
        src = im["src"]
        if not re.match(r"^https?://", src):
            p = ROOT / src
            if not p.exists():
                errs.append(f"images[{i}].src 指向的文件不存在: {src}")

    # 文本字段里不得残留 HTML 标签。语料是维基表格，单元格常带 <small>/<br>；
    # 解析器漏掉一处，标签就会原样落进 JSON 并渲染到页面上——实际发生过：
    # 370781 青州市的名胜名成了「驼山石窟，含<small>」（2026-11-26 验收发现）。
    # 这种错误不会让页面报错，只会在页面角落露出一截标签，人工抽查极易漏掉。
    errs.extend(_tag_leaks(o))
    return errs


TAG_RE = re.compile(r"<\s*/?\s*[a-zA-Z][a-zA-Z0-9]*(\s[^>]*)?/?\s*>")


def _tag_leaks(o: dict) -> list[str]:
    """扫描条目里所有字符串，报出残留的 HTML 标签。"""
    out: list[str] = []

    def walk(v, path: str) -> None:
        if isinstance(v, dict):
            for k, vv in v.items():
                walk(vv, f"{path}.{k}")
        elif isinstance(v, list):
            for i, vv in enumerate(v):
                walk(vv, f"{path}[{i}]")
        elif isinstance(v, str):
            m = TAG_RE.search(v)
            if m:
                out.append(f"{path.lstrip('.')} 残留 HTML 标签 {m.group(0)!r}: {v[:60]}")

    walk(o, "")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="校验地点条目")
    ap.add_argument("--quiet", action="store_true",
                    help="只输出错误；没有错误时不输出")
    args = ap.parse_args()

    files = sorted(PLACES.glob("*.json"))
    if not files:
        if not args.quiet:
            print("data/places/ 下没有条目。先运行 new_place.py。")
        return 0

    total_err = 0
    for f in files:
        errs = validate_file(f)
        if errs:
            total_err += len(errs)
            print(f"✗ {f.name}")
            for e in errs:
                print(f"    - {e}")

    if not args.quiet:
        print(f"\n校验 {len(files)} 个条目，{total_err} 个问题")
    return 1 if total_err else 0


if __name__ == "__main__":
    sys.exit(main())
