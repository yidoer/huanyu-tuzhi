"""_lane_climate_inline.py — 补上**写在条目正文里**的 {{Weather box}}。

`_climate_from_template.py` 只认 `{{XX气候数据}}` 这种 **transclude** 形式
（正文里只有一句模板调用，数字在 Template: 页里）。但有些条目把整张
{{Weather box}} 直接写在正文里，例如上海：

    |location = 上海市气候数据 ([[徐汇区]])，（1991-2020年平均…）

这类条目对前者是**完全隐形**的：扫描 `{{XX气候数据}}` 命中 0 条，于是
_lane_gen_content.py 判定「无气候来源」——实测 31/12/46 的提案数为 0，而
310000/310104/… 共 8 个文件里明明有 Weather box。这不是「没有数据」，是
抓取口径漏了一类。本脚本把正文里的 box 也解析出来，并入同一份提案。

解析函数直接复用 `_climate_from_template.py` 的 parse_box/build_climate，
不另写一份（免得两处口径分叉）。那几个函数在该模块里，而该模块顶层 import
了 crawl4ai，故本脚本要用 crawl4ai 的解释器跑（不需要联网）。

用法：D:/crawl4ai/.venv/Scripts/python.exe -I _lane_climate_inline.py [前缀...]
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki_cn"

LANE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45",
        "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65"]

BOX = re.compile(r"\{\{\s*[Ww]eather box", re.I)


def load_parser():
    spec = importlib.util.spec_from_file_location(
        "_cft", HERE / "_climate_from_template.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def boxes(text: str) -> list[str]:
    """正文里每个 {{Weather box …}} 的完整块（按花括号配平截取）。"""
    out = []
    for m in BOX.finditer(text):
        i, depth = m.start(), 0
        while i < len(text):
            if text.startswith("{{", i):
                depth += 1
                i += 2
                continue
            if text.startswith("}}", i):
                depth -= 1
                i += 2
                if depth == 0:
                    out.append(text[m.start():i])
                    break
                continue
            i += 1
    return out


def main() -> int:
    cft = load_parser()
    todo = [a for a in sys.argv[1:] if a.isdigit()] or LANE
    for prefix in todo:
        pp = HERE / f"_climate_prop_{prefix}.json"
        prop = json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {}
        added = 0
        for f in sorted(WIKI.glob(f"{prefix}*.txt")):
            ad = f.name[:6]
            text = f.read_text(encoding="utf-8", errors="ignore")
            blocks = boxes(text)
            if not blocks:
                continue
            # 一条目可能有多个 box（不同站点）；取字段最全的那个，不拼接，
            # 免得把两个站点的数字混成一个「本站实测」。
            best, best_cl = None, {}
            for b in blocks:
                cl = cft.build_climate(cft.parse_box(b))
                if len(cl) > len(best_cl):
                    best, best_cl = b, cl
            if not best_cl:
                continue
            if prop.get(ad):          # transclude 版优先，已经有的不覆盖
                continue
            loc = cft.parse_box(best)["period"]
            prop[ad] = {"name": f.name[7:-4],
                        "template": f"{f.name[7:-4]}条目内 {{Weather box}}"
                                    + (f"（{loc}）" if loc else ""),
                        "climate": best_cl}
            added += 1
        pp.write_text(json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{prefix}: 正文内 box 补充 {added} 条，提案合计 {len(prop)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
