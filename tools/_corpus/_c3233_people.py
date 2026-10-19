"""_c3233_people.py — 把 Category:XX人 提案并入 people，写入 content 字典。

提案来源 `_{32,33}_cat_proposal.json`（由 _cat_build.py 从维基分类成员 +
本人条目首段构建）。本脚本只做**筛查与落库**，不新增人选。

筛查规则（比提案生成时更严，因为提案只查了「籍贯里出现地名」）：
  - 同名地名的陷阱：`Category:通州人` 装的是**北京顺天府通州**的人，不是
    南通通州区。所以候选人的 note 必须能指回本条目所在的地级市或本省，
    否则丢弃（320612 的三个候选就是这样被挡下的）。
  - note 里若有「今……」（现代位置标注），要求「今」后面的文字落在本条目
    或父市之内；只在古代行政区划里同名、现代已划归他处的不收。
  - 每条仍带 source（本人维基条目 URL，提案里已算好）。
  - 只补 people 为空的条目；已有 people 的一律不动（那是语料提炼的成果）。

用法：
    python -I _c3233_people.py --dry-run
    python -I _c3233_people.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

PROV_TOKENS = {"32": ("江苏", "江蘇"), "33": ("浙江",)}

sys.path.insert(0, str(HERE))
from _c3233_apply import apply_field  # noqa: E402


def short(name: str) -> str:
    return re.sub(r"(市|区|县|縣|省)$", "", name)


def ambiguous_short_names() -> set[str]:
    """同名（短名）出现在**两个以上省**的区县名，如 通州区（江苏南通 / 北京）。

    这类名字下 `Category:通州人` 装的是北京顺天府通州的人，混进来一次就是一条
    错籍贯。对它们必须要求 note 里出现本条目父市或本省，才认。
    """
    by_short: dict[str, set[str]] = {}
    for f in PLACES.glob("*.json"):
        if len(f.stem) != 6 or not f.stem.isdigit():
            continue
        nm = json.loads(f.read_text(encoding="utf-8")).get("name") or ""
        if nm:
            by_short.setdefault(short(nm), set()).add(f.stem[:2])
    return {k for k, v in by_short.items() if len(v) > 1}


AMBIG = ambiguous_short_names()


def acceptable(note: str, name: str, parent_name: str, prov: str) -> bool:
    s, p = short(name), short(parent_name)
    segs = re.findall(r"今[^。，,；;]{0,24}", note)      # 现代位置标注片段
    anchored = any(s in g or p in g or any(t in g for t in PROV_TOKENS[prov])
                   for g in segs)
    anchored = anchored or p in note or any(t in note for t in PROV_TOKENS[prov])
    if s in AMBIG:
        return anchored          # 同名政区：只认父市/本省的锚
    return anchored or s in note


def clean(note: str) -> str:
    s = re.sub(r"\s+", " ", note).strip()
    if len(s) > 160:
        s = s[:160].rsplit("。", 1)[0] + "。"
    if s and not s.endswith(("。", "！", "？")):
        s += "。"
    return s


def main() -> int:
    dry = "--dry-run" in sys.argv
    for prefix in ("32", "33"):
        prop = json.loads((HERE / f"_{prefix}_cat_proposal.json").read_text(encoding="utf-8"))
        added = 0
        for ad, v in sorted(prop.items()):
            f = PLACES / f"{ad}.json"
            if not f.exists():
                continue
            o = json.loads(f.read_text(encoding="utf-8"))
            if o.get("people"):
                continue                       # 已有语料提炼的人，不覆盖
            pj = PLACES / f"{o.get('parent','')}.json"
            parent_name = (json.loads(pj.read_text(encoding="utf-8")).get("name")
                           if pj.exists() else "")
            people, kept = [], []
            for c in v["cand"]:
                if not acceptable(c["note"], o["name"], parent_name, prefix):
                    kept.append(f"    丢弃 {c['name']}（{c['note'][:46]}…）")
                    continue
                people.append({
                    "name": re.sub(r"\s*\([^)]*\)$", "", c["name"]).strip(),
                    "era": c["era"],
                    "note": clean(c["note"]),
                    "source": c["source"],
                })
                if len(people) >= 6:
                    break
            if not people:
                continue
            res = apply_field(ad, "people", people, dry)
            print(f"  {ad} {o['name']}: +{len(people)} 人 "
                  f"({', '.join(p['name'] for p in people)}) -> {res.split('：')[-1] if '：' in res else res}")
            for line in kept:
                print(line)
            added += len(people)
        print(f"== {prefix}: 拟并入 {added} 人")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
