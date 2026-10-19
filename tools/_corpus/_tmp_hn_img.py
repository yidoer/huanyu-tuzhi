# -*- coding: utf-8 -*-
"""临时只读审计：河南省条目（data/places/41*.json）的图片完整度与地理/层级数据。

铁律：只读 data/ 与 geo/；本文件是本次审计唯一被允许写的位置。
运行：cd tools/_corpus && uv run --project .. python _tmp_hn_img.py
"""
from __future__ import annotations

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
GEO = ROOT / "geo"

# AGENTS.md 硬规则 4：图片必须自由授权。
FREE_RE = re.compile(
    r"^(CC0|CC[ -]BY(-SA)?(\s*\d+(\.\d+)?)?|Public[ -]domain|PD|GFDL|公有领域|公共领域)$",
    re.I,
)

REQUIRED_IMG_FIELDS = ("caption", "credit", "license", "source")


def load(path: pathlib.Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # 只读扫描，坏文件原样报出
        return {"__error__": str(e)}


def as_code(v) -> str:
    return str(v).strip()


def main() -> int:
    files = sorted(PLACES.glob("41*.json"))
    entries: dict[str, dict] = {}
    for f in files:
        j = load(f)
        j["_file"] = f.name
        j["_exists_ok"] = "__error__" not in j
        entries[as_code(j.get("adcode", f.stem))] = j

    total = len(entries)
    print(f"== 条目扫描 data/places/41*.json: 共 {total} 个 ==")

    # ---------- 任务一：图片 ----------
    with_imgs = [j for j in entries.values() if isinstance(j.get("images"), list) and j["images"]]
    n_imgs = sum(len(j["images"]) for j in with_imgs)
    print(f"有非空 images 的条目: {len(with_imgs)}/{total}；图片总张数: {n_imgs}")

    field_violations: list[tuple[str, str, str]] = []      # (adcode, title, missing fields)
    nonfree: list[tuple[str, str, str]] = []               # (adcode, title, license)
    lic_counter: dict[str, int] = {}
    dead: list[tuple[str, str]] = []                       # (adcode, local path)
    local_refs = 0
    remote_refs = 0
    for j in with_imgs:
        ad = as_code(j.get("adcode"))
        for im in j["images"]:
            if not isinstance(im, dict):
                field_violations.append((ad, "<非对象图片项>", "整项不是 dict"))
                continue
            title = im.get("caption") or im.get("src") or "<无标题>"
            missing = [k for k in REQUIRED_IMG_FIELDS if not str(im.get(k, "") or "").strip()]
            if missing:
                field_violations.append((ad, title, ",".join(missing)))
            lic = str(im.get("license", "") or "").strip()
            if lic:
                lic_counter[lic] = lic_counter.get(lic, 0) + 1
                if not FREE_RE.match(lic):
                    nonfree.append((ad, title, lic))
            for key in ("src", "source"):
                v = str(im.get(key, "") or "").strip()
                if not v or v.startswith("http"):
                    if v.startswith("http"):
                        remote_refs += 1
                    continue
                if key == "src" or v.startswith("assets/"):
                    local_refs += 1
                    if not (ROOT / v).exists():
                        dead.append((ad, v))

    uniq_dead = sorted(set(p for _, p in dead))
    print(f"本地图片引用: {local_refs} 处（src/source 非http），远程 http 引用: {remote_refs} 处")
    print(f"缺字段违规: {len(field_violations)} 处")
    for ad, t, m in field_violations:
        print(f"  [缺字段] {ad} | {t} | 缺: {m}")
    print(f"非自由授权（硬规则违规）: {len(nonfree)} 处")
    for ad, t, lic in nonfree:
        print(f"  [非自由] {ad} | {t} | license={lic}")
    print("license 取值分布:")
    for k in sorted(lic_counter, key=lambda x: -lic_counter[x]):
        print(f"  {lic_counter[k]:3d} × {k}")
    no_page = []
    for j in with_imgs:
        ad = as_code(j.get("adcode"))
        for im in j["images"]:
            s = str(im.get("source", "") or "")
            if "commons.wikimedia.org/wiki/File:" not in s:
                no_page.append((ad, im.get("caption") or im.get("src"), s))
    print(f"source 非 Commons 文件页: {len(no_page)} 处")
    for ad, t, s in no_page:
        print(f"  [非Commons页] {ad} | {t} | {s}")
    print(f"死链文件（本地路径不存在）: {len(uniq_dead)} 个文件 / {len(dead)} 处引用")
    for ad, p in dead:
        print(f"  [404] {ad} | {p}")

    # ---------- 任务二：地理与层级 ----------
    print(f"\n== center / level / parent / name 检查（{total} 个条目）==")
    center_bad, parent_bad, name_bad, level_odd = [], [], [], []
    known_levels = {"province", "city", "county", "district"}
    for ad in sorted(entries):
        j = entries[ad]
        if not j["_exists_ok"]:
            print(f"  [JSON解析失败] {ad} | {j.get('__error__')}")
            continue
        c = j.get("center")
        if not (isinstance(c, list) and len(c) == 2
                and all(isinstance(x, (int, float)) and x is not None for x in c)):
            center_bad.append((ad, as_code(j.get("name")), json.dumps(c, ensure_ascii=False)))
        nm = as_code(j.get("name", "") or "")
        if not nm:
            name_bad.append(ad)
        lv = as_code(j.get("level", "") or "")
        if lv not in known_levels:
            level_odd.append((ad, lv or "<空>"))
        par = j.get("parent")
        par_s = as_code(par) if isinstance(par, (str, int)) else ""
        if not par_s:
            parent_bad.append((ad, nm, "<parent 缺失/空>"))
        elif par_s != "0" and not (PLACES / f"{par_s}.json").exists():
            parent_bad.append((ad, nm, f"{par_s}.json 不存在"))
    print(f"center 异常: {len(center_bad)}")
    for ad, nm, raw in center_bad:
        print(f"  [center] {ad} {nm} | {raw}")
    print(f"parent 异常: {len(parent_bad)}")
    for ad, nm, why in parent_bad:
        print(f"  [parent] {ad} {nm} | {why}")
    print(f"name 为空: {len(name_bad)} -> {name_bad or '无'}")
    print(f"level 值不在 {{province,city,county,district}}: {len(level_odd)}")
    for ad, lv in level_odd:
        print(f"  [level] {ad} | {lv}")

    # geo 覆盖：17 地级市 + 省级 + 济源
    cities = [f"410{d}00" for d in range(1, 10)] + [f"411{d}00" for d in range(0, 8)]
    cities = sorted(set(cities))  # 410100..410900, 411000..411700 共 17 个
    print("\n== geo/ 覆盖 ==")
    miss = []
    for ad in cities:
        have_plain = (GEO / f"{ad}.json").exists()
        have_full = (GEO / f"{ad}_full.json").exists()
        if not have_plain:
            miss.append(f"{ad}.json")
        if not have_full:
            miss.append(f"{ad}_full.json")
    print(f"17 地级市 geo/{{adcode}}.json 缺失: {[m for m in miss if not m.endswith('_full.json')] or '无'}")
    print(f"17 地级市 geo/{{adcode}}_full.json 缺失: {[m for m in miss if m.endswith('_full.json')] or '无'}（共 {len([m for m in miss if m.endswith('_full.json')])} 个）")
    for ad in ("410000", "419001"):
        print(f"省级/济源 {ad}: {ad}.json {'存在' if (GEO / f'{ad}.json').exists() else '缺失'}；"
              f"{ad}_full.json {'存在' if (GEO / f'{ad}_full.json').exists() else '缺失'}")
    full_any = sorted(GEO.glob("*_full.json"))
    print(f"geo/ 下 *_full.json 全仓总数: {len(full_any)}")

    # 名实一致抽查：geo/{adcode}_full.json 不存在 → 用 geo/{parent}.json（市级用 geo/410000.json）要素名替代
    print("\n== 名实一致抽查（10 条，_full 缺失，改比 geo 平级要素 name）==")
    sample = ["410000", "410100", "410300", "410400", "411300",
              "410102", "410182", "410223", "411302", "411728"]
    prov_names = {}
    p100 = GEO / "100000.json"
    if p100.exists():
        for ft in load(p100).get("features", []):
            pr = ft.get("properties", {})
            prov_names[as_code(pr.get("adcode"))] = as_code(pr.get("name"))
    city_names = {}
    for ft in load(GEO / "410000.json").get("features", []):
        pr = ft.get("properties", {})
        city_names[as_code(pr.get("adcode"))] = as_code(pr.get("name"))
    for ad in sample:
        j = entries.get(ad)
        if not j:
            print(f"  [抽查] {ad} | 条目不存在")
            continue
        nm = as_code(j.get("name"))
        par = as_code(j.get("parent", "")) if not isinstance(j.get("parent"), dict) else ""
        ref_file, geo_name = "", None
        if ad == "410000":
            ref_file, geo_name = "geo/100000.json", prov_names.get(ad)
        elif ad in city_names:
            ref_file, geo_name = "geo/410000.json", city_names.get(ad)
        elif par and (GEO / f"{par}.json").exists():
            ref_file = f"geo/{par}.json"
            for ft in load(GEO / f"{par}.json").get("features", []):
                pr = ft.get("properties", {})
                if as_code(pr.get("adcode")) == ad:
                    geo_name = as_code(pr.get("name"))
                    break
        if geo_name is None:
            print(f"  [抽查] {ad} {nm} | geo 名不可取（{ref_file or '无可用 geo 文件'}）")
        else:
            mark = "一致" if geo_name == nm else "不一致"
            print(f"  [抽查] {ad} 条目名={nm} | geo名={geo_name} | {mark}（{ref_file}）")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
