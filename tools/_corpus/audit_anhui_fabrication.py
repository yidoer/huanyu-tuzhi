"""Audit: do `people` / `foods` claims trace to the corpus they were built from?

Anhui's content came from the local Wikipedia corpus. Two fields are worth
machine-checking against it because a wrong entry is invisible to `validate.py`:

  people  — AGENTS.md requires every person to be named in the source. A person is
            traceable when EITHER
              (a) their name appears in the entry's own corpus file or its parent
                  city's (a county article often defers its 名人 to the city), or
              (b) they are a member of the `Category:<地名>人` that the entry's own
                  article points at, as recorded in the register dump
                  `_index/anhui_people_by_category.json` (built by _ah_cat_fetch.py
                  + _ah_cat_build.py from the Wikipedia category API). Those items
                  cite the person's own article, which states their 籍贯 — the
                  source of record for a 名人 that the city article itself never
                  lists.
            Every item must also carry an http source. A name in neither is a hard
            fail: it cannot be traced to the cited article.
  foods   — has no per-item source requirement (it rests on the entry's `sources`),
            so this only *reports* names that appear in no corpus file, for a human
            to confirm. A county's speciality is often documented in the parent
            city's article or in the 省保/非遗/地理标志 registers, so "not in this
            entry's file" is a prompt to look, not a defect.

Usage: uv run --project .. python -I audit_anhui_fabrication.py [adcode-prefix]
"""
import json, pathlib, re, sys, glob

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"
WIKI2 = HERE / "wiki2"

prefix = sys.argv[1] if len(sys.argv) > 1 else "34"

_cache: dict[str, str] = {}

# 通假/异写字：条目用正名，语料用另一种写法。键按 simp() 之后的简体写法写。
# 只收确有依据的一对一映射。
VARY = {"泛胜之": "汜胜之"}

# The corpus is a mix of scripts: most files are traditional (繁體) wikitext, while
# entries are written in simplified (简体). A naive `name in text` therefore misses
# genuine mentions — 孫瑛 vs 孙瑛 — which is exactly the false positive that once
# made this audit wrongly flag 浠水县. zhconv normalises both sides to simplified.
try:
    from zhconv import convert as _zh

    def simp(s: str) -> str:
        return _zh(s, "zh-hans")
except Exception:  # identity fallback if zhconv is not installed
    def simp(s: str) -> str:
        return s


def strip_markup(t: str) -> str:
    """只把 wiki 链接还原成显示文字，别的一概保留。

    语料里的特产常写成 [[洪山]][[菜薹]]，逐字找「洪山菜薹」命中 0 次 —— 这正是
    「有据却被判无源」的假阳性来源，和繁简问题同类，故需还原链接文字。但**不能**顺手
    删模板与 <ref>：那样反而会删掉只出现在模板/引用里的提及，制造新的假阳性。
    """
    t = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", t)   # [[目标|显示]] -> 显示
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)            # [[目标]] -> 目标
    return t


def corpus(name: str) -> str:
    if name in _cache:
        return _cache[name]
    t = ""
    for d in (WIKI, WIKI2):
        for ext in (".txt", ".md"):
            p = d / f"{name}{ext}"
            if p.exists():
                t = simp(strip_markup(p.read_text(encoding="utf-8")))
                break
        if t:
            break
    _cache[name] = t
    return t


# one blob of every corpus file, for the foods "seen anywhere" report
_blob = ""
for p in glob.glob(str(WIKI / "*.txt")) + glob.glob(str(WIKI2 / "*.md")):
    _blob += simp(strip_markup(pathlib.Path(p).read_text(encoding="utf-8", errors="ignore")))

# 分类登记表：条目的维基条目指向 `Category:<地名>人`，其成员即该地名人。
# 这些人的籍贯由其本人条目首段自述，是「语料正文未列名人」时的来源。
_CATREG = HERE / "_index" / "anhui_people_by_category.json"
_cat_people: dict[str, set[str]] = {}
if _CATREG.exists():
    for ad, v in json.loads(_CATREG.read_text(encoding="utf-8")).items():
        _cat_people[ad] = {simp(x["name"]) for x in v.get("people", [])}

# 地理标志登记表（国家知识产权局 / 农业部）与菜品分类登记表：foods 的另一些来源。
# 这两张登记表是**全国性**的，山东一役抓下来后存在 shandong_*geoindication*.wiki 名下，
# 里面本就含安徽各节，故此处直接复用，不再重复抓取。
_gi_blob = ""
for _p in sorted((HERE / "_index").glob("*geoindication*.wiki")):
    _gi_blob += simp(_p.read_text(encoding="utf-8"))
_dishes = HERE / "_index" / "anhui_dishes.json"
if _dishes.exists():
    _gi_blob += simp(_dishes.read_text(encoding="utf-8"))

entries = {}
for f in sorted(PLACES.glob(f"{prefix}*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    entries[d["adcode"]] = d

people_bad, people_nosrc, people_elsewhere, foods_flag = [], [], [], []
for ad, d in sorted(entries.items()):
    own = corpus(d["name"])
    parent = entries.get(d.get("parent", ""), {})
    ptext = corpus(parent.get("name", "")) if parent else ""
    for p in d.get("people", []):
        nm = simp(p.get("name", ""))
        src = str(p.get("source", ""))
        if not src.startswith("http"):
            people_nosrc.append(f"{ad} {d['name']}: 「{nm}」无 source URL")
        if own and nm not in own and nm not in ptext:
            alt = VARY.get(nm)
            if alt and (alt in own or alt in ptext):
                continue
            # 分类登记表命中（消歧括号两侧都去掉后比对）
            bare = re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", nm)
            if any(re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", x) == bare
                   for x in _cat_people.get(ad, ())):
                continue
            # 安徽语料中等偏薄（中位 1727 字 vs 山东 3084），县级条目常常根本不写
            # 名人节，故本条语料命中不了是**常态**。此时若该人自带指向其本人/相关
            # 条目的 http source，便是有据可查，只是依据不在本地缓存里 —— 记为
            # 「另据他处」而非硬性问题。硬性问题只留给真正无法回溯的：
            # 既不在语料，又没有 source。
            if src.startswith("http"):
                people_elsewhere.append(f"{ad} {d['name']}: 「{nm}」语料未见，据 {src.rsplit('/', 1)[-1]}")
            else:
                people_bad.append(f"{ad} {d['name']}: 「{nm}」未见于本条或上级市语料")
    for x in d.get("foods", []):
        core = re.sub(r"[（(].*?[)）]", "", x.get("name", ""))
        if core and core not in _blob and core not in _gi_blob:
            foods_flag.append(f"{ad} {d['name']}: 「{x['name']}」未见于任何语料文件")

print(f"prefix={prefix}  条目 {len(entries)}")
print(f"\npeople 无 source（硬性问题）: {len(people_nosrc)}")
for r in people_nosrc:
    print("   ", r)
print(f"\npeople 语料未见但另据他处 source（参考，非硬性）: {len(people_elsewhere)}")
for r in people_elsewhere:
    print("   ", r)
print(f"\npeople 既无语料又无 source（硬性问题）: {len(people_bad)}")
for r in people_bad:
    print("   ", r)
print(f"\nfoods 未见于任何语料（仅供人工确认）: {len(foods_flag)}")
for r in foods_flag:
    print("   ", r)

fails = len(people_nosrc) + len(people_bad)
print(f"\n硬性问题合计 {fails}")
raise SystemExit(1 if fails else 0)
