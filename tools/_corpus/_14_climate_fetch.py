"""_14_climate_fetch.py — 抓取山西各市 {{XX气候数据}} 模板，提取气候值提案。

山西县级条目正文几乎不写气候表，表体 transclude 自 Template:<市>气候数据。
先抓 11 个地级市模板；再逐县试探是否存在同名县级模板。

只提取模板直接写明的值：
  一月均温/七月均温/年平均气温 ← mean C 各月
  年降水量 ← precipitation mm 各月合计
  极端最高/最低气温 ← record high/low 各月（**不是**平均高温！）
产出 _climate_prop_14.json（只提案）。
用法：D:/crawl4ai/.venv/Scripts/python.exe -I _14_climate_fetch.py
"""
from __future__ import annotations
import asyncio, glob, json, pathlib, re, sys, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
CACHE = HERE / "_corpus" / "climate_14"
CACHE.mkdir(parents=True, exist_ok=True)

MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

def raw_api(title: str) -> str:
    return ("https://zh.wikipedia.org/w/index.php?action=raw&title="
            + urllib.parse.quote(title))

def unfence(s: str) -> str:
    s = s.strip()
    if s.startswith("```") and s.endswith("```"):
        s = s[s.index("\n") + 1:s.rindex("```")]
    return s

def num(s: str):
    s = s.replace("\u2212", "-").replace("\u2013", "-").strip()
    m = re.match(r"^-?\d+(?:\.\d+)?$", s)
    return float(m.group(0)) if m else None

def parse_box(raw: str) -> dict:
    out = {"mean": {}, "precip": {}, "hi_rec": {}, "lo_rec": {}, "hi_avg": {},
           "lo_avg": {}, "period": ""}
    m = re.search(r"\|\s*location\s*=\s*([^\n|]+)", raw)
    if m: out["period"] = m.group(1).strip()
    for line in raw.split("\n"):
        line = line.strip()
        if not line.startswith("|") or "=" not in line: continue
        k, _, v = line[1:].partition("=")
        k, v = k.strip(), v.strip()
        mm = re.match(r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(.*)$", k)
        if not mm: continue
        mon, field = mm.group(1), mm.group(2).strip().lower()
        x = num(v)
        if x is None: continue
        if field == "mean c": out["mean"][mon] = x
        elif field == "precipitation mm": out["precip"][mon] = x
        elif field == "record high c": out["hi_rec"][mon] = x
        elif field == "record low c": out["lo_rec"][mon] = x
        elif field == "high c": out["hi_avg"][mon] = x
        elif field == "low c": out["lo_avg"][mon] = x
    return out

def norm_period(p: str) -> str:
    """把模板 location 归一成一句干净的年限说明。

    location 形如「临汾 (平均数据1981–2010, 极端数据1971–2010)」或
    「太原市气象数据（1981年至2010年）」——括号里那截才是年限，取它；
    没有括号就用原文。避免拼出嵌套括号。
    """
    p = (p or "").strip()
    p = re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", r"", p)   # [[盐湖区]] → 盐湖区
    m = re.search(r"[（(]([^（()）]*[0-9][^（()）]*)[）)]", p)
    inner = m.group(1).strip() if m else p
    return inner.replace(", ", "，").replace(" ", "")


def build_climate(box: dict) -> dict:
    cl = {}
    period = norm_period(box["period"])
    per = f"（{period}）" if period else ""
    if len(box["mean"]) == 12:
        cl["年平均气温"] = f"{sum(box['mean'].values())/12:.1f}℃{per}（各月均温算术平均）"
        cl["一月均温"] = f"{box['mean']['Jan']:g}℃{per}"
        cl["七月均温"] = f"{box['mean']['Jul']:g}℃{per}"
    if len(box["precip"]) == 12:
        cl["年降水量"] = f"{sum(box['precip'].values()):g} 毫米{per}（各月合计）"
    if box["hi_rec"]: cl["极端最高气温"] = f"{max(box['hi_rec'].values()):g}℃{per}"
    if box["lo_rec"]: cl["极端最低气温"] = f"{min(box['lo_rec'].values()):g}℃{per}"
    return cl

async def get(c, title):
    r = await c.arun(url=raw_api(title),
                     config=CrawlerRunConfig(page_timeout=30000))
    raw = (r.markdown.raw_markdown or "") if getattr(r, "markdown", None) else ""
    if not r.success: return None
    raw = unfence(raw)
    if "Weather box" not in raw and "weather box" not in raw.lower(): return None
    return raw

async def main() -> int:
    cache_only = "--cache-only" in sys.argv
    cities = []
    counties = []
    for f in sorted(glob.glob(str(PLACES / "14*.json"))):
        o = json.loads(pathlib.Path(f).read_text(encoding="utf-8"))
        if o["adcode"].endswith("0000"): continue
        (cities if o["level"] == "city" else counties).append(o)
    print(f"市 {len(cities)}  县 {len(counties)}")

    if cache_only:
        print("--cache-only：只用 _corpus/climate_14/ 已缓存模板，不再联网")
        return report(cities, counties)

    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for o in cities:
            t = f"Template:{o['name']}气候数据"
            raw = await get(c, t)
            if raw:
                (CACHE / f"{o['adcode']}_{o['name']}.txt").write_text(raw, encoding="utf-8")
            print(f"  市模板 {o['name']}: {'OK' if raw else 'MISS'} {len(raw or '')}B")
            await asyncio.sleep(0.3)
        # 县级模板试探
        for o in counties:
            t = f"Template:{o['name']}气候数据"
            raw = await get(c, t)
            if raw:
                (CACHE / f"{o['adcode']}_{o['name']}.txt").write_text(raw, encoding="utf-8")
                print(f"  县模板 {o['name']}: OK {len(raw)}B")
            await asyncio.sleep(0.3)

    return report(cities, counties)


def report(cities: list, counties: list) -> int:
    prop = {}
    for f in sorted(CACHE.glob("*.txt")):
        ad = f.name[:6]
        o = json.loads((PLACES / f"{ad}.json").read_text(encoding="utf-8"))
        cl = build_climate(parse_box(f.read_text(encoding="utf-8")))
        if cl:
            prop[ad] = {"name": o["name"], "level": o["level"],
                        "template": "Template:" + f.name[7:-4] + "气候数据",
                        "climate": cl}
    dst = HERE / "_climate_prop_14.json"
    dst.write_text(json.dumps(prop, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n提案 {len(prop)} 条 → {dst.name}")
    return 0

if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
