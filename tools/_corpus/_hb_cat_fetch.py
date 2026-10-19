"""抓湖北各条目的 Category:<地名>人 成员，以及每位成员的本人条目首段与分类。

对每个条目依次探测候选分类名（全名、去后缀、特殊简称），取第一个有成员的。
与山东同理：维基条目的「名人」节常只是一句 {{Category see also}}，
分类成员是补「历史名人」的合规来源，但必须逐人核本人条目首段。

用法（须用 crawl4ai 的浏览器解释器，urllib/WebFetch 被墙）：
  D:/crawl4ai/.venv/Scripts/python.exe -I _hb_cat_fetch.py
"""
import asyncio, json, pathlib, re, urllib.parse
from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
PREFIX = "42"

# 湖北的自治州/林区后缀特殊，单独给出简称候选
SPECIAL = {
    "恩施土家族苗族自治州": ["恩施人", "恩施土家族苗族自治州人"],
    "神农架林区": ["神农架人", "神农架林区人"],
}


def candidates(nm: str) -> list[str]:
    if nm in SPECIAL:
        return SPECIAL[nm]
    out = [nm + "人"]
    s = re.sub(r"(市|区|县|自治县|自治州|林区|州)$", "", nm)
    if s != nm and len(s) >= 2:
        out.append(s + "人")
    # 去掉「土家族」「苗族」等民族修饰
    s2 = re.sub(r"(土家族|苗族|侗族|回族|自治)+", "", nm)
    s2 = re.sub(r"(自治州|自治县)$", "", s2)
    if s2 and s2 not in (nm, s) and len(s2) >= 2:
        out.append(s2 + "人")
    return list(dict.fromkeys(out))


def cat_api(cat: str, cont: str | None = None) -> str:
    p = {"action": "query", "list": "categorymembers", "cmtitle": f"Category:{cat}",
         "cmlimit": "500", "format": "json", "cmtype": "page", "cmnamespace": "0"}
    if cont:
        p["cmcontinue"] = cont
    return "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p)


def ex_api(batch: list[str]) -> str:
    p = {"action": "query", "prop": "extracts|categories", "exintro": "1",
         "explaintext": "1", "cllimit": "max", "titles": "|".join(batch),
         "format": "json", "formatversion": "2", "redirects": "1"}
    return "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(p)


def parse(t: str):
    try:
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return None


async def main() -> None:
    entries = []
    for f in sorted(PLACES.glob(f"{PREFIX}*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("level") == "province":
            continue
        entries.append((d["adcode"], d["name"]))

    members: dict[str, dict] = {}
    people: dict[str, dict] = {}
    hit = 0
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for ad, nm in entries:
            for cat in candidates(nm):
                mem, cont = [], None
                for _ in range(8):
                    r = await c.arun(url=cat_api(cat, cont),
                                     config=CrawlerRunConfig(page_timeout=45000))
                    j = parse(r.markdown.raw_markdown or "")
                    if not j:
                        break
                    mem += [m["title"] for m in j.get("query", {}).get("categorymembers", [])]
                    cont = j.get("continue", {}).get("cmcontinue")
                    if not cont:
                        break
                if mem:
                    members[nm] = {"adcode": ad, "cat": cat, "members": mem}
                    hit += 1
                    print(f"  {ad} {nm:14} {cat:16} {len(mem):3}")
                    break
            else:
                print(f"  {ad} {nm:14} （无人物分类）")

        # 汇总待抓人物条目
        todo: list[str] = []
        for v in members.values():
            for m in v["members"]:
                if m.startswith(("Category:", "Template:", "Wikipedia:", "Portal:")):
                    continue
                if "列表" in m or "消歧义" in m:
                    continue
                todo.append(m)
        todo = [t for t in dict.fromkeys(todo) if t not in people]
        print(f"\n分类命中 {hit} 个条目，待抓人物条目 {len(todo)}")

        for i in range(0, len(todo), 20):
            r = await c.arun(url=ex_api(todo[i:i + 20]),
                             config=CrawlerRunConfig(page_timeout=60000))
            j = parse(r.markdown.raw_markdown or "")
            if not j:
                print(f"  批次 {i // 20} 解析失败")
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
            if i % 200 == 0:
                print(f"  ...{i}/{len(todo)}")

    (HERE / "_hb_cat_members.json").write_text(
        json.dumps(members, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "_hb_cat_people.json").write_text(
        json.dumps(people, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n完成：分类 {len(members)}，人物条目 {len(people)}")


asyncio.run(main())
