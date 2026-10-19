"""collect_image_candidates_lane.py — 为 25 个新省收集 Commons 自由授权候选图。

复用 tools/commons_candidates.py 的检索与过滤（geosearch 围绕条目 center +
条目 sights 前 6 个名称做文本检索，只留 CC0/PD/CC BY/CC BY-SA 且宽 ≥800），
输出与山西 image_candidates_14.json 同构的省域候选池：

    _index/image_candidates_{p}.json   {adcode: {name, candidates: [...]}}

与 _4p_image_candidates.py 同一逻辑，差别只在默认省份集合是本 lane 的 25 省，
以及 api() 走带重试的 commons_candidates.api。

幂等可续跑：已有的 adcode 键直接跳过，中断后重跑接着来。

用法：
    uv run --project .. python -I collect_image_candidates_lane.py 36 43
    uv run --project .. python -I collect_image_candidates_lane.py --mine
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import commons_candidates as cc  # noqa: E402

PLACES = ROOT / "data" / "places"
OUT = HERE / "_index"

MINE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45",
        "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65",
        "71", "81", "82"]

RADIUS = 15000
SLEEP = 0.5
# 一个条目攒到这么多「与地名相符」的候选就停止后续检索。
# 落库最多取 3 张，WANT=5 留了余量，又避免为一条已经够用的条目再搜五次。
WANT = 5

# 去后缀取词干，用于判断候选是否真的与本地相关（与 pick_images_lane.py 同规则）
SUFFIX = re.compile(r"(特别行政区|自治县|自治州|自治区|地区|盟|省|市|区|县|林区|新区)$")


def place_stems(name: str) -> list[str]:
    """「陵水黎族自治县」→ ['陵水']，用于判断候选是否真的与本地相关。"""
    b = SUFFIX.sub("", name or "")
    b = re.sub(r"(黎族|苗族|回族|壮族|藏族|蒙古族|土家族|哈萨克|维吾尔|自治)$", "", b)
    return [b] if len(b) >= 2 else []


def matches(c: dict, st: list[str]) -> bool:
    if not st:
        return False
    hay = (c.get("title", "") + " " + (c.get("desc") or ""))
    return any(s in hay for s in st)


def collect_for(adcode: str) -> dict | None:
    """收集一个条目的候选图。

    主力是**中心的 geosearch**：实测河北 112 张「与地名相符」的候选里，108 张
    来自它，文本检索只救回 4 个条目。所以文本检索从「每条必跑 6 次」改成
    **只在 geosearch 没给出相符候选时才跑**，且攒够 WANT 就停。

    另外实测：半径从 15 km 加到 40 km 也救不回「零候选」的县（平山、井陉、
    元氏在两种半径下都是 0）——Commons 的 geosearch 只认有地理坐标的照片，
    这些县本来就没有。那是数据源的边界，不是参数没调对，故不靠加半径解决。
    """
    f = PLACES / f"{adcode}.json"
    if not f.exists():
        return None
    o = json.loads(f.read_text(encoding="utf-8"))
    center = o.get("center") or []
    sights = [s.get("name") for s in (o.get("sights") or []) if s.get("name")]
    st = place_stems(o.get("name"))
    found: dict[str, dict] = {}

    def have_good() -> int:
        return sum(1 for c in found.values() if matches(c, st))

    if len(center) == 2:
        try:
            d = cc.api({
                "generator": "geosearch",
                "ggscoord": f"{center[1]}|{center[0]}",
                "ggsradius": str(RADIUS),
                "ggslimit": "40",
                "ggsnamespace": "6",
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|size",
            })
            for cand in cc.collect(d.get("query", {}).get("pages", [])):
                found[cand["title"]] = cand
        except Exception as e:  # noqa: BLE001
            print(f"  {adcode} geosearch ERR {type(e).__name__}", flush=True)
        time.sleep(SLEEP)

    # 只有 geosearch 没给出相符候选时才动用文本检索——它是低产出的补救手段。
    if have_good() < WANT and sights:
        for name in sights[:6]:
            try:
                d = cc.api({
                    "generator": "search",
                    "gsrsearch": name,
                    "gsrnamespace": "6",
                    "gsrlimit": "10",
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata|size",
                })
                for cand in cc.collect(d.get("query", {}).get("pages", [])):
                    found.setdefault(cand["title"], cand)
            except Exception:  # noqa: BLE001
                pass
            time.sleep(SLEEP)
            if have_good() >= WANT:
                break

    if not found:
        return None
    return {"name": o.get("name"), "candidates": list(found.values())}


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-") and len(a) == 2]
    todo_provs = MINE if "--mine" in sys.argv else args
    if not todo_provs:
        raise SystemExit(__doc__)

    OUT.mkdir(parents=True, exist_ok=True)
    grand = 0
    for pfx in todo_provs:
        out_f = OUT / f"image_candidates_{pfx}.json"
        pool: dict = {}
        tried: set[str] = set()
        if out_f.exists():
            try:
                blob = json.loads(out_f.read_text(encoding="utf-8"))
                # 兼容两种形态：{adcode: {name,candidates}} 与
                # {_tried: [...], _pool: {adcode: ...}}
                if "_pool" in blob:
                    pool = blob["_pool"]
                    tried = set(blob.get("_tried") or [])
                else:
                    pool = blob
                    tried = set(blob)
            except Exception:
                pool = {}

        entries = sorted(f.stem for f in PLACES.glob(f"{pfx}*.json"))
        # 只跳过「试过且抓到了图」的条目。
        # 原写法只跳过 pool 里有的，于是「抓过但一无所获」的条目每次重跑都被重抓
        # 一遍——内蒙古 116 条里 94 条属于这种，重跑时 81% 的调用纯属重复。
        todo = [a for a in entries if a not in pool]
        print(f"== {pfx}: {len(entries)} 条目，已抓到图 {len(pool)}，"
              f"待抓 {len(todo)}", flush=True)

        def persist() -> None:
            out_f.write_text(
                json.dumps({"_tried": sorted(tried), "_pool": pool},
                           ensure_ascii=False, indent=1), encoding="utf-8")

        for i, ad in enumerate(todo, 1):
            r = collect_for(ad)
            tried.add(ad)
            if r:
                pool[ad] = r
            # 每个条目都打一行，分母是实际尝试数：原写法只在抓到图时 done += 1，
            # 日志上 81% 的空转完全不可见，且 done % 10 == 0 在 done 不变时
            # 反复为真，同一行「20/116」连打五六次，看起来像卡死。
            n_cand = sum(len(v["candidates"]) for v in pool.values())
            print(f"  [{i}/{len(todo)}] {ad} {'有图' if r else '空'} "
                  f"累计 {len(pool)} 条 / {n_cand} 张", flush=True)
            # 按**尝试数**落盘，不按成功数：否则连续几十条颗粒无收时一次都不写，
            # 中断即白跑。
            if i % 10 == 0:
                persist()
        persist()
        total = sum(len(v["candidates"]) for v in pool.values())
        grand += total
        print(f"== {pfx} 完成：{len(pool)} 条有图 / {total} 张候选 "
              f"（本轮尝试 {len(todo)}）→ {out_f.name}", flush=True)
    print(f"\n合计 {grand} 张候选")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
