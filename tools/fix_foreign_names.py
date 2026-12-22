"""fix_foreign_names.py — 从维基的「XX行政区划／市镇」对照表补中文名

有些国家的一级政区数量极多、中文维基覆盖又低，逐个用 Wikidata 跨语言链接去查
命中率很差（斯洛文尼亚 212 个市镇只解出 112 个，马耳他 68 个只解出 27 个）。
但这些国家在中文维基上都有一篇**总表条目**，里面是「中文名 ↔ 官方原名」的完整
对照表——那是比逐条查询更可靠的来源，而且是人工核对过的译名。

本脚本：
  1. 抓总表条目的 wikitext，解析 wikitable 的每一行，抽出「含汉字」与「纯拉丁」
     并存的单元格，得到 {官方原名: 中文名}；
  2. 把原名归一化（去 "Občina "/"Muniċipalità "/"Општина " 前缀、去重音、小写）
     后与索引里的政区名匹配；
  3. 命中的写进 `data/places/{adcode}.json` 的 `name`（原拉丁名移入 `alias`），
     并同步 `geo/{parent}.json` 里对应要素的 `name`——地图标注直接读它。

只改名称，不动任何正文。取不到的名字保留官方原名，不音译。

用法：
    uv run python fix_foreign_names.py --dry
    uv run python fix_foreign_names.py
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
GEO = ROOT / "geo"
INDEX = ROOT / "data" / "index.json"

PROXY = "http://127.0.0.1:7897"
UA = ("HuanyuTuzhiGazetteer/1.0 (https://huanyu-tuzhi-4z4.pages.dev; "
      "gazetteer data pipeline) python-urllib")

# 国家 → 总表条目名（多个候选，取第一个抓得到的）
SOURCES = {
    "705": ["斯洛文尼亚市镇"],          # 212 个市镇，表格最完整
    "470": ["马耳他行政区划"],          # 68 个地方委员会
    "807": ["北马其顿市镇"],            # 80 个市镇
    "428": ["拉脱维亚行政区划"],
    "440": ["立陶宛行政区划"],
}

# 数据源用英语他称、需要走 enwiki 兜底的国家
EN_FALLBACK = {"807": "北马其顿", "470": "马耳他", "705": "斯洛文尼亚", "428": "拉脱维亚"}

# 官方原名的类型前缀，匹配前要剥掉
PREFIXES = ("občina ", "mestna občina ", "opština ", "општина ", "muniċipalità ",
            "kunsill lokali ", " municipality", " municipality of ", "comune di ")


def fetch_raw(title: str) -> str:
    url = ("https://zh.wikipedia.org/w/index.php?title="
           + urllib.parse.quote(title) + "&action=raw")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": PROXY, "http": PROXY}))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with opener.open(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def clean_cell(c: str) -> str:
    c = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", "", c)
    c = re.sub(r"\{\{[^{}]*\}\}", "", c)
    c = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", c)
    c = re.sub(r"\[\[([^\]]+)\]\]", r"\1", c)
    c = re.sub(r"'''|''|<[^>]+>", "", c)
    return c.strip()


def norm(s: str) -> str:
    """匹配用归一化：去类型前缀、去括号、去重音、小写、去非字母数字。"""
    s = s.strip().lower()
    for p in PREFIXES:
        if s.startswith(p):
            s = s[len(p):]
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", s)


def parse_table(text: str) -> dict[str, str]:
    """{归一化原名: 中文名}"""
    out: dict[str, str] = {}
    for line in text.split("\n"):
        if not line.lstrip().startswith("|"):
            continue
        cells = [clean_cell(c) for c in
                 re.split(r"\|\||\s\|\s|\|", line.lstrip()[1:])]
        zh = [c for c in cells if re.search(r"[\u4e00-\u9fff]", c)]
        lat = [c for c in cells
               if c and re.fullmatch(r"[A-Za-zĀ-žĀ-ſ' .\-()]+", c)
               and len(c) > 2 and c.lower() not in ("border", "flag", "image")]
        if not zh or not lat:
            continue
        # 表格里中文名通常在第一列，原名在第二列
        name_zh = zh[0]
        # 去掉「[[丰塔纳 (马耳他)」这类没闭合的链接残留
        name_zh = name_zh.lstrip("[").split("|")[0].strip()
        # 表格里的中文名常带消歧义后缀（「利亚 (马耳他)」「盧加 (馬耳他)」）：
        # 条目名用干净的地名，后缀去掉，否则界面上会显示「利亚 (马耳他)」。
        name_zh = re.sub(r"\s*\([^)]*\)\s*$", "", name_zh).strip()
        # 表格是繁体写的（阿塔爾德、布洛凯混排），统一转简体
        try:
            import zhconv
            name_zh = zhconv.convert(name_zh, "zh-cn")
        except Exception:
            pass
        if not name_zh or name_zh.startswith("("):
            continue
        for l in lat:
            k = norm(l)
            if k and k not in out:
                out[k] = name_zh
    return out


# —— 第三轮：走 en.wikipedia 的跨语言链接 ——
# 有些国家的数据源用英语他称，本地语维基对不上（北马其顿的 "Aerodrom"、
# "Bogovinje"）。这些名字在 enwiki 上往往就是条目名，从 enwiki → Wikidata →
# zh 标签能捞回一部分；仍然捞不到的就是中文维基真的没有条目。
# enwiki 的市镇条目名有固定后缀，裸名往往查不到（"Aerodrom" → 
# "Aerodrom Municipality, Skopje"）。按这些形态各试一轮。
EN_SUFFIXES = ("", " Municipality", " Municipality, Skopje", ", Skopje")


def en_variants(name: str) -> list[str]:
    out = [name + s for s in EN_SUFFIXES]
    if name.endswith(" Municipality"):
        base = name[: -len(" Municipality")]
        out += [base, base + ", Skopje"]
    return list(dict.fromkeys(out))


def fetch_en_zh(names: list[str]) -> dict[str, str]:
    """{enwiki 标题: 中文名}，按 50 个一批查。"""
    out: dict[str, str] = {}
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": PROXY, "http": PROXY}))
    for i in range(0, len(names), 50):
        chunk = names[i:i + 50]
        q = {"action": "wbgetentities", "format": "json", "sites": "enwiki",
             "titles": "|".join(chunk), "props": "labels|sitelinks",
             "languages": "zh|zh-cn|zh-hans", "sitefilter": "enwiki|zhwiki"}
        url = "https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode(q)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with opener.open(req, timeout=90) as r:
                d = json.loads(r.read())
        except Exception:
            continue
        for ent in (d.get("entities") or {}).values():
            labels = ent.get("labels") or {}
            zh = None
            for k in ("zh-cn", "zh-hans", "zh"):
                if k in labels:
                    zh = labels[k].get("value")
                    break
            en = ((ent.get("sitelinks") or {}).get("enwiki") or {}).get("title")
            zw = ((ent.get("sitelinks") or {}).get("zhwiki") or {}).get("title")
            if en and (zh or zw):
                try:
                    import zhconv
                    out[en] = zhconv.convert(zh or zw, "zh-cn")
                except Exception:
                    out[en] = zh or zw
        time.sleep(0.3)
    return out



def main() -> int:
    ap = argparse.ArgumentParser(description="从维基对照表补外国政区中文名")
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    by_code = {str(p["adcode"]): p for p in idx["places"]}

    total_changed = 0
    for parent, titles in SOURCES.items():
        mapping: dict[str, str] = {}
        used_title = None
        for t in titles:
            try:
                txt = fetch_raw(t)
            except Exception as e:
                print(f"  {t}: 抓取失败 {type(e).__name__}", file=sys.stderr)
                continue
            m = parse_table(txt)
            if len(m) > len(mapping):
                mapping, used_title = m, t
        if not mapping:
            print(f"{parent}: 没拿到对照表")
            continue
        print(f"{parent} 用「{used_title}」拿到 {len(mapping)} 组对照")

        changed = 0
        # 第二轮：数据源里的名字常常丢了变音符号甚至被转写过
        # （geoBoundaries 把 "Ajdovščina" 写成 "Ajdovtcina"、"Kranj" 写成 "Kranj"）。
        # 归一化只去重音救不了这种，改用「前缀/子串」兜底：找对照表里以该名开头、
        # 或该名以对照表键开头且长度接近的那个。宁可漏，不可错配。
        fuzzy: dict[str, str] = {}
        for k, v in mapping.items():
            fuzzy.setdefault(k, v)

        def lookup(raw: str) -> str | None:
            n = norm(raw)
            if not n:
                return None
            if n in mapping:
                return mapping[n]
            cands = [k for k in fuzzy if len(k) >= 4 and (k.startswith(n) or n.startswith(k))]
            if len(cands) == 1:
                return fuzzy[cands[0]]
            # 长度接近的前缀候选也只接受唯一解
            near = [k for k in cands if abs(len(k) - len(n)) <= 3]
            return fuzzy[near[0]] if len(near) == 1 else None

        for code, p in by_code.items():
            if str(p.get("parent")) != parent or p.get("level") != "province":
                continue
            if not all(ord(c) < 128 for c in p["name"]):
                continue                       # 已经是中文名，不动
            zh = lookup(p["name"])
            if not zh:
                continue
            f = PLACES / f"{code}.json"
            if not f.exists():
                continue
            o = json.loads(f.read_text(encoding="utf-8"))
            old = o.get("name")
            o["name"] = zh
            o["alias"] = old
            o["nameFixedFrom"] = old
            o["updated"] = date.today().isoformat()
            changed += 1
            if not args.dry:
                f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        print(f"  {parent}: 改名 {changed} 个")
        total_changed += changed

        # geo 要素同步（地图标注读的是要素 properties.name）
        if not args.dry and changed:
            g = GEO / f"{parent}.json"
            if g.exists():
                gj = json.loads(g.read_text(encoding="utf-8"))
                hit = 0
                for feat in gj.get("features", []):
                    pr = feat.get("properties") or {}
                    code = str(pr.get("adcode") or "")
                    pf = PLACES / f"{code}.json"
                    if not pf.exists():
                        continue
                    nm = json.loads(pf.read_text(encoding="utf-8")).get("name")
                    if nm and pr.get("name") != nm:
                        pr["name"] = nm
                        hit += 1
                if hit:
                    g.write_text(json.dumps(gj, ensure_ascii=False,
                                            separators=(",", ":")), encoding="utf-8")
                print(f"  geo/{parent}.json 同步 {hit} 个要素名")

    # —— enwiki 兜底：仍为拉丁名的政区，按 enwiki 标题查中文名 ——
    for parent in EN_FALLBACK:
        left = [p for p in by_code.values()
                if str(p.get("parent")) == parent and p.get("level") == "province"
                and all(ord(c) < 128 for c in p["name"])]
        if not left:
            continue
        print(f"{parent} enwiki 兜底：待查 {len(left)} 个")
        # 每个名字展开成多种 enwiki 标题形态一起查，命中后按变体回填
        variants: dict[str, str] = {}
        for p in left:
            for v in en_variants(p["name"]):
                variants.setdefault(v, p["name"])
        got_raw = fetch_en_zh(list(variants))
        got: dict[str, str] = {}
        for en_title, zh in got_raw.items():
            src_name = variants.get(en_title)
            if src_name and src_name not in got:
                got[src_name] = zh
        hit = 0
        for p in left:
            zh = got.get(p["name"])
            if not zh:
                continue
            f = PLACES / f"{p['adcode']}.json"
            if not f.exists():
                continue
            o = json.loads(f.read_text(encoding="utf-8"))
            old = o.get("name")
            o["name"] = zh
            o["alias"] = old
            o["nameFixedFrom"] = old
            o["updated"] = date.today().isoformat()
            hit += 1
            if not args.dry:
                f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                             encoding="utf-8")
        print(f"  {parent}: 补到 {hit} 个")
        total_changed += hit
        if not args.dry and hit:
            g = GEO / f"{parent}.json"
            if g.exists():
                gj = json.loads(g.read_text(encoding="utf-8"))
                n = 0
                for feat in gj.get("features", []):
                    pr = feat.get("properties") or {}
                    code = str(pr.get("adcode") or "")
                    pf = PLACES / f"{code}.json"
                    if not pf.exists():
                        continue
                    nm = json.loads(pf.read_text(encoding="utf-8")).get("name")
                    if nm and pr.get("name") != nm:
                        pr["name"] = nm
                        n += 1
                if n:
                    g.write_text(json.dumps(gj, ensure_ascii=False,
                                            separators=(",", ":")), encoding="utf-8")
                print(f"  geo/{parent}.json 同步 {n} 个要素名")

    print(f"\n{'（dry）' if args.dry else ''}共改名 {total_changed} 个")
    return 0


if __name__ == "__main__":
    sys.exit(main())
