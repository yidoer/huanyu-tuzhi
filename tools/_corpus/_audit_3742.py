# -*- coding: utf-8 -*-
"""Audit 37/42: classify each gap entry as fill / crawl / skip based on corpus content."""
import json, os, re, glob

BASE = r"C:\Users\34748\Documents\寰宇图志"
WIKI = os.path.join(BASE, "tools", "_corpus", "_corpus", "wiki_cn")

SEC_PATS = {
    "climate": r"^(地理|自然地理|气候|地理环境|自然资源)$",
    "layout": r"^(行政区划|区划|现行行政区划)$",
    "customs": r"^(民俗|文化|方言|艺术|社会|社會|非物质文化遗产|风景名胜|风景名勝|旅游|旅游特色|名胜古迹|名勝|文化与旅游|文化和旅游)",
    "timeline": r"^(历史|歷史|历史沿革|建置沿革|隶属变迁|县域变迁)",
    "people": r"^(名人|著名人物|人物|著名人士|名人录)",
    "foods": r"^(小吃|特产|美食|名吃|饮食)$",
}
# keywords that must appear inside a matched section body for the field to count
BODY_KW = {
    "climate": r"气温|降水|无霜期|日照时数|季风气候|气候温和|气候类型|湿润气候|气候条件",
    "customs": r"民俗|方言|庙会|曲艺|非物质文化遗产|风俗|信仰|传统",
    "foods": r"特产|小吃|名吃|美食|菜肴|饮食|菜品",
    "people": r"出生于|籍贯|人）|\[\[[^]]+(?:家|学家|将军|院士|演员|歌手|作家|诗人|学者|教授)\]\]",
}

def section_bodies(txt):
    """Return {title: body} for ==level2== sections, and include level3 grouped under parent."""
    out = {}
    cur = None
    for m in re.finditer(r"^(=+)\s*([^=]+?)\s*=+\s*$", txt, re.M):
        lvl = len(m.group(1))
        title = m.group(2).strip()
        if lvl == 2:
            cur = title
            out.setdefault(title, "")
        else:
            if cur is not None:
                out[cur] += "\n"
    # split body text between headers
    parts = re.split(r"^(=+)\s*([^=]+?)\s*=+\s*$", txt, flags=re.M)
    # parts: [pre, eq, title, body, eq, title, body, ...]
    order = []
    i = 1
    while i + 2 < len(parts) + 1 and i + 2 <= len(parts):
        try:
            eq, title, body = parts[i], parts[i+1], parts[i+2]
        except IndexError:
            break
        if not eq:
            break
        lvl = len(eq)
        if lvl == 2:
            out[title.strip()] = out.get(title.strip(), "") + body
            order.append(title.strip())
        elif lvl >= 3 and order:
            out[order[-1]] = out.get(order[-1], "") + body
        i += 3
    return out

def strip_refs(txt):
    """Drop <ref>…</ref> bodies so citation titles ("…梁山名优特产：小尾寒羊") don't
    masquerade as article text."""
    return re.sub(r"<ref[^>]*/>", "", re.sub(r"<ref[^>]*>.*?</ref>", "", txt, flags=re.S))

def strip_tables(txt):
    """Remove wikitable lines (official-infobox tables) so 籍贯/出生于 probes don't
    match government-officer tables."""
    keep, in_table = [], False
    for line in txt.splitlines():
        s = line.strip()
        if s.startswith("{|"):
            in_table = True
            continue
        if in_table:
            if s.startswith("|}"):
                in_table = False
            continue
        keep.append(line)
    return "\n".join(keep)

def classify(g, txt, secmap):
    """Return set of fields that look fillable from this corpus."""
    # Strip tables BEFORE refs: a multi-line <ref> can span table markers, and removing
    # it first leaves an unbalanced table whose officer rows leak 籍贯 into the probe.
    txt = strip_refs(strip_tables(txt))
    fillable = set()
    for f in g["missing"]:
        if f == "summary":
            # intro before first header
            intro = txt.split("==")[0]
            if len(intro.strip()) > 200:
                fillable.add("summary")
            continue
        if f == "stats":
            # infobox numbers
            if re.search(r"\|\s*(area|pop|GDP|population_total|面积|人口|budget)\s*=", txt) or \
               re.search(r"常住人口为?\d", txt) or re.search(r"总面积为?\d", txt):
                fillable.add("stats")
            continue
        pat = SEC_PATS.get(f)
        if not pat:
            continue
        for t, body in secmap.items():
            if re.search(pat, t) and len(body.strip()) > 120:
                kw = BODY_KW.get(f)
                if kw and not re.search(kw, body):
                    continue
                fillable.add(f)
                break
        if f not in fillable:
            # inline fallback: person names with explicit birthplace
            if f == "people" and re.search(r"(出生于|籍贯)", txt):
                fillable.add("people")
            # climate inline: infobox/tables with temperature numbers or a climate type.
            # A bare {{XX气候数据}} template carries no data in the raw wikitext, so strip
            # it first — if nothing climate-ish remains, this is not fillable from corpus.
            if f == "climate":
                no_tpl = re.sub(r"\{\{[^}]*气候数据[^}]*\}\}", "", txt)
                if re.search(r"(年平均气温|年均气温|气候类型|无霜期|年降水量|年均降水量|季风气候|湿润气候|气候温和)", no_tpl):
                    fillable.add("climate")
                elif re.search(r"\{\{[^}]*气候数据[^}]*\}\}", txt):
                    g.setdefault("_climate_tpl_only", True)
            # foods inline: only when the corpus actually NAMES specialty food items.
            # "盛产小麦" (staple crops), "众多的土特产品" (no items), and "远近闻名的小汉口"
            # (a town nickname) must not count.
            if f == "foods":
                m = re.search(r"(?:名优特产|特色畜牧产品|土特产|特产有|著名特产|名产|名吃|风味小吃|传统小吃|特色美食)[：:，、\s]*([^\n。；]{0,80})", txt)
                # The keyword must be followed by at least one plausible NAMED item:
                # a short token carrying a food character. "众多的土特产品，山下有丰富的矿产"
                # (兴山县) and "盛产小麦、花生" (staples) name no specialty.
                if m:
                    seg = m.group(1)
                    for tok in re.split(r"[、，,]", seg):
                        tok = tok.strip()
                        if 2 <= len(tok) <= 8 and re.search(r"[茶酒米枣梨蟹虾鱼羊牛猪鸡鸭面糕油腐菜果瓜豆蜜醋酱饼馍粉肉蛋笋菌]", tok) \
                           and not re.search(r"众多|产品|矿产|水能|风光|森林", tok):
                            fillable.add("foods")
                            break
                if f not in fillable and re.search(r"(古为皇家贡[茶米]|被誉为[^\n]{0,4}之乡)", txt):
                    fillable.add("foods")
                if f not in fillable and re.search(r"[一-鿿]{2,12}远近闻名", txt) and \
                   re.search(r"(盛产|特产|名吃|风味)", txt):
                    fillable.add("foods")
                if f not in fillable and (re.search(r"盛产[「“][^」”]{2,12}[」”][^\n。]{0,20}远近闻名", txt) or
                                          re.search(r"[一-鿿]{3,12}(?:为|是)[^\n。；]{0,10}(?:县|市|区)特产", txt)):
                    fillable.add("foods")
                if f not in fillable:
                    # 「<name> 中国地理标志产品」 — accept only when the product name
                    # itself looks like food/drink (李营法桐 is a tree, not food).
                    for mm in re.finditer(r"([一-鿿]{2,10})[^\n。]{0,8}(?:国家)?地理标志[^\n]{0,6}(?:保护)?产品", txt):
                        if re.search(r"[茶酒米枣梨蟹虾鱼羊牛猪鸡鸭面糕油腐菜果瓜豆蜜醋酱饼馍粉肉蛋笋菌]", mm.group(1)):
                            fillable.add("foods")
                            break
    return fillable

def main():
    sizes = {}
    for p in glob.glob(os.path.join(WIKI, "*.txt")):
        sizes[os.path.basename(p)[:6]] = os.path.getsize(p)

    # baseline
    hn = {}
    for p in sorted(glob.glob(os.path.join(BASE, "data", "places", "41*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        hn[os.path.basename(p)[:6]] = d
    n = len(hn)
    def pct(f):
        if f == "summary":
            return 100.0 * sum(1 for d in hn.values() if (d.get("summary") or "").strip()) / n
        if f == "stats":
            return sum(len(d.get("stats") or {}) for d in hn.values()) / n
        return 100.0 * sum(1 for d in hn.values() if d.get(f)) / n
    baseline = {f: round(pct(f), 1) for f in ["summary", "timeline", "layout", "customs", "climate", "people", "foods"]}
    baseline["stats"] = round(pct("stats"), 2)
    baseline["stats_avg_keys"] = 5.68

    audits = {}
    for prov, fname in [("37", "_audit_37.json"), ("42", "_audit_42.json")]:
        entries = []
        for p in sorted(glob.glob(os.path.join(BASE, "data", "places", prov + "*.json"))):
            ad = os.path.basename(p)[:6]
            d = json.load(open(p, encoding="utf-8"))
            miss = []
            if not (d.get("summary") or "").strip(): miss.append("summary")
            if len(d.get("stats") or {}) < 5: miss.append("stats")
            if not d.get("climate"): miss.append("climate")
            if not (d.get("layout") or "").strip(): miss.append("layout")
            if not (d.get("customs") or "").strip(): miss.append("customs")
            if not d.get("timeline"): miss.append("timeline")
            if not d.get("people"): miss.append("people")
            if not d.get("foods"): miss.append("foods")
            if not miss:
                continue
            cb = sizes.get(ad, 0)
            g = {"adcode": ad, "name": d["name"], "missing": miss, "stats_keys": len(d.get("stats") or {}),
                 "images": len(d.get("images") or []), "corpus_bytes": cb}
            txt = open(os.path.join(WIKI, ad + "_" + d["name"] + ".txt"), encoding="utf-8").read() if cb else ""
            is_disambig = bool(re.search(r"\{\{\s*(disambig|disambiguation|消歧义)|可以指|Distinguish|otheruse|三字[^}]*消歧义", txt, re.I))
            is_article = bool(re.search(r"'''[^']+'''是", txt)) or "Infobox China County" in txt
            if cb < 1500 and (is_disambig or not is_article):
                g["action"] = "crawl"
                note = "语料为消歧义页/存根，需重抓"
                prov_names = {"37": "山东", "42": "湖北"}
                cand = None
                for mm in re.finditer(r"\[\[([^]]+)\]\]", txt):
                    link = mm.group(1)
                    if prov_names[prov] in link:
                        cand = link
                        break
                if not cand:
                    m = re.search(r"\[\[([^]|]+)[^]]*\]\]", txt)
                if cand:
                    note += "；正确条目名：" + cand
                else:
                    note += "；正确条目名：需探测"
                g["note"] = note
            else:
                secmap = section_bodies(txt)
                fillable = classify(g, txt, secmap)
                unfilled = [f for f in miss if f not in fillable]
                if g.pop("_climate_tpl_only", False) and "climate" in unfilled:
                    others = [f for f in unfilled if f != "climate"]
                    g["action"] = "crawl"
                    g["note"] = "气候数据只在维基模板 {{%s气候数据}} 内，未随条目抓取，需补抓模板" % d["name"]
                    if others:
                        g["note"] += "；其余无据: " + ",".join(others)
                elif not unfilled:
                    g["action"] = "fill"
                    g["note"] = "语料有据，字典可补"
                elif not fillable:
                    g["action"] = "skip"
                    g["note"] = "语料短/无对应内容，如实跳过" if cb < 1500 else "语料长但确无该内容，如实跳过"
                else:
                    g["action"] = "fill"
                    g["note"] = "部分可补: " + ",".join(sorted(fillable)) + "；语料无据: " + ",".join(unfilled)
            entries.append(g)
        audits[prov] = entries
        json.dump({"基准": baseline, "entries": entries},
                  open(os.path.join(BASE, "tools", "_corpus", fname), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
        from collections import Counter
        c = Counter(e["action"] for e in entries)
        fc = Counter()
        for e in entries:
            if e["action"] != "fill":
                continue
            n = e["note"]
            if n.startswith("部分可补:"):
                fs = [x.strip() for x in n.split("部分可补:")[1].split("；")[0].split(",")]
            elif n.startswith("气候数据只在"):
                fs = ["climate"]
            else:
                fs = list(e["missing"])
            for f in fs:
                fc[f] += 1
        print(prov, dict(c), "| fillable fields:", dict(fc))

if __name__ == "__main__":
    main()
