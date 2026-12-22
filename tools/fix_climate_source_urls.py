"""fix_climate_source_urls.py — 修掉 328 条「不存在的维基来源 URL」。

背景
----
生成层填气候时，把维基条目里 transclude 的 {{Weather box}} 当成独立来源登记，
URL 却是**机械拼出来的**：`https://zh.wikipedia.org/wiki/{地名}条目内_{Weather_box}（…）`。
这个页面在维基上不存在（实测 404），也就是说 sources 里那一条是**编造出来的引用**，
违反 AGENTS.md 硬规则 1（不许编造）与规则 2（来源必须真实可核）。

本脚本只做一件事：把这条假引用换成**真实存在的**维基条目 URL，或直接删掉。

  * 标题前缀 == 条目自己名字 → 引用应为该条目自己的维基条目；
    该名字在多个省重复出现（如「朝阳区」北京/吉林）时**不替换、直接删除**，因为
    裸名字在维基上是消歧义页，换上去等于制造第二种错误。宁可删掉不实的引用。
  * 标题前缀 == 父市名字 → 气候取自父市（「市域值」），引用应为父市的维基条目。

另外处理一条**内容**污染（不是引用问题）：220104 长春市朝阳区 的 climate 与
110105 北京市朝阳区 逐字相同（一月均温 −3℃、年均 12.9℃），而它的本地语料里
根本没有气候段落。这是同名条目串数据，按「宁可留空」原则**清空该条 climate**。

用法：
    uv run python fix_climate_source_urls.py            # 只报告，不改文件
    uv run python fix_climate_source_urls.py --apply    # 落盘
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
WIKI = "https://zh.wikipedia.org/wiki/"

FAKE = re.compile(r"条目内_|Weather_box")
# 内容污染：同名跨省且气候块逐字相同，而本地语料无气候段落
CONTAMINATED = {"220104"}


def main() -> int:
    apply = "--apply" in sys.argv[1:]

    entries: dict[str, dict] = {}
    for f in sorted(PLACES.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        entries[str(d["adcode"])] = d

    # 名字 -> 出现过的省份前缀（用于判断是否同名跨省）
    name_provs: dict[str, set[str]] = {}
    for ac, d in entries.items():
        name_provs.setdefault(d.get("name") or "", set()).add(ac[:2])

    stats = Counter()
    touched = 0
    for ac, d in sorted(entries.items()):
        changed = False
        srcs = d.get("sources") or []
        keep = []
        for s in srcs:
            url = s.get("url") or ""
            if not FAKE.search(url):
                keep.append(s)
                continue
            title = (s.get("title") or "").replace(" — 维基百科模板", "")
            m = re.match(r"^(.+?)条目内", title)
            art = m.group(1) if m else ""
            parent = d.get("parent") or ""
            pname = (entries.get(parent) or {}).get("name") or ""
            if art and art == pname:
                new_url = WIKI + art
                new_title = f"{art} — 维基百科（气候数据来源）"
                stats["改指父市条目"] += 1
            elif art and art == (d.get("name") or ""):
                if len(name_provs.get(art, set())) > 1:
                    stats["同名跨省，删除"] += 1
                    keep = keep            # 丢弃这条
                    changed = True
                    continue
                new_url = WIKI + art
                new_title = f"{art} — 维基百科（气候数据）"
                stats["改指本条目"] += 1
            else:
                stats["认不出前缀，删除"] += 1
                changed = True
                continue
            if any((x.get("url") or "") == new_url for x in keep):
                stats["已有同 URL，删除重复"] += 1
                changed = True
                continue
            keep.append({**s, "url": new_url, "title": new_title})
            changed = True
        if changed:
            d["sources"] = keep
            touched += 1

        if ac in CONTAMINATED and d.get("climate"):
            d["climate"] = {}
            stats["清空被串数据的 climate"] += 1
            changed = True

        if changed and apply:
            json.dump(d, open(PLACES / f"{ac}.json", "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            (PLACES / f"{ac}.json").write_text(
                json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(("[APPLY] " if apply else "[DRY] ") + "涉及条目 " + str(touched))
    for k, v in stats.most_common():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())