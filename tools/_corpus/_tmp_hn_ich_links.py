"""_tmp_hn_ich_links.py — 列出河南文化网名录页的附件链接（只读）。"""
from __future__ import annotations

import html
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
WEB = HERE / "_corpus" / "web"


def main() -> int:
    for p in sorted(WEB.glob("ich_henan_*.html")):
        s = p.read_text(encoding="utf-8")
        print(f"\n=== {p.name} ===")
        found = False
        for m in re.finditer(r"""href=["']([^"']+)["'][^>]*>([^<]{0,80})""", s):
            u, t = m.group(1), html.unescape(m.group(2)).strip()
            low = u.lower()
            if (any(k in low for k in (".doc", ".xls", ".pdf", "upload", "file", "download"))
                    or "附件" in t or "下载" in t):
                print(f"  {t!r} -> {u}")
                found = True
        if not found:
            print("  （无附件链接；正文为表格或纯文本）")
            rows = len(re.findall(r"<tr[^>]*>", s))
            print(f"  表格行数：{rows}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
