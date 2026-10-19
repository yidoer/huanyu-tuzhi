"""_scan_corpus_identity.py — 全语料逐一核对「这篇是不是我要的那一篇」。

**为什么需要它**：这一轮撞到几份**抓错主题**的语料，形状各不相同，单点判据都漏：

  * `460302 南沙区` —— 抓到的是**广州市**南沙区（同名不同市）；
  * `220104 朝阳区` —— 抓到的是**北京市**朝阳区；
  * `152528/152530 镶黄旗/正蓝旗` —— 抓到的是**清代八旗旗份**，压根不是行政区。

**先说不能用什么判据。** 最直觉的「信息框 admincode ≠ 文件名 admincode」**基本没用**：
全语料 193 条命中里绝大多数是**良性的旧码**——改名/撤县设区后，维基信息框常仍写着
旧 adcode（130708 万全区 写 130729 万全县、230113 双城区 写 230182 双城市…），
那是条目的历史注记，不是抓错了文章。照它改语料只会把对的东西改错。

**什么判据才作数：`Belong`（隶属）与本站自己的父子关系对不上。**
一篇行政区域条目的信息框一定写清它是谁的下一级；抓错城市/省份时，这个字段必然指向
别处。而「改名前的旧码」不影响 Belong —— 万全区不管写哪个 adcode，Belong 都是
「河北省张家口市」。实测 220104、460302、230506、360103 全部只在这一条上现形，
而上面那一百多条良性旧码一条都不误报。

三种情形分开报，处置方式不同：
  * **父级不符** —— 最可能是抓错文章，要人工看；
  * **无行政区信息框** —— 可能抓错主题（八旗那两条），也可能是省级条目用别的模板；
  * 只 admincode 不符 —— 良性旧码，默认不报（`--codes` 才列）。

用法：
    python -I _scan_corpus_identity.py            # 父级不符 + 无信息框
    python -I _scan_corpus_identity.py --codes    # 连旧码差异一起列
"""
from __future__ import annotations

import glob
import json
import os
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WIKI = HERE / "_corpus" / "wiki_cn"
PLACES = ROOT / "data" / "places"

ADMIN_BOX = re.compile(
    r"Infobox\s*China\s*(County|Prefecture|province)"
    r"|Infobox\s*CnCity|Infobox\s*settlement|Infobox\s*xianjishi"
    r"|Infobox_China_County|中国行政管理区", re.I)


def to_simp(s: str) -> str:
    try:
        from zhconv import convert
        return convert(s, "zh-cn")
    except Exception:
        return s


def strip_marks(s: str) -> str:
    """去掉 wikitext 标记，只留字：[[a|b]]→b，{{x|y}}→y，''' '' → 空。"""
    s = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", s or "")
    s = re.sub(r"\[\[([^\]]*)\]\]", r"\1", s)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    return re.sub(r"['\s　]", "", s)


def field(text: str, *keys: str) -> str:
    """取信息框某字段的值。

    两个坑，都会把正确的条目报成「父级不符」：

      * **值里带管道链**：`Belong = [[中华人民共和国|中国]][[上海市]]`，
        朴素地按 `[^\\n|]*` 取，会在第一个 `|` 处截断成 `[[中华人民共和国`。
        所以要先跳过 `[[…]]` 内部的 `|`。
      * **`state` 这个键名到处撞**：`{{multiple image|…|state=collapsed}}`
        里也有 `state=`，取到的是 `collapsed}}`。父级判断**不认 state**，
        只认 Belong/所属/province/省 —— 少一个来源，胜过一堆假阳。
    """
    for k in keys:
        for m in re.finditer(r"\|\s*" + k + r"\s*=", text):
            i, out, depth = m.end(), [], 0
            while i < len(text):
                c = text[i]
                if text.startswith("[[", i):
                    depth += 1
                    out.append("[[")
                    i += 2
                    continue
                if text.startswith("]]", i) and depth:
                    depth -= 1
                    out.append("]]")
                    i += 2
                    continue
                if c in "|\n" and depth == 0:
                    break
                out.append(c)
                i += 1
            v = "".join(out).strip()
            if v:
                return v
    return ""


def parent_names() -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    name, par = {}, {}
    for f in sorted(PLACES.glob("*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        name[o["adcode"]] = o["name"]
        if o.get("parent"):
            par[o["adcode"]] = o["parent"]
    prov = {k: name.get(k[:2] + "0000", "") for k in name}
    return name, par, prov


def main() -> int:
    show_codes = "--codes" in sys.argv
    name, par, prov = parent_names()
    hard: list[str] = []
    nobox: list[str] = []
    codes: list[str] = []
    ok = 0
    for f in sorted(glob.glob(str(WIKI / "*.txt"))):
        base = os.path.basename(f)
        ad, fname = base[:6], base[7:-4]
        if not ad.isdigit() or len(ad) != 6 or ad not in name:
            continue
        text = pathlib.Path(f).read_text(encoding="utf-8")
        own = name[ad]
        city = name.get(par.get(ad, ""), "")
        pv = prov.get(ad, "")

        code = re.sub(r"[^0-9]", "", field(text, "admincode", "admin_code"))
        if code and code != ad:
            codes.append(f"  {ad} {own:<12} 信息框 admincode={code}（多为良性旧码）")

        belong = strip_marks(field(text, "Belong", "belong", "所属",
                                   "province", "省"))
        b = to_simp(belong)
        hit = False
        if b:
            # 本级是省时，父级不存在，比对自己名字
            for cand in ([own] if ad.endswith("0000") else [city, pv]):
                c = to_simp(cand)
                if c and (c in b or b in c):
                    hit = True
            if not hit and own and to_simp(own) in b:
                hit = True
            if not hit:
                hard.append(f"  {ad} {own:<12} 信息框 Belong「{belong}」"
                            f" 与本站父级（{city or pv}）不符  ← 疑抓错文章")
                continue

        if not ADMIN_BOX.search(text[:4000]):
            nobox.append(f"  {ad} {own:<12} 前 4000 字无行政区信息框")
            continue
        ok += 1

    print(f"核对 {ok + len(hard) + len(nobox)} 份语料：{ok} 份自证一致\n")
    if hard:
        print(f"== 父级不符（{len(hard)}，最可能是抓错文章）")
        print("\n".join(hard))
    if nobox:
        print(f"\n== 无行政区信息框（{len(nobox)}，省级条目属正常，其余要人看）")
        print("\n".join(nobox))
    if show_codes and codes:
        print(f"\n== 仅 admincode 为旧码（{len(codes)}，良性，默认不报）")
        print("\n".join(codes))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
