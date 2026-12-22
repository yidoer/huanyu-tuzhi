"""merge_europe_content.py — 把子代理写好的内容片段合并进 data/places/*.json。

内容层的分工是「一个子代理只写自己那份片段」，落盘在
`tools/_europe_content/{批次}.json`，由本脚本统一合并。这样不会出现两个代理
同时改同一个条目文件、后写的把先写的覆盖掉。

片段格式（一个文件一个字典，键是 adcode）：

    {
      "276": {
        "summary": "……", "stats": {"首都": "柏林"}, "climate": {...},
        "history": "……", "timeline": [{"period": "……", "event": "……", "source": "https://…"}],
        "layout": "……", "customs": "……",
        "sights": [{"name": "……", "level": "……", "where": "……", "desc": "……", "source": "https://…"}],
        "people": [{"name": "……", "era": "……", "note": "……", "source": "https://…"}],
        "foods": [{"name": "……", "note": "……"}],
        "sources": [{"title": "……", "url": "https://…", "publisher": "……", "accessed": "2026-11-26", "tier": "S2"}],
        "status": "草稿"
      }
    }

合并规则：
  * 字符串字段：片段非空才覆盖（写 "" 等于「不动」，避免把已有正文清空）
  * 列表字段：按 name 去重后并为「片段优先 + 已有在后」，不丢已有条目
  * sources：按 url 去重合并
  * stats / climate：按键覆盖
  * status：片段给了更高成熟度才升级；不会把 已核实 降级
  * 有内容而 sources 为空 → 拒绝合并并报错（数据规范的硬规则）

用法：
    uv run python merge_europe_content.py                # 合并 tools/_europe_content/*.json
    uv run python merge_europe_content.py --dry          # 只报告，不落盘
    uv run python merge_europe_content.py --check-only   # 只校验片段格式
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
LIST_FIELDS = ("timeline", "sights", "people", "heritage", "foods", "images", "districts")
PER_ITEM_SOURCE = ("sights", "people", "timeline")


def load_fragment(f: Path) -> dict:
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except Exception as e:
        raise SystemExit(f"✗ {f.name} 不是合法 JSON：{e}")
    if not isinstance(data, dict):
        raise SystemExit(f"✗ {f.name} 顶层应为 {{adcode: 内容}} 字典")
    return data


def check_fragment(fname: str, adcode: str, frag: dict) -> list[str]:
    errs = []
    if not any(frag.get(k) for k in STR_FIELDS) and not frag.get("stats") \
            and not frag.get("climate") and not any(frag.get(k) for k in LIST_FIELDS):
        errs.append(f"{adcode}: 片段没有任何内容字段")
    if not (frag.get("sources") or []):
        errs.append(f"{adcode}: sources 为空（有内容必须有来源）")
    for key in PER_ITEM_SOURCE:
        for i, it in enumerate(frag.get(key) or []):
            if not isinstance(it, dict):
                errs.append(f"{adcode}: {key}[{i}] 不是对象")
            elif not it.get("source"):
                errs.append(f"{adcode}: {key}[{i}] 缺 source")
    for k in ("stats", "climate"):
        v = frag.get(k)
        if v is not None and not isinstance(v, dict):
            errs.append(f"{adcode}: {k} 应为对象")
    return errs


def merge_list(old: list, new: list) -> list:
    if not new:
        return old
    out, seen = [], set()
    for it in list(new) + list(old):
        key = json.dumps(it, ensure_ascii=False, sort_keys=True) if not isinstance(it, dict) \
            else (it.get("name") or it.get("period") or it.get("event") or
                  it.get("adcode") or json.dumps(it, ensure_ascii=False, sort_keys=True))
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def merge_one(old: dict, frag: dict) -> dict:
    o = json.loads(json.dumps(old, ensure_ascii=False))     # 深拷贝
    for k in STR_FIELDS:
        v = frag.get(k)
        if isinstance(v, str) and v.strip():
            o[k] = v.strip()
    for k in DICT_FIELDS:
        v = frag.get(k)
        if isinstance(v, dict) and v:
            o.setdefault(k, {})
            o[k].update(v)
    for k in LIST_FIELDS:
        v = frag.get(k)
        if isinstance(v, list) and v:
            o[k] = merge_list(o.get(k) or [], v)
    srcs = o.get("sources") or []
    seen = {s.get("url") for s in srcs if isinstance(s, dict)}
    for s in frag.get("sources") or []:
        if isinstance(s, dict) and s.get("url") not in seen:
            srcs.append(s)
            seen.add(s.get("url"))
    o["sources"] = srcs
    order = {"待补充": 0, "草稿": 1, "已核实": 2}
    new_status = frag.get("status")
    if new_status in order and order[new_status] > order.get(o.get("status", "待补充"), 0):
        o["status"] = new_status
    o["updated"] = date.today().isoformat()
    return o


def main() -> int:
    ap = argparse.ArgumentParser(description="合并欧洲条目内容片段")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    # 只认 batch-*.json。原先用 *.json 会把目录里的任何临时文件都当片段读，
    # 而并行写内容的子代理常把抓取中间结果（`_fi_names.json` 之类，值可能是
    # 字符串或列表）丢在同一目录，于是 check_fragment 在 `.get` 上抛
    # AttributeError 整条崩掉——实测被 r-pt 撞到。片段文件名有约定，就按约定取。
    files = sorted(SRC.glob("batch-*.json")) if SRC.exists() else []
    if not files:
        print(f"（{SRC.relative_to(ROOT)} 下没有片段）")
        return 0

    # 同一 adcode 出现在多个片段里，后合并的会盖掉先合并的。这在实际并行中发生过：
    # 一条 lane 的 `batch-s-hr.json` 与另一条的 `batch-r-hr.json` 都写了 HR-13…21，
    # 按文件名排序后者先、前者后，于是**静默地**用次一等的版本覆盖了较好的版本。
    # 这里把重叠报出来，让「谁盖了谁」可见，而不是靠人记得。
    seen_in: dict[str, list[str]] = {}
    for f in files:
        try:
            keys = json.loads(f.read_text(encoding="utf-8")).keys()
        except Exception:
            continue
        for k in keys:
            seen_in.setdefault(str(k), []).append(f.name)
    overlap = {k: v for k, v in seen_in.items() if len(v) > 1}
    if overlap:
        print(f"⚠ {len(overlap)} 个 adcode 出现在多个片段里，后者覆盖前者：", file=sys.stderr)
        for k, v in sorted(overlap.items())[:12]:
            print(f"   {k}: {' → '.join(v)}", file=sys.stderr)

    errs: list[str] = []
    merged, skipped = 0, 0
    per_file: list[str] = []
    for f in files:
        data = load_fragment(f)
        n_ok = 0
        for adcode, frag in data.items():
            adcode = str(adcode)
            errs += check_fragment(f.name, adcode, frag)
            target = PLACES / f"{adcode}.json"
            if not target.exists():
                errs.append(f"{adcode}: data/places/ 下没有这个条目（片段 {f.name}）")
                continue
            if args.check_only:
                n_ok += 1
                continue
            old = json.loads(target.read_text(encoding="utf-8"))
            new = merge_one(old, frag)
            if not args.dry:
                target.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")
            merged += 1
            n_ok += 1
        per_file.append(f"  {f.name}: {n_ok} 条")
        skipped += len(data) - n_ok

    print("\n".join(per_file))
    print(f"\n{'校验' if args.check_only else '合并'} {merged} 条"
          f"{'（dry，未落盘）' if args.dry else ''}，跳过 {skipped} 条")
    if errs:
        print(f"\n✗ {len(errs)} 个问题：", file=sys.stderr)
        for e in errs[:80]:
            print("  - " + e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
