"""Scratch: dump the main body of cached web2 pages (3408 corpus)."""
from __future__ import annotations

import pathlib
import sys

sys.argv = ["x"]
src = (pathlib.Path(__file__).parent / "_h2t.py").read_text(encoding="utf-8")
exec(src.replace('if __name__', 'if 0 and __name__'))

HERE = pathlib.Path(__file__).parent
MARK = "您当前所在的位置"
FOOT = ["主办单位", "打印", "关闭", "网站地图", "上一篇", "Copyright"]

for name in sys.argv[1:] or ["yixiu", "yx_yxjj"]:
    t = to_text((HERE / "_corpus" / "web2" / f"{name}.html").read_text(encoding="utf-8", errors="replace"))
    i = t.rfind(MARK)
    body = t[i:] if i >= 0 else t
    cut = len(body)
    for m in FOOT:
        j = body.find(m)
        if j > 200:
            cut = min(cut, j)
    print("##########", name)
    print(body[:cut][:9000])
    print()
