"""全国爬取的 35 条漏抓补一轮：手工映射 + 消歧变体。

漏因分类：
  - 港澳：条目名是「中西區 (香港)」而非「中西区 (香港特别行政区)」
  - 繁简：rev_api 未带 converttitles，繁体正名不随简体重定向解开
    （丰南区→豐南區、金门县→金門縣、双河市→雙河市、台湾省→臺灣省）
  - 撤县设市：米林县→米林市、错那县→错那市（2023）
  - 真无条目：海西蒙古族藏族自治州直辖（DataV 特殊行）→ 保持缺失
"""
import asyncio
import json
import pathlib
import time
import urllib.parse

from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "wiki_cn"
IMGDIR = HERE / "_china_crawl" / "images"
MISSES = HERE / "_china_crawl" / "misses.log"
PROGRESS = HERE / "_china_crawl" / "progress.log"

MANUAL = {
    "710000": "臺灣省",
    "810000": "香港",
    "820000": "澳門",
    "130207": "豐南區",
    "350527": "金門縣",
    "540422": "米林市",
    "540530": "错那市",
    "659007": "雙河市",
    "810001": "中西區 (香港)", "810002": "灣仔區", "810003": "東區 (香港)",
    "810004": "南區 (香港)", "810005": "油尖旺區", "810006": "深水埗區",
    "810007": "九龍城區", "810008": "黃大仙區", "810009": "觀塘區",
    "810010": "荃灣區", "810011": "屯門區", "810012": "元朗區",
    "810013": "北區 (香港)", "810014": "大埔區", "810015": "西貢區",
    "810016": "沙田區", "810017": "葵青區", "810018": "離島區 (香港)",
    "820001": "花地瑪堂區", "820002": "花王堂區", "820003": "望德堂區",
    "820004": "大堂區", "820005": "風順堂區", "820006": "嘉模堂區",
    "820007": "路氹城", "820008": "聖方濟各堂區",
}


def parse(t):
    try:
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return None


def rev_api(batch):
    q = {"action": "query", "prop": "revisions|images", "rvprop": "content",
         "rvslots": "main", "imlimit": "100", "titles": "|".join(batch),
         "format": "json", "formatversion": "2", "redirects": "1",
         "converttitles": "1"}
    return "https://zh.wikipedia.org/w/api.php?" + urllib.parse.urlencode(q)


def log(msg):
    with open(PROGRESS, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} [retry] {msg}\n")
    print(msg, flush=True)


def save(ad, fn, wt, imgs):
    fn.write_text(wt, encoding="utf-8")
    if imgs:
        (IMGDIR / f"{ad}.json").write_text(
            json.dumps({"files": sorted(imgs)}, ensure_ascii=False, indent=1),
            encoding="utf-8")


async def main():
    todo = []
    for line in MISSES.read_text(encoding="utf-8").splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and parts[0] in MANUAL:
            todo.append((parts[0], parts[1], MANUAL[parts[0]]))
    log(f"补抓 {len(todo)} 条（手工映射）")
    still = []
    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for i in range(0, len(todo), 10):
            batch = todo[i:i + 10]
            for attempt in range(3):
                r = await c.arun(url=rev_api([t[2] for t in batch]),
                                 config=CrawlerRunConfig(page_timeout=90000))
                j = parse(r.markdown.raw_markdown or "")
                if j is not None:
                    break
                time.sleep(5 * (attempt + 1))
            if j is None:
                still += batch
                continue
            pages = {pg.get("title"): pg for pg in j.get("query", {}).get("pages", [])}
            resolved = {}
            for red in j.get("query", {}).get("redirects", []) or []:
                resolved[red["from"]] = red["to"]
            for ad, orig, title in batch:
                pg = pages.get(title) or pages.get(resolved.get(title, ""))
                if not pg or pg.get("missing") or "revisions" not in pg:
                    still.append((ad, orig, title))
                    log(f"  仍缺 {ad} {orig} → {title}")
                    continue
                try:
                    wt = pg["revisions"][0]["slots"]["main"]["content"]
                except (KeyError, IndexError, TypeError):
                    still.append((ad, orig, title))
                    continue
                imgs = {im["title"] for im in (pg.get("images") or [])
                        if im.get("title", "").lower().endswith(
                            (".jpg", ".jpeg", ".png", ".svg", ".gif",
                             ".webp", ".tif", ".tiff"))}
                safe = orig.replace("\\", "_").replace("/", "_").replace(":", "_")
                save(ad, OUT / f"{ad}_{safe}.txt", wt, imgs)
                log(f"  落盘 {ad} {orig} ← {pg.get('title')}")
            time.sleep(1.5)
    keep = [l for l in MISSES.read_text(encoding="utf-8").splitlines()
            if l.split("\t")[0] not in {t[0] for t in todo if t[0] not in {s[0] for s in still}}]
    MISSES.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
    log(f"补抓完成：仍缺 {len(still)} 条（应为海西直辖 1 条）")


asyncio.run(main())
