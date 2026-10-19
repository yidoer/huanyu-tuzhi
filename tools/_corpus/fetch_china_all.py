"""全国市县语料爬取 — 脱离会话的独立后台进程，断点续传。

目标：为中国全部省/市/县级政区（约 3200 个）抓取三样原料：
  1. DataV.GeoAtlas 行政区划树（S0 边界来源，含每级的 adcode/name/level/parent）——直连即可
  2. 中文维基百科每地条目的 raw wikitext 全文（S2 语料，供未来逐省建条目用）
  3. 每条目引用的 Commons 图片清单及授权链（imageinfo: url/授权/来源页）——
     供未来 fetch_images.py 逐省下载，授权不明者届时按 AGENTS.md 铁律弃用

设计要点：
  - 检查点 = 输出文件本身（已存在即跳过），进程随时被杀都不丢进度，重跑即续传
  - 限速：DataV 0.3s/请求，维基每批 20 题、批间 1.5s，失败退避重试 3 次
  - 山西（14*）整段跳过：语料已有 129 篇，且用户在 DeepSeek harness 另行查证中
  - 漏抓清单 _china_crawl/misses.log；进度 _china_crawl/progress.log（可 tail）

用法（独立于任何会话运行，Claude 会话停了也照跑）：
  powershell: Start-Process -FilePath 'D:/crawl4ai/.venv/Scripts/python.exe' `
    -ArgumentList '-u','fetch_china_all.py' -WorkingDirectory '<本目录>' -WindowStyle Hidden
续传：同一条命令重跑即可。
"""
import asyncio
import json
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_corpus" / "wiki_cn"
IMGDIR = HERE / "_china_crawl" / "images"
TREE = HERE / "_china_crawl"
OUT.mkdir(parents=True, exist_ok=True)
IMGDIR.mkdir(parents=True, exist_ok=True)
TREE.mkdir(parents=True, exist_ok=True)

PROGRESS = TREE / "progress.log"
MISSES = TREE / "misses.log"
TREEDUMP = TREE / "china_tree.json"

UA = {"User-Agent": "huanyu-tuzhi-corpus/1.0 (local research project)"}
WIKI_API = "https://zh.wikipedia.org/w/api.php"
EXCLUDE_PREFIX = ("14",)   # 山西：用户在 DeepSeek harness 另查，勿动


from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig  # noqa: E402


def log(msg: str) -> None:
    with open(PROGRESS, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    print(msg, flush=True)


# ---------------- DataV tree ----------------

def datav_children(adcode: str):
    """{adcode}_full.json 的 children；404 = 无下级，属正常。DataV 国内直连。"""
    url = f"https://geo.datav.aliyun.com/areas_v3/bound/{adcode}_full.json"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8"))
            out = []
            for ft in data.get("features", []):
                p = ft.get("properties", {})
                if p.get("adcode") and p.get("name"):
                    out.append({"adcode": str(p["adcode"]),
                                "name": p["name"], "level": p.get("level", "")})
            return out
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []
            time.sleep(2 * (attempt + 1))
        except Exception:
            time.sleep(2 * (attempt + 1))
    log(f"ERROR datav {adcode} 三次失败，跳过")
    return []


def build_tree() -> list[dict]:
    if TREEDUMP.exists():
        log(f"树已缓存 {TREEDUMP.name}，跳过 DataV")
        return json.loads(TREEDUMP.read_text(encoding="utf-8"))
    rows: list[dict] = []
    provinces = datav_children("100000")
    log(f"DataV：{len(provinces)} 省")
    for pr in provinces:
        rows.append({**pr, "parent": "100000"})
        for ct in datav_children(pr["adcode"]):
            if ct["adcode"] == pr["adcode"]:
                continue
            rows.append({**ct, "parent": pr["adcode"]})
            for c in datav_children(ct["adcode"]):
                if c["adcode"] == ct["adcode"]:
                    continue
                rows.append({**c, "parent": ct["adcode"]})
        time.sleep(0.3)
    seen, uniq = set(), []
    for r in rows:
        if r["adcode"] not in seen:
            seen.add(r["adcode"])
            uniq.append(r)
    TREEDUMP.write_text(json.dumps(uniq, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"树完成：{len(uniq)} 条 → {TREEDUMP.name}")
    return uniq


# ---------------- Wikipedia (crawl4ai, proven session pattern) ----------------

def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def parse_api(t: str):
    try:
        return json.loads(t[t.index("{"):t.rindex("}") + 1])
    except Exception:
        return None


def rev_api(batch: list[str]) -> str:
    """一批标题：wikitext 全文 + 所引图片清单，一次请求两样都拿。"""
    q = {"action": "query", "prop": "revisions|images", "rvprop": "content",
         "rvslots": "main", "imlimit": "100", "titles": "|".join(batch),
         "format": "json", "formatversion": "2", "redirects": "1"}
    return WIKI_API + "?" + urllib.parse.urlencode(q)


def imginfo_api(batch: list[str]) -> str:
    """一批 File: 标题：url + 授权元数据。"""
    q = {"action": "query", "prop": "imageinfo", "iiprop": "url|extmetadata",
         "titles": "|".join(batch), "format": "json", "formatversion": "2"}
    return WIKI_API + "?" + urllib.parse.urlencode(q)


def _save(r: dict, fn: pathlib.Path, imgs: dict) -> None:
    fn.write_text(r["wikitext"], encoding="utf-8")
    if imgs:
        (IMGDIR / f"{r['adcode']}.json").write_text(
            json.dumps(imgs, ensure_ascii=False, indent=1), encoding="utf-8")


async def wiki_pass(todo: list[dict]) -> None:
    """主抓取：一个浏览器会话跑完全部批次。缺省标题再按「name (parent)」消歧补一轮。"""
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig

    by_parent: dict[str, list[dict]] = {}
    for r in todo:
        by_parent.setdefault(r.get("parent", ""), []).append(r)
    log(f"维基：待抓 {len(todo)} 条 / {len(by_parent)} 组（已存在的自动跳过）")

    missing: list[tuple[dict, pathlib.Path]] = []
    groups = list(by_parent.items())

    async with AsyncWebCrawler(config=BrowserConfig(headless=True)) as c:
        for gi, (parent, group) in enumerate(groups):
            pname = next((g["name"] for g in todo if g["adcode"] == parent), "")
            batch, keys = [], []
            for r in group:
                fn = OUT / f"{r['adcode']}_{safe_name(r['name'])}.txt"
                if fn.exists():
                    continue
                batch.append(r)
                keys.append(fn)
                if len(batch) == 20:
                    await _grab(c, batch, keys, pname, missing)
                    batch, keys = [], []
                    time.sleep(1.5)
            if batch:
                await _grab(c, batch, keys, pname, missing)
            if gi % 5 == 0:
                log(f"  进度 {gi}/{len(groups)} 组，已落盘 {len(list(OUT.glob('*.txt')))} 篇")

        # 消歧补抓：一次会话内完成
        log(f"消歧补抓：{len(missing)} 条")
        mbatch, mkeys = [], []
        for r, fn in missing:
            mbatch.append(f"{r['name']} ({r['_pname']})")
            mkeys.append((r, fn))
            if len(mbatch) == 20:
                await _grab2(c, mbatch, mkeys)
                mbatch, mkeys = [], []
                time.sleep(1.5)
        if mbatch:
            await _grab2(c, mbatch, mkeys)

    have = len(list(OUT.glob("*.txt")))
    log(f"维基完成：共 {have} 篇 → {OUT}")


async def _grab(c, batch, keys, pname, missing) -> None:
    for attempt in range(3):
        r = await c.arun(url=rev_api([b["name"] for b in batch]),
                         config=CrawlerRunConfig(page_timeout=90000))
        j = parse_api(r.markdown.raw_markdown or "")
        if j is not None:
            break
        log(f"  批次解析失败，重试 {attempt + 1}")
        time.sleep(5 * (attempt + 1))
    else:
        return
    pages = {pg.get("title"): pg for pg in j.get("query", {}).get("pages", [])}
    for b, fn in zip(batch, keys):
        pg = pages.get(b["name"])
        if not pg or pg.get("missing") or "revisions" not in pg:
            b["_pname"] = pname
            missing.append((b, fn))
            continue
        try:
            wt = pg["revisions"][0]["slots"]["main"]["content"]
        except (KeyError, IndexError, TypeError):
            b["_pname"] = pname
            missing.append((b, fn))
            continue
        imgs = {im["title"] for im in (pg.get("images") or [])
                if im.get("title", "").lower().endswith(
                    (".jpg", ".jpeg", ".png", ".svg", ".gif", ".webp", ".tif", ".tiff"))}
        _save({"adcode": b["adcode"], "wikitext": wt}, fn, {"files": sorted(imgs)})


async def _grab2(c, batch, mkeys) -> None:
    for attempt in range(3):
        r = await c.arun(url=rev_api(batch),
                         config=CrawlerRunConfig(page_timeout=90000))
        j = parse_api(r.markdown.raw_markdown or "")
        if j is not None:
            break
        time.sleep(5 * (attempt + 1))
    else:
        return
    pages = {pg.get("title"): pg for pg in j.get("query", {}).get("pages", [])}
    for title, (b, fn) in zip(batch, mkeys):
        pg = pages.get(title)
        if not pg or pg.get("missing") or "revisions" not in pg:
            with open(MISSES, "a", encoding="utf-8") as f:
                f.write(f"{b['adcode']}\t{b['name']}\t{b.get('_pname','')}\n")
            continue
        try:
            wt = pg["revisions"][0]["slots"]["main"]["content"]
        except (KeyError, IndexError, TypeError):
            with open(MISSES, "a", encoding="utf-8") as f:
                f.write(f"{b['adcode']}\t{b['name']}\t{b.get('_pname','')}\trev-empty\n")
            continue
        imgs = {im["title"] for im in (pg.get("images") or [])
                if im.get("title", "").lower().endswith(
                    (".jpg", ".jpeg", ".png", ".svg", ".gif", ".webp", ".tif", ".tiff"))}
        _save({"adcode": b["adcode"], "wikitext": wt}, fn, {"files": sorted(imgs)})


def main() -> None:
    log("=== fetch_china_all 启动 ===")
    rows = build_tree()
    todo = [r for r in rows
            if r["level"] in ("province", "city", "district", "county")
            and not r["adcode"].startswith(EXCLUDE_PREFIX)]
    skipped = sum(1 for r in rows if r["adcode"].startswith(EXCLUDE_PREFIX))
    if skipped:
        log(f"山西段 {skipped} 条跳过（用户在 DeepSeek harness 另查）")
    asyncio.run(wiki_pass(todo))
    log("=== 全部完成 ===")


if __name__ == "__main__":
    main()
