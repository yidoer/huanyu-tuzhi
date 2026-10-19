"""_c3233_climate_build.py — 为江苏(32)/浙江(33)缺 climate 的条目生成气候提案。

输入（全部离线，只读缓存与语料，不联网）：
  A. 条目语料里的**内嵌** `{{Weather box}}`（射阳县、灌云县、海安市…）
  B. `_corpus/climate_tmpl/<地名>气候数据.txt`（_c3233_climate_probe.py 抓的模板）
  C. `_corpus/climate_tmpl/城市.txt`（地级市条目语料本身，模板名为「市名」时的兜底）

输出 `_climate_prop32.json` / `_climate_prop33.json`，**只提案，不写 data/**。

取值规则（与仓库既有 _climate_from_template.py 一致，逐条可复核）：
  - 一月均温 / 七月均温    ← 各月 mean C（模板直接写明，非推算）
  - 年平均气温             ← 12 个月 mean C 的算术平均
  - 年降水量               ← 12 个月 precipitation mm 之和
  - 极端最高/最低气温      ← 只在模板确实给了 record high/low C 时才写；
    没有就宁缺 —— **绝不**用月平均高温冒充极值（仓库已犯过一次的错）。
  - 气候类型 / 特征        ← 正文或模板 `location` 里的散句；没有则留空。

用法：python -I _c3233_climate_build.py
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki_cn"
TMPL = HERE / "_corpus" / "climate_tmpl"

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def num(s: str) -> float | None:
    s = s.replace("−", "-").replace("–", "-").strip()
    m = re.match(r"^-?\d+(?:\.\d+)?$", s)
    return float(m.group(0)) if m else None


def parse_box(raw: str) -> dict:
    """从一个 {{Weather box}} 里读出月均值、月降水与极值。"""
    out: dict = {"mean": {}, "precip": {}, "hi_rec": {}, "lo_rec": {}, "period": ""}
    m = re.search(r"\|\s*location\s*=\s*([^\n|]+)", raw)
    if m:
        out["period"] = clean_period(m.group(1))
    for line in raw.split("\n"):
        line = line.strip()
        if not line.startswith("|") or "=" not in line:
            continue
        k, _, v = line[1:].partition("=")
        k, v = k.strip(), v.strip()
        mm = re.match(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(.*)$", k)
        if not mm:
            continue
        mon, field = mm.group(1), mm.group(2).strip().lower()
        x = num(v)
        if x is None:
            continue
        if field == "mean c":
            out["mean"][mon] = x
        elif field == "precipitation mm":
            out["precip"][mon] = x
        elif field == "record high c":
            out["hi_rec"][mon] = x
        elif field == "record low c":
            out["lo_rec"][mon] = x
    return out


def boxes(raw: str) -> list[str]:
    """抽出 raw 里全部 {{Weather box ...}} 的文本（花括号配对计数）。"""
    out = []
    for m in re.finditer(r"\{\{\s*Weather box", raw, re.I):
        i, depth = m.start(), 0
        while i < len(raw):
            if raw.startswith("{{", i):
                depth += 1
                i += 2
                continue
            if raw.startswith("}}", i):
                depth -= 1
                i += 2
                if depth == 0:
                    out.append(raw[m.start():i])
                    break
                continue
            i += 1
    return out


def climate_of(raw: str) -> dict:
    for b in boxes(raw):
        box = parse_box(b)
        cl: dict = {}
        per = f"（{box['period']}）" if box["period"] else ""
        if len(box["mean"]) == 12:
            cl["一月均温"] = f"{box['mean']['Jan']:g}℃{per}"
            cl["七月均温"] = f"{box['mean']['Jul']:g}℃{per}"
            cl["年平均气温"] = f"{sum(box['mean'].values()) / 12:.1f}℃{per}"
        if len(box["precip"]) == 12:
            cl["年降水量"] = f"{sum(box['precip'].values()):g} 毫米{per}"
        if box["hi_rec"]:
            cl["极端最高气温"] = f"{max(box['hi_rec'].values()):g}℃{per}"
        if box["lo_rec"]:
            cl["极端最低气温"] = f"{min(box['lo_rec'].values()):g}℃{per}"
        if cl:
            return cl
    return {}


SEC = re.compile(r"^(=+)\s*(.+?)\s*=+\s*$", re.M)
CLIM_SEC = {"气候", "氣候", "气候条件", "氣候條件", "气候特征", "氣候特徵",
            "气候概况", "气候环境", "氣候環境"}


def plain(body: str) -> str:
    """去掉 wiki 标记，只留可读散句。"""
    body = re.sub(r"\{\{[^{}]*\}\}", " ", body)
    body = re.sub(r"<ref[^>]*>.*?</ref>", " ", body, flags=re.S)
    body = re.sub(r"<ref[^>]*/>", " ", body)
    body = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", body)
    body = re.sub(r"\[\[([^\]]*)\]\]", r"\1", body)
    body = re.sub(r"''+", "", body)
    return re.sub(r"\s+", " ", body).strip()


def clean_text(text: str) -> str:
    """去掉内嵌 {{Weather box}} 后再做散句提取 —— 否则表格会被当成正文特征。"""
    for b in boxes(text):
        text = text.replace(b, " ")
    return text


TYPE_RE = re.compile(r"(?:属|屬|为|為|是|处|處|地[\s]*处)?\s*("
                     r"[^，,。；;\s]{0,30}?(?:季风气候|季風氣候|季风性气候|季風性氣候|"
                     r"湿润气候|濕潤氣候|湿润季风气候|季风气候区|"
                     r"大陆性气候|大陸性氣候|大陆性季风气候|"
                     r"亚热带气候|亞熱帶氣候|亚热带季风气候|亚热带湿润气候|"
                     r"温带气候|溫帶氣候|暖温带季风气候|暖溫帶季風氣候|"
                     r"海洋性气候|海洋性氣候|海洋性季风气候|"
                     r"湿润型气候|半湿润季风气候|气候区|氣候區))")


def type_of(prose: str, place: str) -> str:
    """从散句里剥出「气候类型」，并去掉句首的地名与「气候属于」这类提示词。"""
    m = TYPE_RE.search(prose)
    if not m:
        return ""
    t = m.group(1).strip("，,。；; 、")
    for pre in (place, place.rstrip("市")):
        if pre and t.startswith(pre):
            t = t[len(pre):]
    t = re.sub(r"^(?:的气候|的氣候|气候|氣候)?(?:属于|屬於|属|屬|为|為|是|处|處)", "", t)
    return t.strip("，,。；; 、")


def clean_period(period: str) -> str:
    """模板 location 的括号注释：去掉内链方括号，修掉「镇江市市丹徒区」这类重复。"""
    p = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", period)
    p = re.sub(r"\[\[([^\]]*)\]\]", r"\1", p)
    p = re.sub(r"^(.{2,4}市)市", r"\1", p)
    return re.sub(r"\s+", " ", p).strip()


def prose_of(text: str) -> str:
    """气候类型 / 特征 的来源，按可靠度依次退让：

    1. 正文「气候」小节（最可靠，是条目自己的论述）；
    2. 信息框的 `| climate =` 字段（条目自己声明，但只有类型、无描述）；
    3. 全文任意处「属/为……气候」的句子（如「建邺区属北亚热带湿润气候」）。
    """
    ms = list(SEC.finditer(text))
    for i, m in enumerate(ms):
        if m.group(2).strip() in CLIM_SEC:
            end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
            body = plain(text[m.end():end])
            if type_of(body, ""):
                return body
    m = re.search(r"\|\s*climate\s*=\s*([^\n|}]+)", text)
    if m and type_of(plain(m.group(1)), ""):
        return plain(m.group(1))
    m = re.search(r"[^。\n]{0,60}(?:属|屬|为|為)[^。\n]{0,20}(?:气候|氣候)[^。\n]{0,140}。", text)
    return plain(m.group(0)) if m else ""


def main() -> int:
    for prefix in ("32", "33"):
        prop: dict = {}
        for f in sorted(PLACES.glob(f"{prefix}*.json")):
            o = json.loads(f.read_text(encoding="utf-8"))
            ad, name = o["adcode"], o["name"]
            if ad.endswith("0000") or o.get("climate"):
                continue
            cl: dict = {}
            src = ""
            # A. 条目语料里的内嵌表格
            wf = WIKI / f"{ad}_{name}.txt"
            text = wf.read_text(encoding="utf-8") if wf.exists() else ""
            if text:
                cl = climate_of(text)
                if cl:
                    src = "inline"
            # B/C. {{地名气候数据}} 模板（缓存里可能是地级市名或条目自身名）
            if not cl:
                for cand in (name, name.rstrip("市")):
                    tf = TMPL / f"{cand}气候数据.txt"
                    if not tf.exists():
                        tf = TMPL / f"{cand}氣候數據.txt"
                    if not tf.exists():
                        continue
                    cl = climate_of(tf.read_text(encoding="utf-8"))
                    if cl:
                        src = f"template:{cand}气候数据"
                        break
            # 散句：气候类型 / 特征（表格给不了的东西）
            prose = ""
            if text:
                prose = prose_of(clean_text(text))
            if not prose and src.startswith("template:"):
                prose = prose_of(clean_text(
                    (TMPL / f"{src[9:]}.txt").read_text(encoding="utf-8")))
            if prose:
                t = type_of(prose, name)
                if t:
                    cl["气候类型"] = t
                # 「特征」只在散句确实比类型名多出描述时才收：像
                # 「建邺区属北亚热带湿润气候。」这种只是把类型复述一遍的，
                # 收进来只会让 特征 与 气候类型 重复。
                if len(prose) - len(t or "") >= 10 and prose not in cl.values():
                    cl["特征"] = prose
            if cl:
                prop[ad] = {"name": name, "from": src, "climate": cl,
                            "prose_raw": prose}
        out = HERE / f"_climate_prop{prefix}.json"
        out.write_text(json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"== {prefix}: 提案 {len(prop)} 条 -> {out.name}")
        for ad, v in sorted(prop.items()):
            print(f"   {ad} {v['name']:8} [{v['from']}] {list(v['climate'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
