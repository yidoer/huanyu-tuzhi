"""_4p_crawl.py — 为 32/33/35/44 四省爬取补充原始资料（只写缓存，不碰 data/）。

三个阶段（沿用安徽/湖北已验证的取数方式，逐段幂等、可断点续跑）：

  1. shengbao  省级文物保护单位列表页（主页面 + 第N批探测）→ _corpus/wiki/*.wiki
  2. food      各省菜系/小吃分类成员及其首段 → _{p}_food_articles.json
  3. people    各条目 Category:<地名>人 成员及本人条目首段与分类
               → _{p}_cat_members.json + _{p}_cat_people.json

与 _ah_cat_fetch.py / _ah_food_fetch.py / _fetch_ah_shengbao.py 同源同格式，
后续 build/merge/audit 脚本可直接复用。

用法（须用 crawl4ai 解释器，urllib 访问维基被墙）：
  D:/crawl4ai/.venv/Scripts/python.exe -I _4p_crawl.py [shengbao|food|people|all]

分类名只探测不猜测：返回空成员的分类一律跳过，绝不写入。
"""
from __future__ import annotations

import asyncio
import json
import pathlib
import re
import sys
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
WIKI = HERE / "_corpus" / "wiki"

PREFIXES = ["32", "33", "35", "44"]
PROV_NAME = {"32": "江苏", "33": "浙江", "35": "福建", "44": "广东"}

# 菜系/小吃分类候选（探测式：有成员才收，猜错无副作用）
FOOD_CATS = {
    "32": ["苏菜", "淮扬菜", "南京小吃", "苏州小吃", "扬州小吃", "无锡小吃"],
    "33": ["浙菜", "杭帮菜", "宁波菜", "绍兴菜", "温州小吃", "浙江小吃"],
    "35": ["闽菜", "福州菜", "福建小吃", "闽南小吃", "厦门小吃", "泉州小吃"],
    "44": ["粤菜", "广府菜", "潮州菜", "客家菜", "广东小吃", "潮汕小吃"],
}

BATCHES = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二"]


def parse(t: str):
    try:
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return None


async def arun_safe(c, url: str, tries: int = 3):
    """带重试的安全抓取：超时/None 结果歇 3 秒再来，全败返回 None。"""
    for k in range(tries):
        try:
            r = await c.arun(url=url, config=CrawlerRunConfig(page_timeout=60000))
            if r is not None and getattr(r, "markdown", None) is not None:
                return r
        except Exception as e:
            print(f"    [retry {k + 1}] {type(e).__name__} {str(e)[:80]}", flush=True)
        await asyncio.sleep(3)
    return None


def cat_api(cat: str, cont: str | None = None) -> str:
    p = {"action": "query", "list": "categorymembers", "cmtitle": f"Category:{cat}",
         "cmlimit": "500", "format": "json", "cmtype": "page", "cmnamespace": "0"}
    if cont:
        p["cmcontinue"] = cont
    return "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p)


def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))


def ex_api(batch: list[str], cats: bool = True) -> str:
    p = {"action": "query", "prop": "extracts" + ("|categories" if cats else ""),
         "exintro": "1", "explaintext": "1", "cllimit": "max",
         "titles": "|".join(batch), "format": "json", "formatversion": "2",
         "redirects": "1"}
    return "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p)


def candidates(nm: str) -> list[str]:
    out = [nm + "人"]
    s = re.sub(r"(市|区|县|自治县|旗)$", "", nm)
    if s != nm and len(s) >= 2:
        out.append(s + "人")
    return list(dict.fromkeys(out))


async def fetch_raw(c, title: str) -> str:
    r = await c.arun(url=raw_api(title), config=CrawlerRunConfig(page_timeout=30000))
    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
    if not r.success or not raw:
        return ""
    if len(raw) <= 300:
        return ""
    head = raw[:300]
    # Wikimedia 404 渲染页（# Error / Not Found）与「条目不存在」都当未命中
    if ("does not exist" in head or "# Error" in head
            or "Not Found" in head or "Wikipedia does not have an article" in head):
        return ""
    if "{{" not in raw and "[[" not in raw and "|" not in raw:
        return ""   # 正常列表页必有模板/链接/表格语法
    return raw


async def cat_members(c, cat: str) -> list[str]:
    mem, cont = [], None
    for _ in range(8):
        r = await arun_safe(c, cat_api(cat, cont))
        j = parse((r.markdown.raw_markdown or "") if r is not None and r.markdown else "")
        if not j:
            break
        mem += [m["title"] for m in j.get("query", {}).get("categorymembers", [])]
        cont = j.get("continue", {}).get("cmcontinue")
        if not cont:
            break
    return mem


# ---------------------------------------------------------------- phase 1
async def phase_shengbao(c) -> None:
    for pfx in PREFIXES:
        prov = PROV_NAME[pfx]
        titles = [f"{prov}省文物保护单位"] + [f"第{n}批{prov}省文物保护单位" for n in BATCHES]
        ok = 0
        for t in titles:
            dest = WIKI / f"{t}.wiki"
            if dest.exists() and dest.stat().st_size > 2000:
                ok += 1
                continue
            raw = await fetch_raw(c, t)
            if raw:
                dest.write_text(raw, encoding="utf-8")
                print(f"[OK] {t} {len(raw)}", flush=True)
                ok += 1
            await asyncio.sleep(0.4)
        print(f"== {prov}省文物保护单位：{ok}/{len(titles)} 页可用", flush=True)


# ---------------------------------------------------------------- phase 2
async def phase_food(c) -> None:
    for pfx in PREFIXES:
        out_f = HERE / f"_{pfx}_food_articles.json"
        if out_f.exists():
            print(f"== {pfx} food 已存在，跳过", flush=True)
            continue
        out: dict[str, str] = {}
        names: list[str] = []
        for cat in FOOD_CATS[pfx]:
            mem = await cat_members(c, cat)
            print(f"  Category:{cat:8} {len(mem):3}", flush=True)
            names += [m for m in mem
                      if not m.startswith(("Category:", "Template:", "Wikipedia:", "Portal:"))
                      and "列表" not in m]
            await asyncio.sleep(0.3)
        names = list(dict.fromkeys(names))
        print(f"  {pfx} 待抓菜品条目 {len(names)}", flush=True)
        for i in range(0, len(names), 20):
            r = await c.arun(url=ex_api(names[i:i + 20], cats=False),
                             config=CrawlerRunConfig(page_timeout=60000))
            j = parse(r.markdown.raw_markdown or "")
            if not j:
                continue
            for pg in j.get("query", {}).get("pages", []):
                if pg.get("missing"):
                    continue
                out[pg["title"]] = (pg.get("extract") or "").strip().replace("\n", " ")[:400]
            await asyncio.sleep(0.3)
        out_f.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"== {pfx} food：菜品条目 {len(out)} → {out_f.name}", flush=True)


# ---------------------------------------------------------------- phase 3
async def phase_people(c) -> None:
    for pfx in PREFIXES:
        mem_f = HERE / f"_{pfx}_cat_members.json"
        ppl_f = HERE / f"_{pfx}_cat_people.json"
        if mem_f.exists() and ppl_f.exists():
            print(f"== {pfx} people 已存在，跳过", flush=True)
            continue
        entries = []
        for f in sorted(PLACES.glob(f"{pfx}*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            if d.get("level") == "province":
                continue
            entries.append((d["adcode"], d["name"]))

        members: dict[str, dict] = {}
        people: dict[str, dict] = {}
        hit = 0
        for ad, nm in entries:
            if mem_f.exists():          # 断点续跑：成员表已有则只补人物
                break
            for cat in candidates(nm):
                mem = await cat_members(c, cat)
                if mem:
                    members[nm] = {"adcode": ad, "cat": cat, "members": mem}
                    hit += 1
                    print(f"  {ad} {nm:12} {cat:14} {len(mem):3}", flush=True)
                    break
            await asyncio.sleep(0.25)
        else:
            pass
        if members:
            mem_f.write_text(json.dumps(members, ensure_ascii=False, indent=1),
                             encoding="utf-8")
        print(f"  {pfx} 分类命中 {hit}/{len(entries)}", flush=True)

        # 人物条目首段（members 从缓存读；people 每 10 批落盘可断点续跑）
        if mem_f.exists() and not ppl_f.exists():
            members = json.loads(mem_f.read_text(encoding="utf-8"))
            todo: list[str] = []
            for v in members.values():
                for m in v["members"]:
                    if m.startswith(("Category:", "Template:", "Wikipedia:", "Portal:")):
                        continue
                    if "列表" in m or "消歧义" in m:
                        continue
                    todo.append(m)
            todo = [t for t in dict.fromkeys(todo)]
            print(f"  {pfx} 待抓人物条目 {len(todo)}", flush=True)
            fails = 0
            for i in range(0, len(todo), 20):
                batch = [t for t in todo[i:i + 20] if t not in people]
                if not batch:
                    continue
                r = await arun_safe(c, ex_api(batch))
                j = parse((r.markdown.raw_markdown or "") if r is not None and r.markdown else "")
                if not j:
                    fails += 1
                    print(f"    批次 {i // 20} 抓取失败（重试已耗尽）", flush=True)
                    continue
                for pg in j.get("query", {}).get("pages", []):
                    if pg.get("missing"):
                        continue
                    cats = [x["title"] for x in pg.get("categories", [])
                            if x["title"].startswith("Category:")]
                    people[pg["title"]] = {
                        "extract": (pg.get("extract") or "").strip().replace("\n", " ")[:400],
                        "cats": cats,
                    }
                if (i // 20) % 10 == 9:
                    ppl_f.write_text(json.dumps(people, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
                    print(f"    进度 {len(people)}/{len(todo)}（已存档）", flush=True)
                await asyncio.sleep(0.3)
            ppl_f.write_text(json.dumps(people, ensure_ascii=False, indent=1),
                             encoding="utf-8")
            print(f"== {pfx} people：人物条目 {len(people)}（失败批次 {fails}）→ {ppl_f.name}",
                  flush=True)


async def main() -> int:
    phase = sys.argv[1] if len(sys.argv) > 1 else "all"
    WIKI.mkdir(parents=True, exist_ok=True)
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        if phase in ("all", "shengbao"):
            await phase_shengbao(c)
        if phase in ("all", "food"):
            await phase_food(c)
        if phase in ("all", "people"):
            await phase_people(c)
    print("全部完成")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
