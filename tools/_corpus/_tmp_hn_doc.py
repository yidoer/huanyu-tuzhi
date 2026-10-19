"""_tmp_hn_doc.py — 从 OLE2 二进制 .doc 提取中文文本（无外部依赖）。

河南文化网的《河南省第二批国家级非物质文化遗产项目名录》只有 .doc 附件，
环境里没有 LibreOffice/antiword。中文 Word 文档的正文按 UTF-16LE 存于
WordDocument 流，直接扫 UTF-16LE 码位即可拿到表格文字（会带少量控制字符）。

输出：_corpus/txt_41/ich_henan_b2.txt（每行一段），供后续解析。
"""
from __future__ import annotations

import pathlib
import re
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "_corpus" / "web" / "ich_henan_b2.doc"
OUTDIR = HERE / "_corpus" / "txt_41"


def main() -> int:
    raw = SRC.read_bytes()
    print(f"bytes: {len(raw)}")

    # 扫 UTF-16LE：取「可打印中文/ASCII」连续段
    text = raw.decode("utf-16-le", errors="ignore")

    # 只保留中英文数字与常用标点，其余（控制字符/私有区）换成分隔
    keep = []
    for ch in text:
        cat = unicodedata.category(ch)
        if ch in "\r\n\t":
            keep.append("\n")
        elif cat[0] in "LN" or ch in "（）()、，。；：-—―·《》〈〉「」“”\"'/%．":
            keep.append(ch)
        elif "\u4e00" <= ch <= "\u9fff":
            keep.append(ch)
        else:
            keep.append("\x00")
    s = "".join(keep)

    # 以连续 NUL 为分隔，取长度>=2 的片段
    frags = [f.strip() for f in re.split(r"\x00+", s)]
    frags = [f for f in frags if len(f) >= 2]
    # 过滤纯数字/纯符号
    frags = [f for f in frags if re.search(r"[\u4e00-\u9fffA-Za-z]", f)]

    OUTDIR.mkdir(parents=True, exist_ok=True)
    out = OUTDIR / "ich_henan_b2.txt"
    out.write_text("\n".join(frags), encoding="utf-8")
    print(f"fragments: {len(frags)} → {out}")
    for f in frags[:40]:
        print("  ", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
