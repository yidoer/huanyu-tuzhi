"""把 Category:XX人 提案并入条目的 people（与子代理的语料成果**并集**，不覆盖）。

子代理同时在写同一批 JSON，故本脚本必须在它们全部结束后运行：
  - 读回当前 people（可能已有子代理从语料补的人）
  - 追加分类提案里、名字尚未出现过的人
  - 繁转简、去掉消歧括号、按名去重、总量设上限
"""
import json, pathlib, re
from zhconv import convert



HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
MAX_TOTAL = 12
SRC_TITLE = "Category:山东各地人物分类 — 维基百科"
SRC_URL = "https://zh.wikipedia.org/wiki/Category:山东人"

def simp(s): return convert(s or "", "zh-hans")
def clean_name(m):
    n = re.sub(r"\s*\([^)]*\)\s*$", "", m)          # 去掉「藍田 (嘉靖進士)」的消歧括号
    n = re.sub(r"\s*（[^）]*）\s*$", "", n)
    return simp(n.strip())
def clean_note(ex, name, clean=None):
    s = re.sub(r"\s+", " ", ex).strip()
    # 只剥掉**本人姓名**后面的括号（生卒/字号）。切勿用「任意 2–4 个汉字 +（…）」，
    # 那会把「兖州泗水（今山东济宁）人」这类开头的籍贯一并吃掉，留下「人。…」的病句。
    for cand in {name, clean or ""}:
        if cand:
            s = re.sub(r"^" + re.escape(cand) + r"\s*[（(][^）)]*[）)]\s*[，,]?", "", s)
    s = re.sub(r"^[（(][^）)]*[）)]\s*[，,]?", "", s)   # 开头只剩生卒括号的
    s = s.strip("，,。 ")
    if len(s) > 120:
        s = s[:120].rsplit("。", 1)[0]
    if s and not s.endswith(("。", "！", "？")):
        s += "。"
    return simp(s)

prop = json.loads((HERE / "_cat_proposal.json").read_text(encoding="utf-8"))
added = 0
for ad, v in sorted(prop.items()):
    f = PLACES / f"{ad}.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    cur = d.get("people") or []
    have = {simp(re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", p.get("name", ""))) for p in cur}
    new = []
    for c in v["cand"]:
        nm = clean_name(c["name"])
        if not nm or nm in have:
            continue
        note = clean_note(c["note"], c["name"], nm)
        if not note:
            continue
        new.append({"name": nm, "era": c["era"], "note": note, "source": c["source"]})
        have.add(nm)
    room = max(0, MAX_TOTAL - len(cur))
    new = new[:room]
    if not new:
        continue
    d["people"] = cur + new
    srcs = d.get("sources") or []
    if not any(s.get("url") == SRC_URL for s in srcs):
        srcs.append({"title": SRC_TITLE, "url": SRC_URL, "publisher": "维基百科（中文）",
                     "accessed": "2026-10-13", "tier": "S2"})
        d["sources"] = srcs
    f.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    added += len(new)
    print(f"{ad} {v['place']:8} {len(cur):2} -> {len(d['people']):2}  (+{len(new)})")
print(f"\n共并入 {added} 人，涉及 {len(prop)} 条")
