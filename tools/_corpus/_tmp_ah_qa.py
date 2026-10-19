# -*- coding: utf-8 -*-
"""只读 QA：核对安徽 34*.json 由 _ah_cat_merge.py 并入的 people 质量。不改文件。"""
import json, re, sys, io, pathlib
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
from zhconv import convert

ROOT = pathlib.Path(__file__).resolve().parents[2]
prop = json.loads((ROOT / "tools/_corpus/_ah_cat_proposal.json").read_text(encoding="utf-8"))

def simp(s):
    return convert(s or "", "zh-hans")

def clean_name(m):
    n = re.sub(r"\s*\([^)]*\)\s*$", "", m or "")
    n = re.sub(r"\s*（[^）]*）\s*$", "", n)
    return simp(n.strip())

# 哪些是本管线并入的：note 以「字/号/原==开头等」不可靠，改用 source：管线 source 是本人条目 URL（非条目名本身）。
# 更稳的判据：提案中的 cand 名（归一后）出现在条目 people 且 era 与提案一致。
for ad, v in sorted(prop.items()):
    f = ROOT / f"data/places/{ad}.json"
    d = json.loads(f.read_text(encoding="utf-8"))
    cur = d.get("people") or []
    prop_names = {}  # simp clean name -> cand
    for c in v["cand"]:
        prop_names[clean_name(c["name"])] = c
    print(f"\n===== {ad} {v['place']} ({v['cat']}) people={len(cur)} =====")
    for p in cur:
        nm = simp(re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", p.get("name", "")))
        c = prop_names.get(nm)
        tag = "PIPELINE" if c else "existing"
        era = p.get("era", "")
        note = p.get("note", "")
        flags = []
        # 1. 病句：note 开头
        if re.match(r"^[人，。]", note) or note.startswith(("人。", "人，")):
            flags.append("BADNOTE_START")
        # note 里出现「。）」「（」不闭合等
        if note.count("（") != note.count("）") or note.count("(") != note.count(")"):
            flags.append("UNBALANCED_PAREN")
        # 3. 籍贯可疑词
        for w in ["流寓", "迁居", "徙居", "寄居", "寄籍", "祖籍", "世居", "移居", "侨居", "后迁", "迁于", "徙于", "落籍"]:
            if w in note:
                flags.append(f"SUSPECT:{w}")
        # 他省籍贯字样（X省人 / 外地市人）
        for prov in ["江苏", "浙江", "江西", "河南", "山东", "河北", "湖北", "湖南", "广东", "广西", "福建", "山西", "陕西", "四川", "云南", "贵州", "甘肃", "直隶", "顺天", "京师"]:
            m = re.search(prov + r"[^。，,]{0,6}人", note)
            if m:
                flags.append(f"OTHER_PROV:{m.group(0)}")
        # 「X县/州/府人」与他条目地不同 —— 简单打印出来人工看
        m = re.findall(r"[一-龥]{1,4}[州府县]人", note)
        if m and tag == "PIPELINE":
            flags.append(f"LOCALITY:{','.join(m)}")
        # 2. era vs note 矛盾
        eram = re.search(r"(唐朝|宋代|宋朝|明代|明朝|清朝|元代|元朝|汉朝|晋朝|南北朝|隋朝|五代|三国|西汉|东汉|北宋|南宋|晚明|晚清|清末|民初)[^。]{0,12}", note)
        contradictions = []
        if eram:
            t = eram.group(0)
            pairs = [("清", ["汉", "唐", "宋", "明", "晋", "隋", "元", "三国", "南北朝", "五代"]),
                     ("明", ["清", "汉", "唐", "宋", "晋", "隋", "元", "三国", "南北朝", "五代"]),
                     ("宋", ["清", "明", "汉", "唐", "晋", "隋", "元", "三国", "南北朝", "五代"]),
                     ("唐", ["清", "明", "宋", "汉", "晋", "隋", "元", "三国", "南北朝", "五代"]),
                     ("汉", ["清", "明", "宋", "唐", "晋", "隋", "元", "三国", "南北朝", "五代"]),
                     ("元", ["清", "明", "宋", "唐", "汉", "晋", "隋", "三国", "南北朝", "五代"])]
            for base, others in pairs:
                if base in era and any("朝" == t[-1] and o in t and ("朝" in era or era in ("汉","唐","宋","明","清","元","晋","隋","三国","南北朝","五代")) for o in others):
                    pass
            # 更直接：era 为单朝代，note 首个「X朝/代」与之不同
            e = era
            emap = {"北宋":"宋","南宋":"宋","北宋":"宋","晚清":"清","清末":"清","晚明":"明","明末":"明"}
            base = emap.get(e, e)
            note_dyn = None
            m2 = re.search(r"(汉|三国|晋|南北朝|隋|唐|五代|宋|元|明|清)(?:代|朝)", note)
            if m2:
                note_dyn = {"汉":"汉","三国":"三国","晋":"晋","南北朝":"南北朝","隋":"隋","唐":"唐","五代":"五代","宋":"宋","元":"元","明":"明","清":"清"}[m2.group(1)]
                # 北宋/南宋也归宋
            if base and note_dyn and note_dyn != base and base not in ("南北朝",) and note_dyn not in ("南北朝",):
                # 允许 note 里叙述跨朝代（如「生于…」「入清后」），只标记 note 靠前的定性词
                head = note[:30]
                m3 = re.search(r"(汉|三国|晋|南北朝|隋|唐|五代|宋|元|明|清)(?:代|朝)(?:末|初|晚期|早期|后期|前期|中期)?(?:的)?[一-龥]{0,6}(?:政治人物|军事人物|文学家|官员|将领|画家|书法家|学者|藏书家|诗人|作家|思想家|医学家|科学家|理学家|大臣|宰相|进士|武将|名将)", head)
                if m3:
                    dyn3 = {"汉":"汉","三国":"三国","晋":"晋","南北朝":"南北朝","隋":"隋","唐":"唐","五代":"五代","宋":"宋","元":"元","明":"明","清":"清"}[m3.group(1)]
                    if dyn3 != base:
                        contradictions.append(f"era={era} vs note「{m3.group(0)}」")
        if contradictions:
            flags.extend(contradictions)
        # 6. era 空/怪
        if not era:
            flags.append("ERA_EMPTY")
        elif era not in ("汉","三国","晋","南北朝","隋","唐","五代","宋","元","明","清","近现代","近代","现代","当代") and not any(k in era for k in ("宋","明","清","汉","唐","元","晋","隋","五代","三国","南北朝")):
            flags.append(f"ERA_ODD:{era}")
        if flags:
            print(f"[{tag}] {p['name']} era={era}")
            print(f"    note: {note}")
            print(f"    flags: {flags}")

# 4. 语义重复：条目内繁简/别名重复
print("\n\n########## DUPLICATE CHECK ##########")
for ad, v in sorted(prop.items()):
    d = json.loads((ROOT / f"data/places/{ad}.json").read_text(encoding="utf-8"))
    cur = d.get("people") or []
    seen = {}
    for p in cur:
        nm = simp(re.sub(r"\s*[（(][^）)]*[）)]\s*$", "", p.get("name", "")))
        # 简单规整：去空格
        key = nm.replace(" ", "")
        if key in seen:
            print(f"DUPLICATE in {ad}: 「{seen[key]['name']}」 vs 「{p['name']}」")
        else:
            seen[key] = p
