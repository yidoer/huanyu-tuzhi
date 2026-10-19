"""_tmp_hn_ich_fetch.py — 抓取河南文化网「项目名录」各批国家级非遗页面（GB18030）。

审计发现：仓库的 ICH 审计脚本硬编码湖北页面，河南 142 条国家级非遗 claim
无寄存器可核。本脚本按湖北先例抓河南官方名录，缓存到 _corpus/web/ 下，
供后续建 _index/41_ich_by_county.json。

页面编码是 GB18030（不是 UTF-8），必须显式解码，否则中文全乱。
"""
from __future__ import annotations

import pathlib
import re
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "web"
UA = "Mozilla/5.0 (compatible; gazetteer-pipeline/1.0; research use)"


def get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        raw = r.read()
    for enc in ("gb18030", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("gb18030", errors="replace")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    # 目录页：列出各批名录的 details 链接
    idx = get("http://www.hawh.cn/hawh/heritage/directory/index.html")
    (OUT / "ich_henan_index.html").write_text(idx, encoding="utf-8")
    links = re.findall(r'href="([^"]*details\.html\?id=\d+)"[^>]*>([^<]{2,60})', idx)
    print(f"index len {len(idx)}; links {len(links)}")
    for u, t in links:
        print("  ", t.strip(), "->", u)

    # 已知的第一批扩展项目页
    known = {
        "ich_henan_b1ext.html": "http://www.hawh.cn/hawh/heritage/directory/details.html?id=104113060784967377",
    }
    for fn, url in known.items():
        h = get(url)
        (OUT / fn).write_text(h, encoding="utf-8")
        txt = re.sub(r"<[^>]+>", " ", h)
        txt = re.sub(r"\s+", " ", txt)
        print(f"\n{fn}: len {len(h)}")
        print("   ", txt[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
