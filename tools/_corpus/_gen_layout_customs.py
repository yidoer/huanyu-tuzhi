"""_gen_layout_customs.py — 为 layout/customs 空缺的条目生成生成层字典。

背景：25 省 lane 的 content 字典多数只写了 summary/stats/history 等字段，
语料里的「地理环境/行政区划/交通」「民俗文化/风土人情/文化/特产」章节没被
抽取，造成 1515 条 layout 或 customs 为空。本脚本逐条从**该条目自己的**
中文维基语料（_corpus/wiki_cn/{ad}_*.txt）确定性抽取，沿山西 39 条
（_14_gen_layout.py → content_14XX_layout.py）的先例：生成层只补人工层
空着的字段，语料没有对应章节就留空——不硬凑。

抽取规则（全部可复核）：
- layout ← 正文「地理/地理环境/地理地貌/区位/地形/行政区划/交通」章节 +
  信息框的 seat（政府驻地）、area（面积）。去掉 wiki 标记（模板/链接/ref），
  按句子拼接，上限 4 段各 220 字。
- customs ← 正文标题匹配 ^(民俗|风俗|风土人情|民风民俗|民族文化|民俗文化|
  民族风情|文化|特色产业|特产|小吃|饮食|宗教) 的章节（二级以上）。
  「文化」章节常常是教育/传媒内容，只在其前 400 字内出现民俗词
  （民俗/节庆/庙会/信仰/祭祀/庙宇/民歌/舞蹈/戏曲/禁忌/婚丧）时才采用；
  特产/小吃/饮食章节整段采用。
- 输出 content_{city[:4]}_gen_layout.py 一类新文件：content_{city[:4]}_lc.py，
  命名不落在 is_overlay 识别的 _gen/_layout 后缀上的话引擎会当人工层整字段
  替换——所以**必须**用 _layout 后缀：content_{city[:4]}_layout2.py？不行，
  is_overlay 只认 _gen/_layout 结尾。故输出为 content_{city[:4]}_layout.py
  （与山西层同名模式，且各市此前无此文件）。

用法：python -I _gen_layout_customs.py [--dry]
"""
from __future__ import annotations
import json, pathlib, re, sys

try:
    from zhconv import convert as _z
    def t2s(s: str) -> str: return _z(s, "zh-cn")
except ImportError:
    from build_province_city import T2S
    def t2s(s: str) -> str: return s.translate(T2S)

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
CORPUS = HERE / "_corpus" / "wiki_cn"

# —— wiki 标记清理 ——
RE_REF = re.compile(r"<ref[^>]*/>|<ref[^>]*>.*?</ref>", re.S)
RE_COMMENT = re.compile(r"<!--.*?-->", re.S)
RE_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
RE_LINK = re.compile(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]")
RE_TAG = re.compile(r"</?[a-z][^>]*>", re.I)
RE_SPACE = re.compile(r"[ \t]+")


def clean(text: str) -> str:
    s = RE_REF.sub("", text)
    s = RE_COMMENT.sub("", s)
    # {{PRC admin/children|xx/xx/xx}} 一类纯列表模板占位无正文价值，整行丢弃
    s = re.sub(r"^\s*\{\{PRC admin[^}]*\}\}。?\s*$", "", s, flags=re.M)
    # 高速/国道/路牌类模板转成可读名：{{China Expwy Name|G72}}→G72高速、
    # {{中国国道名|210}}→210国道；{{rcb|南宁轨道交通|2|…}}→南宁轨道交通2号线
    def _expwy(m):
        return f"{m.group(1)}高速"
    def _guodao(m):
        return f"{m.group(1)}国道"
    def _rcb(m):
        return f"{m.group(1)}{m.group(2)}号线"
    s = re.sub(r"\{\{China Expwy Name\|([A-Z0-9]+)[^}]*\}\}", _expwy, s)
    s = re.sub(r"\{\{中国国道名\|([0-9]+)[^}]*\}\}", _guodao, s)
    s = re.sub(r"\{\{rcb\|([^|]+)\|([0-9]+)[^}]*\}\}", _rcb, s)
    s = re.sub(r"\{\{rint\|[^}]*\}\}", "", s)
    s = re.sub(r"\[\[File:[^\]]*\]\]", "", s)   # 图片链接无正文价值
    # {{{width|250}}} 三重括号参数：还原为默认值，否则内层 {{…}} 先被
    # 吃掉、外层模板（{{Image label|…scale={{{…}}}…}}）闭不上成残行
    s = re.sub(r"\{\{\{([^{}]*)\}\}\}", lambda m: m.group(1).split("|")[-1], s)
    # 画廊/多图模板残片：形如 "201712 XXX.jpg|常山火车站" 的行整行丢弃
    s = re.sub(r"^\s*[^\n]*?\.(?:jpg|jpeg|png|svg|gif)\|[^\n]*$", "", s, flags=re.M | re.I)
    # wikitable 行（{| |} |- |xx || yy !xx）无散文价值：逐行丢弃，
    # 否则 "   | 鼓楼街道 || 苏埠镇" 一类残行会混进抽取结果
    s = re.sub(r"^\s*[|!][^\n]*$", "", s, flags=re.M)
    # {{Columns-list|2| 一类跨行模板的「开行」单独占一行、行内闭不上，
    # 逐行清理时会整个漏成残行：行内开了 {{ 却没有 }} 的整行丢弃
    s = re.sub(r"^\s*\{\{(?:(?!}})[^\n])*$", "", s, flags=re.M)
    for _ in range(3):                       # 模板可嵌套
        s = RE_TEMPLATE.sub("", s)
    s = RE_LINK.sub(r"\1", s)                # 只还原链接，保留链接文字
    s = RE_TAG.sub("", s)
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r"。{2,}", "。", s)           # 抽取拼接产生的重复句号
    s = RE_SPACE.sub(" ", s)
    return s.strip()


def sections(wiki: str) -> list[tuple[int, str, str]]:
    """[(level, title, body)]；level=2 表示 ==xx==。"""
    out = []
    cur_level, cur_title, buf = 0, "", []
    for line in wiki.splitlines():
        m = re.match(r"^(=+)\s*(.+?)\s*\1\s*$", line)
        if m:
            if cur_title:
                out.append((cur_level, cur_title, "\n".join(buf)))
            cur_level, cur_title, buf = len(m.group(1)), m.group(2), []
        elif cur_title:
            buf.append(line)
    if cur_title:
        out.append((cur_level, cur_title, "\n".join(buf)))
    # 「。。」连标点净化在 clean() 之后由调用方处理；此处先归一语料里的
    # 繁体标题匹配（t2s 在 body_of 前对 title 应用一次即可命中两种写法）。
    return [(l, t2s(t), b) for (l, t, b) in out]


def body_of(titles: list[str], secs: list[tuple[int, str, str]], max_paras: int = 4, para_cap: int = 220) -> str:
    """收集标题（去空白精确匹配）所在**小节组**的正文（含===子节===）。"""
    picked: list[str] = []
    seen_idx = set()
    for want in titles:
        for i, (lvl, t, body) in enumerate(secs):
            if i in seen_idx or t.replace(" ", "") != want:
                continue
            # 拿本节 + 紧随其后的更低级别子节
            text_parts = [body]
            j = i + 1
            while j < len(secs) and secs[j][0] > lvl:
                text_parts.append(secs[j][2])
                j += 1
            for part in text_parts:
                for para in part.split("\n"):
                    p = clean(para)
                    tail = p.rstrip()
                    # 「XX下辖17个街道办事处：。」式整段引导句（后随 PRC-admin
                    # 模板占位）：转为完整陈述句；infobox 的 division/town/
                    # subdistrict 数字补在前面，若无则丢弃整句
                    if tail.endswith(("：。", "：")):
                        head = tail.rstrip("：。")
                        if len(head) >= 8 and ("下辖" in head or "辖" in head or "包括" in head or "分" in head):
                            picked.append(head + "。")
                        continue
                    if len(p) < 12 or tail.endswith(("、", "。。", "|", "}")):
                        continue            # 跳过孤行残句/断尾行/模板残行
                    if "{{" in p or "[[" in p or "|" in p:
                        continue            # 模板/表格/链接残骸：宁缺毋滥
                    # 段落级剔除跨行天气/表格模板的参数行（Infobox Weather、
                    # Location map 等的 "| xx = yy" 行在逐行清理后残成散文）
                    if re.match(r"^(metric|single_line|location|collapsed|jul|jun|jan|feb|mar|apr|may|aug|sep|oct|nov|dec|unit_[a-z]+|source|text|y|northwest|northeast|西北|东北|东南|西南|北|南|东|西)\b\s*=", p) \
                            or re.match(r"^[a-z_]+ ?=", p):
                        continue
                    if "*" in para or "#" in para or ":" in para[:1]:
                        p = clean(re.sub(r"[*#:]+", " ", para))
                    if p:
                        p = p.rstrip("。")      # 段尾句号统一由拼接处补
                        if p:
                            picked.append(p[:para_cap].rsplit("。", 1)[0]
                                          if len(p) > para_cap else p)
                    if len(picked) >= max_paras:
                        break
                if len(picked) >= max_paras:
                    break
            seen_idx.add(i)
            if picked:
                return re.sub(r"。{2,}", "。",
                              "。".join(picked).rstrip("。")) + "。"
    return ""


LAYOUT_TITLES = ["地理", "地理环境", "地理地貌", "地理及气候", "地理和气候", "区位", "地形", "地貌", "行政区划", "交通"]
CUSTOMS_TITLES = ["民俗文化和风土人情", "民俗文化", "民俗风情", "民俗", "风俗", "风土人情", "民风民俗", "民族文化", "民族风情", "特色产业", "特产", "小吃", "饮食", "老区文化"]
FOLK_WORDS = ("民俗", "节庆", "庙会", "信仰", "祭祀", "庙宇", "民歌", "舞蹈", "戏曲", "禁忌", "婚", "丧", "祭祀", "摆手舞", "花灯", "社火", "龙舟", "传统节日")


def customs_of(secs) -> str:
    for want in CUSTOMS_TITLES:
        for lvl, t, body in secs:
            if t.replace(" ", "") != want or lvl >= 4:
                continue
            if want in ("文化", "老区文化", "特色产业"):
                head = clean(body[:400])
                if not any(w in head for w in FOLK_WORDS):
                    continue
            paras = []
            for para in body.split("\n"):
                p = clean(re.sub(r"[*#:]+", " ", para))
                tail = p.rstrip()
                if tail.endswith("：") or tail.endswith("：。"):
                    # 「巢湖三珍为代表：」引导句：把紧跟的列表项并进来
                    items = [clean(re.sub(r"[*#:]+", " ", l)) for l in body.split("\n")]
                    items = [x for x in items if 2 <= len(x) < 30
                             and not x.endswith(("。", "："))
                             and "此外" not in x and "以下" not in x]
                    p = tail.rstrip("：。") + "有" + "、".join(items[:6]) + "。"
                    if len(p) >= 12:
                        paras.append(p[:220].rstrip("。"))
                    break
                if len(p) >= 12:
                    paras.append(p[:220].rstrip("。"))
                if len(paras) >= 4:
                    break
            if paras:
                return re.sub(r"。{2,}", "。",
                              "。".join(paras).rstrip("。")) + "。"
    return ""


def _clean_ok(v: str) -> bool:
    """旧文件里的值是否干净（可回并）：无模板/表格/链接残渣。"""
    if not isinstance(v, str) or not v.strip():
        return False
    return not ("{{" in v or "[[" in v or "|" in v or "。。" in v
                or "</" in v or re.search(r"[：:，、|\-}=]$", v.strip()))


def infobox_bits(wiki: str) -> str:
    bits = []
    m = re.search(r"\|\s*seat\s*=\s*([^\n]+)", wiki)
    if m:
        v = clean(m.group(1))
        # 嵌套模板（{{Location map|…}} 一类）清理后仍残骸、或链接被行截断
        # 成 "[[xx (yy" 的，都不可用，宁缺毋滥
        if v and "{{" not in v and "[[" not in v and "]]" not in v and len(v) < 60:
            bits.append(f"人民政府或治所驻{v}")
    return "；".join(bits)


def main() -> int:
    dry = "--dry" in sys.argv
    # 1) 找出 layout/customs 空缺的条目（人工层 + 现有生成层合并后仍为空）
    #    简化：直接看 data/places JSON（引擎产物的现状即合并结果）。
    need: dict[str, dict] = {}
    for f in sorted(PLACES.glob("*.json")):
        ad = f.stem
        if not (len(ad) == 6 and ad.isdigit()):
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        lac = not (d.get("layout") or "").strip()
        cus = not (d.get("customs") or "").strip()
        if lac or cus:
            need[ad] = {"name": d["name"], "layout": lac, "customs": cus}
    print(f"待补条目 {len(need)}")

    # 2) 逐条抽取，按 city[:4] 分组写文件
    out: dict[str, dict[str, dict]] = {}
    n_l = n_c = n_none = 0
    # 自产 content_{city}_layout.py 里的存量条目也纳入重抽：旧值可能来自
    # 修正前的抽取规则（模板残行/半截链接），重抽为空就让该条自然落出
    for p in sorted(HERE.glob("content_*_layout.py")):
        txt = p.read_text(encoding="utf-8")
        if "由 _gen_layout_customs.py 生成" not in txt.splitlines()[0]:
            continue
        m2 = re.search(r"CONTENT\s*=\s*(\{.*?\n\})", txt, re.S)
        if not m2:
            continue
        try:
            old = eval(m2.group(1))  # noqa: S307 — 自产文件
        except Exception:
            continue
        for ad, fields in old.items():
            if ad not in need:
                d = json.loads((PLACES / f"{ad}.json").read_text(encoding="utf-8")) \
                        if (PLACES / f"{ad}.json").exists() else None
                if d is None:
                    continue
                need[ad] = {"name": d["name"], "layout": True, "customs": True}
            else:
                # places JSON 里可能已被引擎用旧坏值填上（layout 判为「非空」），
                # 但旧值来自修正前的规则——自产文件里的条目一律强制重抽
                need[ad]["layout"] = True
                need[ad]["customs"] = True
    for ad, info in sorted(need.items()):
        cf = CORPUS / f"{ad}_{info['name']}.txt"
        if not cf.exists():
            cand = sorted(CORPUS.glob(f"{ad}_*.txt"))
            if not cand:
                n_none += 1
                continue
            cf = cand[0]
        wiki = cf.read_text(encoding="utf-8")
        secs = sections(wiki)
        entry = {}
        if info["layout"]:
            v = body_of(LAYOUT_TITLES, secs)
            if not v:
                v = infobox_bits(wiki)
            if v:
                entry["layout"] = t2s(v)
                n_l += 1
        if info["customs"]:
            v = customs_of(secs)
            if v:
                entry["customs"] = t2s(v)
                n_c += 1
        if entry:
            out.setdefault(ad[:4], {})[ad] = entry

    # 3) 写 content_{city}_layout.py：本脚本自产文件整文件重写（含落出
    # 的条目）；非自产文件（如山西层）才走并键，避免覆盖人工产物。
    written = removed = 0
    if not dry:
        for city, entries in sorted(out.items()):
            p = HERE / f"content_{city}_layout.py"
            old = {}
            is_ours = False
            if p.exists():
                txt = p.read_text(encoding="utf-8")
                is_ours = "由 _gen_layout_customs.py 生成" in txt.splitlines()[0]
                m2 = re.search(r"CONTENT\s*=\s*(\{.*?\n\})", txt, re.S)
                if m2 and not is_ours:
                    try:
                        old = eval(m2.group(1))  # noqa: S307 — 自产文件
                    except Exception:
                        old = {}
            if is_ours:
                # 本脚本自产：抽取结果优先，旧文件里抽取不到的干净值回并
                # （上一版抽取器抽到、本轮更严规则落空的正文），残渣不回并
                good_old = {ad: {k: v for k, v in e.items() if _clean_ok(v)}
                            for ad, e in old.items()}
                entries = {**good_old, **entries}
                entries = {ad: e for ad, e in entries.items() if e}
                if not entries:
                    p.unlink()
                    removed += 1
                    continue
            lines = [f"# content_{city}_layout.py — 由 _gen_layout_customs.py 生成，勿手改",
                     "# layout/customs 逐条取自该条目自己的中文维基语料章节，S2；语料无对应章节的条目不列。"]
            # 判断该市哪些字段来自本文件
            any_c = any("customs" in e for e in entries.values())
            head_note = "# customs 同样来自语料「民俗/特产」等章节。" if any_c else ""
            if head_note:
                lines[1] += head_note
            lines.append("CONTENT = {")
            for ad in sorted(entries):
                fields = entries[ad]
                kv = ", ".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items())
                lines.append(f"    {json.dumps(ad, ensure_ascii=False)}: {{{kv}}},")
            lines.append("}")
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")
            written += 1
    print(f"layout 抽到 {n_l} 条，customs 抽到 {n_c} 条，无语料/章节缺 {n_none} 条，写 {written} 个文件、删空 {removed} 个" + ("（dry run）" if dry else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
