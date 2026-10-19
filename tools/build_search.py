"""build_search.py — 扫描 data/places/ 生成 data/search.json（站内检索索引）。

为什么是构建期产物：3299 个条目、约 3 万个实体，浏览器端要检的不只是地点名，
还有名胜/名人/非遗/饮食与简介正文。这些内容散在 3299 个 JSON 里，客户端只能
全量拉一遍才能建索引——那是 60 MB 起步。构建期压成一份约 2 MB 的单文件、
首次打开检索框时才取，是唯一合理的形态。

拼音是**补充**而非替代：多音字取默认读音（「重庆」→ chong qing、「厦门」→
xia men 由 pypinyin 的词库处理，但「长」「重」这类孤立字仍可能取错）。因此
search.js 的排序里，中文原名命中永远压过拼音命中——拼音只用来接住「打不出
汉字」这一种场景。

用法：
    uv run python build_search.py            # 生成
    uv run python build_search.py --check    # 校验产物是否与数据一致（CI 用）
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from pypinyin import Style, lazy_pinyin

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
OUT = ROOT / "data" / "search.json"

# 正文检索的截断长度。**这是一处明确的取舍，不是「全字段」**：简介整段收，
# 沿革/布局/风俗各取开头一小段。四个板块的完整正文合计 5.3 MB 纯文本，包成
# JSON 后约 6 MB（gzip 约 2.5 MB），而收益只落在「记得某句话后半截」这一种
# 长尾查询上——实体名（2.9 万个）与地点名已经覆盖了绝大多数检索意图。
# 代价是：正文中段的句子搜不到。产品说明里必须照此写，不能宣称「全文检索」。
PROSE_SUMMARY = 200
PROSE_FIELD = 120
PROSE_TOTAL = 360

# 结构化列表 → 分类标签。分类名直接用于结果分组，改这里要同步 search.js 的
# GROUP_LABEL（找不到标签时退化为分类原文，不会渲染成空白）。
ITEM_FIELDS = [
    ("sights", "sight"),
    ("people", "person"),
    ("heritage", "heritage"),
    ("foods", "food"),
]

_KEEP = re.compile(r"[a-z0-9]+")


def pinyin_pair(text: str) -> tuple[str, str]:
    """→ (全拼, 首字母)，都只保留 a-z0-9。

    非汉字（括号、间隔号、拉丁字母）由 pypinyin 原样透传，这里统一滤掉，
    免得「黄帝（轩辕氏）」的拼音里混进一堆符号把产物撑大。
    """
    if not text:
        return "", ""
    full = "".join(lazy_pinyin(text, style=Style.NORMAL)).lower()
    initials = "".join(lazy_pinyin(text, style=Style.FIRST_LETTER)).lower()
    return "".join(_KEEP.findall(full)), "".join(_KEEP.findall(initials))


def clip(text: str, n: int) -> str:
    text = (text or "").strip()
    return text[:n]


def prose_of(o: dict) -> str:
    """条目正文的可检文本。只取开头若干字，理由见 PROSE_SUMMARY 注释。"""
    parts = [clip(o.get("summary"), PROSE_SUMMARY)]
    for key in ("history", "layout", "customs"):
        seg = clip(o.get(key), PROSE_FIELD)
        if seg:
            parts.append(seg)
    joined = "".join(p for p in parts if p)
    return joined[:PROSE_TOTAL]


def build() -> dict:
    places: list[list] = []
    items: list[list] = []
    prose: list[list] = []

    for f in sorted(PLACES.glob("*.json")):
        try:
            o = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"  ✗ {f.name}: {e}", file=sys.stderr)
            continue

        ad = str(o.get("adcode") or f.stem)
        name = o.get("name") or f.stem
        alias = o.get("alias") or ""

        # 地点名的拼音把别称一并算进去：搜「yincheng」应当能找到平顶山（鹰城）。
        py, pys = pinyin_pair(name + (alias or ""))
        places.append([ad, name, alias, py, pys])

        for field, kind in ITEM_FIELDS:
            for it in (o.get(field) or []):
                if not isinstance(it, dict):
                    continue
                nm = (it.get("name") or "").strip()
                if not nm:
                    continue
                ipy, ipys = pinyin_pair(nm)
                items.append([ad, kind, nm, ipy, ipys])

        txt = prose_of(o)
        if txt:
            prose.append([ad, txt])

    return {"v": 1, "places": places, "items": items, "prose": prose}


def dumps(payload: dict) -> str:
    # 紧凑输出（无 indent、无空格）+ 字面 UTF-8：产物要省字节，且 diff 时
    # 中文可读。不加时间戳——否则 --check 每次都判定「过期」。
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"


def main() -> int:
    check = "--check" in sys.argv[1:]
    payload = build()
    text = dumps(payload)

    if check:
        if not OUT.exists():
            print(f"✗ {OUT.relative_to(ROOT)} 不存在，请先运行 build_search.py", file=sys.stderr)
            return 1
        if OUT.read_text(encoding="utf-8") != text:
            print(
                f"✗ {OUT.relative_to(ROOT)} 与 data/places/ 不一致，"
                "请重新运行 build_search.py 并提交产物",
                file=sys.stderr,
            )
            return 1
        print(
            f"✓ {OUT.relative_to(ROOT)} 已是最新"
            f"（{len(payload['places'])} 地点 / {len(payload['items'])} 实体 / "
            f"{len(payload['prose'])} 正文）"
        )
        return 0

    OUT.write_text(text, encoding="utf-8")
    kb = len(text.encode("utf-8")) / 1024
    print(
        f"✓ {len(payload['places'])} 地点 · {len(payload['items'])} 实体 · "
        f"{len(payload['prose'])} 条正文 → {OUT.relative_to(ROOT)}（{kb:.0f} KB）"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
