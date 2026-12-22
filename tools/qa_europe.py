"""qa_europe.py — 欧洲区验收（结构、溯源、边界一致性、中文名覆盖）

`validate.py` 只看单条目字段是否合法，看不到「条目与边界对不上」这类跨文件问题；
`qa_sources.py` 只看市/县层的逐条 source。本脚本补上欧洲区特有的四类断言：

  1. **层级链完整**：国家 parent 必须是 world；一级 parent 必须是欧洲国家条目；
     二级 parent 必须是一级政区。断链会让面包屑凭空长出「世界 › 德国 › …」。
  2. **条目与几何一一对应**：每个一级/二级条目都必须在自己父级的 `geo/{parent}.json`
     里有一块要素，反之亦然。历史遗留的孤儿条目（同名单位撞键、源数据修订）
     会在这里现形——它出现在下辖清单里，却画不出来、点不进去。
  3. **溯源**：有正文就必须有 sources；sights / people / timeline 逐条带 source；
     status 不得在只有 S2 来源时标「已核实」。
  4. **中文名覆盖**：按国统计一级政区的中文名比例，把「取不到中文名就保留官方
     原名」的缺口量化出来（不是失败项，但要看得见）。

用法：
    uv run python qa_europe.py            # 全量，失败即退出码 1
    uv run python qa_europe.py --strict   # 中文名覆盖率低于 50% 也算失败
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
GEO = ROOT / "geo"
INDEX = ROOT / "data" / "index.json"

# 欧洲国家条目（ISO 3166-1 数字码）。与 tools/build_europe.py 的 TABLE 对齐。
EUROPE = {
    "020", "040", "056", "070", "100", "112", "191", "196", "203", "208", "233",
    "246", "250", "276", "300", "336", "348", "352", "372", "380", "428", "438",
    "440", "442", "470", "492", "498", "499", "528", "578", "616", "620", "642",
    "643", "674", "688", "703", "705", "724", "752", "756", "804", "807", "826",
}
PER_ITEM_SOURCE = ("sights", "people", "timeline")


def is_zh(s: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in s or "")


def main() -> int:
    ap = argparse.ArgumentParser(description="欧洲区验收")
    ap.add_argument("--strict", action="store_true", help="中文名覆盖率 <50% 也算失败")
    args = ap.parse_args()

    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    meta = {str(p["adcode"]): p for p in idx["places"]}
    problems: list[str] = []

    # —— 1. 层级链 ——
    eu_prov = {a for a, p in meta.items() if p.get("level") == "province" and str(p.get("parent")) in EUROPE}
    eu_city = {a for a, p in meta.items()
               if p.get("level") == "city" and str(p.get("parent")) in eu_prov}
    for a in sorted(EUROPE):
        p = meta.get(a)
        if not p:
            problems.append(f"国家条目 {a} 缺失")
            continue
        if p.get("level") != "country" or str(p.get("parent")) != "world":
            problems.append(f"国家条目 {a} 层级/父级不对：{p.get('level')} / {p.get('parent')}")
    for a in sorted(eu_prov):
        if meta[a].get("level") != "province":
            problems.append(f"{a} 层级应为 province，实为 {meta[a].get('level')}")
    for a in sorted(eu_city):
        if meta[a].get("level") != "city":
            problems.append(f"{a} 层级应为 city，实为 {meta[a].get('level')}")

    # —— 2. 条目 ↔ 几何 ——
    geo_cache: dict[str, set[str]] = {}

    def feat_codes(adcode: str) -> set[str] | None:
        if adcode in geo_cache:
            return geo_cache[adcode]
        f = GEO / f"{adcode}.json"
        if not f.exists():
            geo_cache[adcode] = None            # 没有边界文件（如梵蒂冈）
            return None
        try:
            gj = json.loads(f.read_text(encoding="utf-8"))
        except Exception as e:
            problems.append(f"geo/{adcode}.json 解析失败：{e}")
            geo_cache[adcode] = None
            return None
        codes = {str(x["properties"]["adcode"]) for x in gj.get("features", [])
                 if (x.get("properties") or {}).get("adcode")}
        geo_cache[adcode] = codes
        return codes

    for parent in sorted(EUROPE | eu_prov):
        feats = feat_codes(parent)
        if feats is None:
            continue
        kids = {a for a, p in meta.items() if str(p.get("parent")) == parent}
        missing = kids - feats            # 有条目无要素：点不进去
        extra = feats - kids              # 有要素无条目：画得出但没有内容
        for a in sorted(missing)[:6]:
            problems.append(f"{a}（{meta[a]['name']}）有条目但 geo/{parent}.json 里没有要素")
        for a in sorted(extra)[:6]:
            problems.append(f"geo/{parent}.json 的要素 {a} 没有对应条目")
        if len(missing) > 6:
            problems.append(f"{parent} 另有 {len(missing) - 6} 个「有条目无要素」")
        if len(extra) > 6:
            problems.append(f"{parent} 另有 {len(extra) - 6} 个「有要素无条目」")

    # —— 3. 溯源 ——
    n_content = 0
    for a in sorted(EUROPE | eu_prov | eu_city):
        f = PLACES / f"{a}.json"
        if not f.exists():
            problems.append(f"{a} 条目文件缺失")
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        has = any(o.get(k) for k in ("summary", "history", "layout", "customs")) \
            or bool(o.get("stats")) or bool(o.get("climate")) \
            or any(o.get(k) for k in ("sights", "people", "heritage", "foods", "timeline"))
        if has:
            n_content += 1
        if has and not (o.get("sources") or []):
            problems.append(f"{a} 有内容但 sources 为空")
        if o.get("status") == "已核实":
            tiers = {s.get("tier") for s in (o.get("sources") or [])}
            if not tiers or tiers & {"S2", "S3"}:
                problems.append(f"{a} 标了「已核实」但来源含 S2/S3 或为空")
        for key in PER_ITEM_SOURCE:
            for i, it in enumerate(o.get(key) or []):
                if isinstance(it, dict) and not it.get("source"):
                    problems.append(f"{a} {key}[{i}] 缺 source")

    # —— 4. 中文名质量（乱码 / 同国重名） ——
    # 这两条是实际踩出来的：葡萄牙的区名在源数据里是 UTF-8/Latin-1 乱码
    # （"BRAGANÃA"），保加利亚两个州都叫「索菲亚州」。前者界面上是乱码，
    # 后者让两条不同政区在列表里无法区分——都算数据缺陷，不只是「没译好」。
    bad_mojibake, dup_names = [], []
    for cc in sorted(EUROPE):
        kids = [meta[a] for a in eu_prov if str(meta[a].get("parent")) == cc]
        seen: dict[str, str] = {}
        for k in kids:
            nm = k["name"]
            # 只认大写 Ã/Â：这是「UTF-8 字节被当 Latin-1 解码」的特征对。
            # 小写 â/ã 是正常变音符号（Fryslân、Neuchâtel、São），算进来会误报。
            if "Ã" in nm or "Â" in nm:
                bad_mojibake.append(f"{k['adcode']} {nm}")
            if nm in seen:
                dup_names.append(f"{meta[cc]['name']}：「{nm}」同时是 {seen[nm]} 与 {k['adcode']}")
            seen[nm] = k["adcode"]
    for b in bad_mojibake:
        problems.append(f"名称疑似乱码：{b}")
    for d in dup_names:
        problems.append(f"同国一级政区重名：{d}")

    # —— 5. 中文名覆盖 ——
    print("一级政区中文名覆盖：")
    low = []
    for cc in sorted(EUROPE):
        kids = [meta[a] for a in eu_prov if str(meta[a].get("parent")) == cc]
        if not kids:
            continue
        zh = [k for k in kids if is_zh(k["name"])]
        ratio = len(zh) / len(kids)
        if ratio < 0.5:
            low.append((meta[cc]["name"], len(zh), len(kids)))
        if ratio < 1:
            print(f"  {meta[cc]['name']:<10s} {len(zh):3d}/{len(kids):3d} ({ratio:.0%})")
    print("  （未列出的国家均为 100%）")

    print(f"\n欧洲国家 {len(EUROPE)} · 一级 {len(eu_prov)} · 二级 {len(eu_city)}"
          f" · 有正文 {n_content}")
    if args.strict:
        for name, zh, tot in low:
            problems.append(f"{name} 一级政区中文名覆盖率仅 {zh}/{tot}")

    print(f"\n问题 {len(problems)} 项")
    for p in problems[:60]:
        print("  -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
