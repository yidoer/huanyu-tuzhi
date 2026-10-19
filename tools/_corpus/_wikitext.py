"""_wikitext.py — 中文维基 raw wikitext 清洗工具（供生成层脚本共用）。

本仓库已有若干处「去 wiki 标记」的小函数（_c3233_climate_build.plain 等），但都
只处理单层 {{...}}：`{{Weather box|...{{convert|...}}...}}` 这种嵌套模板会让
非贪婪正则**只吃掉内层**，外层残骸（`|Jan high C = 10.7` 之类）就漏进正文。
这里用真正的花括号配对扫描。

另一个坑：这些语料是**繁体**，而条目是简体（本仓库在案：zhconv 归一后再逐字比对）。
清洗只做「去标记」，繁简归一出调用方按需做（引擎 --simplify 或本模块 to_simplified）。
"""
from __future__ import annotations

import re

# --- 花括号 / 方括号配对 -------------------------------------------------

def _strip_balanced(text: str, open_s: str, close_s: str, keep_inner: bool) -> str:
    """把成对的 {{...}} / {{{...}}} 去掉；keep_inner 时保留内部文本。

    从右往左扫，用栈匹配，避免嵌套模板把正则骗过去。
    """
    out = []
    i = 0
    n = len(text)
    depth = 0
    start = -1
    while i < n:
        if text.startswith(open_s, i):
            if depth == 0:
                start = i
            depth += 1
            i += len(open_s)
            continue
        if text.startswith(close_s, i) and depth > 0:
            depth -= 1
            if depth == 0:
                if keep_inner:
                    out.append(text[start + len(open_s):i])
                # 丢弃整段
                i += len(close_s)
                start = -1
                continue
            i += len(close_s)
            continue
        if depth == 0:
            out.append(text[i])
        i += 1
    if depth > 0 and start >= 0:
        # 未闭合：原样保留，宁可留标记也不要吃掉后面整篇
        out.append(text[start:])
    return "".join(out)


def strip_templates(text: str) -> str:
    """去掉全部 {{...}}（含嵌套）。表格 {| ... |} 另行处理。"""
    return _strip_balanced(text, "{{", "}}", keep_inner=False)


def strip_tables(text: str) -> str:
    """去掉 wikitable：{| 开头、|} 结尾。"""
    out, i = [], 0
    lines = text.split("\n")
    depth = 0
    for ln in lines:
        s = ln.lstrip()
        if s.startswith("{|"):
            depth += 1
            continue
        if s.startswith("|}") and depth:
            depth -= 1
            continue
        if depth == 0:
            out.append(ln)
    return "\n".join(out)


REF_RE = re.compile(r"<ref[^>/]*?/>|<ref[^>]*?>.*?</ref>", re.S | re.I)
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
TAG_RE = re.compile(r"</?[A-Za-z][^>]*>")
LINK_RE = re.compile(r"\[\[([^\[\]|]*)\|([^\[\]]*)\]\]")
LINK_PLAIN_RE = re.compile(r"\[\[([^\[\]]*)\]\]")
EXT_LINK_RE = re.compile(r"\[(?:https?|ftp)://[^\s\]]+\s*([^\]]*)\]")
BARE_URL_RE = re.compile(r"(?:https?|ftp)://[^\s\]}|]+")


def strip_links(text: str) -> str:
    text = LINK_RE.sub(lambda m: m.group(2), text)
    text = LINK_PLAIN_RE.sub(lambda m: m.group(1), text)
    # 文件/分类链接整条丢弃
    return text


def clean(text: str) -> str:
    """raw wikitext → 可读散句。不做繁简归一。"""
    text = COMMENT_RE.sub(" ", text)
    text = REF_RE.sub(" ", text)
    text = strip_tables(text)
    text = strip_templates(text)
    text = strip_links(text)
    text = EXT_LINK_RE.sub(lambda m: (m.group(1) or ""), text)
    text = BARE_URL_RE.sub("", text)
    text = TAG_RE.sub(" ", text)
    text = text.replace("'''", "").replace("''", "")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def to_simplified(s: str) -> str:
    try:
        from zhconv import convert
    except ImportError:                     # 与 build_province_city.t2s 同策略
        return s
    return convert(s, "zh-cn")


# --- 章节切分 -----------------------------------------------------------

HEAD_RE = re.compile(r"^(={2,4})\s*(.+?)\s*\1\s*$", re.M)


def sections(text: str) -> dict[str, str]:
    """{标题: 正文}，标题取最内层（== 与 === 都收）。同级或更高级标题处收尾。"""
    marks = [(m.start(), m.end(), m.group(2).strip(), len(m.group(1)))
             for m in HEAD_RE.finditer(text)]
    out: dict[str, str] = {}
    for i, (s, e, name, lvl) in enumerate(marks):
        end = len(text)
        for s2, _e2, _n2, l2 in marks[i + 1:]:
            if l2 <= lvl:
                end = s2
                break
        body = text[e:end]
        if name not in out or len(body) > len(out[name]):
            out[name] = body
    return out


def lead(text: str) -> str:
    """首段：第一个 '''X''' 之后到第一个标题/空行之间的正文。

    去掉 infobox 后，条目的第一段定义句就是 summary 的天然来源。
    """
    body = strip_templates(strip_tables(text))
    body = COMMENT_RE.sub(" ", body)
    body = REF_RE.sub(" ", body)
    m = re.search(r"'''(.{1,40}?)'''(.*?)(?=\n\s*\n|\n=)", body, re.S)
    if not m:
        return ""
    head, rest = m.group(1), m.group(2)
    txt = clean(head + rest)
    return txt
