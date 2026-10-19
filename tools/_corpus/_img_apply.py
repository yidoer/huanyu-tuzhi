"""_img_apply.py — 从候选图里挑「与条目明确相关」的图写进条目。

保守策略（宁缺毋滥，绝不把无关照片挂到条目上）：
  候选图只有在**标题或描述**里命中下列之一时才采用：
    1. 该条目的 sights 名称（如「中山陵」）
    2. 该条目自身名称（如「南京市」「顺德区」）
  否则丢弃。通过地理检索（geosearch）捞上来、但标题看不出是这个地方的图
  一律不用——那正是会挂错图的来源。

只补**空的** images；每条目最多 MAXN 张；全部自由授权（候选阶段已过滤）。
写入 images[].src 为共享资源原图 URL，随后用 tools/fetch_images.py --prefix
下载为 assets/img/{adcode}-{n}.jpg 并把 src 改写成站内路径。

用法：
    python -I _img_apply.py 32 33 35 44        # 写入
    python -I _img_apply.py 32 --dry-run       # 只报告
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
MAXN = 3


def strip_file(title: str) -> str:
    """File:Sun Yat-sen Mausoleum (中山陵）.jpg → 去掉前缀/扩展的可比文本。"""
    t = title[5:] if title.startswith("File:") else title
    return re.sub(r"\.(jpg|jpeg|png|webp|gif|tif)$", "", t, flags=re.I)


def relevant(cand: dict, names: list[str]) -> str | None:
    """返回命中的条目名（用于写 caption），不相关返回 None。"""
    hay = (strip_file(cand["title"]) + " " + (cand.get("desc") or "")).lower()
    for n in names:
        if n and len(n) >= 2 and n.lower() in hay:
            return n
    return None


def apply(prefix: str, dry: bool) -> int:
    cand = json.loads((HERE / f"_img_cand_{prefix}.json").read_text(encoding="utf-8"))
    n = 0
    for ad, v in sorted(cand.items()):
        f = PLACES / f"{ad}.json"
        if not f.exists():
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("images"):
            continue                       # 已有图，不动
        sights = [s.get("name") for s in (o.get("sights") or []) if s.get("name")]
        names = [o["name"]] + sights
        # 名称里带括号的取主名；太泛的地名（「城区」）当作不可靠，去掉
        names = [re.split(r"[（(]", x)[0].strip() for x in names]
        names = [x for x in names if len(x) >= 2 and x not in ("城区", "郊区", "矿区")]

        picked: list[dict] = []
        seen: set[str] = set()
        for c in v["candidates"]:
            if len(picked) >= MAXN:
                break
            hit = relevant(c, names)
            if not hit:
                continue
            # 同一景点只取一张
            if hit in seen:
                continue
            seen.add(hit)
            # 景点名就是条目名时别写成「溧水区（溧水区）」
            cap = hit if hit == o["name"] else f"{hit}（{o['name']}）"
            picked.append({
                "src": c["url"],
                "caption": cap,
                "credit": c["artist"],
                "license": c["license"],
                "source": c["page"],
            })
        if not picked:
            continue
        if dry:
            print(f"  [{ad}] {o['name']} 将取 {len(picked)} 张: "
                  + ", ".join(p["caption"] for p in picked))
            n += len(picked)
            continue
        o["images"] = picked
        f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")
        n += len(picked)
        print(f"  ✓ [{ad}] {o['name']} {len(picked)} 张")
    print(f"{prefix}: {n} 张")
    return n


def main() -> int:
    args = sys.argv[1:]
    dry = "--dry-run" in args
    for a in [x for x in args if not x.startswith("-")]:
        apply(a, dry)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
