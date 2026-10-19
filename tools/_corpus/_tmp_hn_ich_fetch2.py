"""_tmp_hn_ich_fetch2.py — 枚举并抓取河南文化网项目名录各批页面（GB18030）。

index.html 里出现的 id 就是各篇详情页；抓下来后按标题分类，只保留
「国家级非物质文化遗产…名录」类页面（传承人名单不是名录，另存备用）。
"""
from __future__ import annotations

import pathlib
import re
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web"
UA = "Mozilla/5.0 (compatible; gazetteer-pipeline/1.0; research use)"
BASE = "http://www.hawh.cn/hawh/heritage/directory/details.html?id="


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        raw = r.read()
        ctype = r.headers.get("Content-Type", "")
    # 先用 header 声明的编码；解出的文本若含典型乱码特征（'锛'/'鐪'/'涓' 混排）再换另一种。
    order = ["gb18030", "utf-8"]
    if "utf-8" in ctype.lower():
        order = ["utf-8", "gb18030"]
    first = None
    for enc in order:
        try:
            t = raw.decode(enc)
        except UnicodeDecodeError:
            t = raw.decode(enc, errors="replace")
        if first is None:
            first = t
        # 乱码探测器：GB18030 误读 UTF-8 时常见「锛/鐪/涓/鍥/鐗」密集出现
        bad = sum(t.count(c) for c in "锛鐪涓鍥鐗鎴鏂鍜闈夌")
        good = len(re.findall(r"[\u4e00-\u9fff]", t))
        if bad < max(3, good * 0.05):
            return t
    return first or ""


def title_of(h: str) -> str:
    m = re.search(r"<title>(.*?)</title>", h, re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else "?"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    idx = (OUT / "ich_henan_index.html").read_text(encoding="utf-8")

    # 收集 index 里所有 id（含分页隐藏项）
    ids = sorted(set(re.findall(r"id=(\d+)", idx)))
    print(f"ids on index: {len(ids)}")

    # 逐页抓，按标题归类
    keep: list[tuple[str, str, str]] = []
    for i in ids:
        try:
            h = get(BASE + i)
        except Exception as e:
            print(f"  {i} FAIL {e}")
            continue
        t = title_of(h)
        rows = len(re.findall(r"<tr[^>]*>", h))
        print(f"  {i} {t!r} rows={rows} len={len(h)}")
        if "名录" in t:
            keep.append((i, t, h))

    print(f"\n名录类页面 {len(keep)} 个，写盘：")
    for i, t, h in keep:
        safe = re.sub(r"[^\w\u4e00-\u9fff]+", "_", t)[:60]
        fn = OUT / f"ich_henan_{safe}.html"
        fn.write_text(h, encoding="utf-8")
        print(f"  {fn.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
