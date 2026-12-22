"""build_europe_summary.py — 欧洲条目的「生成层」正文（与中国区同一套架构）

中国区的正文是两层：`content_*.py` 生成的摘要层 + 人工校订层。欧洲区此前只有人工层
（子代理逐条写），于是 5266 个二级政区、268 个一级政区还停在骨架。本脚本补上生成层：

  对每个缺 summary 的欧洲条目，按其中文名抓 zh.wikipedia 的 wikitext，取**导语段落**
  （第一个 `== 标题 ==` 之前的部分），剥掉模板/链接/脚注，截到 1–2 句约 120 字，
  写进 `summary`，并把该条目 URL 记进 `sources`（S2）。

为什么这样做而不是「用常识写一句」：导语是条目自己的原话，可溯源；凭常识写一句
就是编造，违反仓库第一条硬规则。中国区的 summary 也是从维基语料里抽的。

**归属校验（关键）**：按名字抓条目有抽错实体的风险——马耳他的「拉巴特」抓到的是
摩洛哥首都（两地同名）、挪威「峡湾」市镇会抓到地形条目。所以导语必须满足：
**该条目所属国家的中文名或父级政区的中文名出现在导语里**；「市镇／市／县」这类
通名只在「名字本身出现在导语前 20 字」时作辅助条件。并且导语不少于 30 字、不是
消歧义页、不是家具/乐队/电影这类非地名条目。不满足就跳过，保持骨架——宁可空，
不可错。复核工具是 `qa_europe_summary.py`。

**标题阶梯**：中文维基的正式标题大量是繁体（「傑爾區」而非「杰尔区」），
`titles=` 又不做简繁归一，所以按简体名直接抓会整批漏掉。抓取顺序是
简体原名 → 繁体原名 → 搜索（简体化后与原名相等、或只差一个政区通名后缀才算命中）。
搜索级的后缀白名单是必须的：不加它，「峡湾」会把挪威的峡湾市镇对到地形条目。

用法：
    uv run python build_europe_summary.py --limit 20 --dry
    uv run python build_europe_summary.py --level city --workers 4
    uv run python build_europe_summary.py --level province
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "data" / "index.json"

PROXY = "http://127.0.0.1:7897"
UA = ("HuanyuTuzhiGazetteer/1.0 (https://huanyu-tuzhi-4z4.pages.dev; "
      "gazetteer data pipeline) python-urllib")

EUROPE = {
    "020", "040", "056", "070", "100", "112", "191", "196", "203", "208", "233",
    "246", "250", "276", "300", "336", "348", "352", "372", "380", "428", "438",
    "440", "442", "470", "492", "498", "499", "528", "578", "616", "620", "642",
    "643", "674", "688", "703", "705", "724", "752", "756", "804", "807", "826",
}

# 行政区通名：导语里出现这些词，说明它大概率是个地名条目
PLACE_WORDS = ("市镇", "城市", "县", "州", "省", "区", "乡", "镇", "村", "首都",
               "commune", "municipality", "Municipality", "市", "郡", "自治区",
               "直辖市", "行政", "地区", "岛屿", "岛")

_locks = threading.Lock()
_done = {"ok": 0, "skip": 0, "fail": 0}


def has_zh(s: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in s or "")


def strip_templates(text: str) -> str:
    """剥掉 {{...}}，要处理嵌套（地名条目导语里常嵌 {{lang-xx|...}}）。"""
    out, depth, i = [], 0, 0
    while i < len(text):
        if text.startswith("{{", i):
            depth += 1
            i += 2
        elif text.startswith("}}", i) and depth:
            depth -= 1
            i += 2
        elif depth:
            i += 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def drop_infoboxes(text: str) -> str:
    """按行剔除信息框整体。

    不能用花括号配对来剥：地名条目的 `{{Infobox settlement ...}}` 里常有不配对的
    `}}`（例如参数值里带 `<!-- ... -->` 或半个模板），配对法会提前收尾，把信息框
    剩下的半截（含裸的 `-->`）漏进正文——实测北马其顿十来个条目的导语都以
    "Default is list if up to 5 items, coll if more than 5-->" 开头。
    信息框永远从行首的 `{{` 开始、以行首的 `}}` 结束，按行扫更可靠。
    """
    lines = text.split("\n")
    out, depth = [], 0
    for ln in lines:
        s = ln.strip()
        if depth == 0 and s.startswith("{{"):
            # 单行内自闭合的模板（{{lang|...}} 之类）不算信息框
            if s.count("{{") == s.count("}}"):
                out.append(ln)
                continue
            depth = s.count("{{") - s.count("}}")
            continue
        if depth > 0:
            depth += s.count("{{") - s.count("}}")
            if depth < 0:
                depth = 0
            continue
        out.append(ln)
    return "\n".join(out)


def clean_wikitext(s: str) -> str:
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = strip_templates(s)
    s = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", "", s, flags=re.S)
    s = re.sub(r"<[^>]+>", "", s)
    # [[a|b]] → b；[[a]] → a
    s = re.sub(r"\[\[[^\]|]*\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\s+([^\]]+)\]", r"\1", s)
    s = re.sub(r"\[https?://\S+\]", "", s)
    s = re.sub(r"'''|''", "", s)
    s = re.sub(r"^\s*[|!].*$", "", s, flags=re.M)     # 表格残行
    s = re.sub(r"^=+\s*[^=]*\s*=+\s*$", "", s, flags=re.M)  # 标题行
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{2,}", "\n", s)
    return s.strip()


def lead_of(wikitext: str) -> str:
    """取导语：先剔信息框，再取第一个二级标题之前；跳过图片与分类行。"""
    body = drop_infoboxes(wikitext)
    m = re.search(r"^\s*==[^=]", body, flags=re.M)
    if m:
        body = body[: m.start()]
    paras = [p.strip() for p in body.split("\n") if p.strip()]
    kept = []
    for p in paras:
        if p.startswith(("{{", "[[File:", "[[文件:", "[[Image:", "{|", "|", "!", "}}",
                          "[[Category:", "[[分类:", "__")):
            continue
        kept.append(p)
    return clean_wikitext("\n".join(kept))


def first_sentences(text: str, limit: int = 130) -> str:
    text = re.sub(r"\s*\n\s*", "", text)
    # 去掉开头的读音括注：「（马耳他语：X；英语：Y）」
    text = re.sub(r"^[（(][^）)]*[）)]", "", text).strip()
    sents = re.split(r"(?<=[。！？；])", text)
    out = ""
    for s in sents:
        if not s.strip():
            continue
        if len(out) + len(s) > limit and out:
            break
        out += s
        if len(out) >= 60:
            break
    return out.strip()


def fetch_raw(title: str, retries: int = 3) -> str | None:
    """取 wikitext。

    返回 "" 表示「这个标题在中文维基不存在」（HTTP 404），None 表示网络抓取失败。
    分开是因为上层要按阶梯换标题重试：404 换繁体/搜索命中，网络失败重试。
    """
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": PROXY, "http": PROXY}))
    url = ("https://zh.wikipedia.org/w/index.php?title="
           + urllib.parse.quote(title) + "&action=raw")
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with opener.open(req, timeout=45) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (404, 400):        # 条目不存在：维基对 action=raw 返 404
                return ""
            time.sleep(2 + 3 * attempt)
        except Exception:
            time.sleep(2 + 3 * attempt)
    return None


def _trad(name: str) -> str:
    """简体名转繁体。中文维基的正式标题常是繁体（「傑爾區」而非「杰尔区」），
    而 `titles=` 不做简繁归一，于是简体名一律抓空——实测 1400 个「跳过」里
    有相当一部分就是这么丢的。"""
    try:
        import zhconv
        return zhconv.convert(name, "zh-hant")
    except Exception:
        return name


def search_titles(name: str, limit: int = 6) -> list[str]:
    """按名字搜中文维基标题。返回空列表表示网络失败。"""
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"https": PROXY, "http": PROXY}))
    url = ("https://zh.wikipedia.org/w/api.php?action=query&list=search"
           "&format=json&formatversion=2&srlimit=%d&srsearch=%s"
           % (limit, urllib.parse.quote(name)))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with opener.open(req, timeout=45) as r:
            data = json.loads(r.read().decode("utf-8"))
        return [h["title"] for h in data.get("query", {}).get("search", [])]
    except Exception:
        return []


# 搜索命中允许的最小差异：政区通名后缀（「耶萊尼亞古拉省」对「耶莱尼亚古拉」）
SUFFIX_OK = ("省", "市", "县", "州", "区", "镇", "乡", "岛", "旗", "郡", "村")


def resolve_title(name: str) -> tuple[str | None, str | None, bool]:
    """按「简体 → 繁体 → 搜索」三级找可用的中文维基标题。

    返回 (标题, wikitext, 网络失败)。wikitext 为 ""/None 表示这一级没抓到东西。
    搜索级只认「简体化后与名字相等、或只差一个政区通名后缀」的结果：
    否则「峡湾」会把挪威的峡湾市镇对到地形条目、「萨格勒布」会对到同名城市，
    归属校验虽会再拦一道，这里先别把明显不对的标题递上去。
    """
    for cand in (name, _trad(name)):
        if not cand:
            continue
        txt = fetch_raw(cand)
        if txt is None:
            return None, None, True
        if txt and len(txt) >= 200:
            return cand, txt, False
        if txt and len(txt) < 200:
            red = resolve_redirect(txt)
            if red:
                t2 = fetch_raw(red)
                if t2 is None:
                    return None, None, True
                if t2 and len(t2) >= 200:
                    return red, t2, False
    for hit in search_titles(name):
        if not hit:
            continue
        try:
            import zhconv
            simp = zhconv.convert(hit, "zh-hans")
        except Exception:
            continue
        if simp == name or (simp.startswith(name)
                            and simp[len(name):] in SUFFIX_OK):
            txt = fetch_raw(hit)
            if txt is None:
                return None, None, True
            if txt and len(txt) >= 200:
                return hit, txt, False
            if txt:
                red = resolve_redirect(txt)
                if red:
                    t2 = fetch_raw(red)
                    if t2 is None:
                        return None, None, True
                    if t2 and len(t2) >= 200:
                        return red, t2, False
    return None, None, False


def resolve_redirect(text: str) -> str | None:
    m = re.match(r"\s*#(?:REDIRECT|重定向)\s*\[\[([^\]|#]+)", text, re.I)
    return m.group(1).strip() if m else None


def main() -> int:
    ap = argparse.ArgumentParser(description="欧洲条目生成层摘要")
    ap.add_argument("--level", choices=["province", "city", "both"], default="both")
    ap.add_argument("--limit", type=int, default=0, help="最多处理多少条（0=不限）")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()

    idx = json.loads(INDEX.read_text(encoding="utf-8"))
    by = {str(p["adcode"]): p for p in idx["places"]}
    eu_prov = {a for a, p in by.items()
               if p.get("level") == "province" and str(p.get("parent")) in EUROPE}

    targets = []
    for a, p in by.items():
        lvl = p.get("level")
        if args.level == "province" and lvl != "province":
            continue
        if args.level == "city" and lvl != "city":
            continue
        in_eu = (lvl == "province" and str(p.get("parent")) in EUROPE) or \
                (lvl == "city" and str(p.get("parent")) in eu_prov)
        if not in_eu:
            continue
        if p.get("has_content"):
            continue
        if not has_zh(p["name"]):
            continue                       # 没中文名就没得抓，保留骨架
        targets.append(a)

    targets.sort()
    if args.limit:
        targets = targets[: args.limit]
    print(f"待生成 {len(targets)} 条（level={args.level}, workers={args.workers}）")

    def work(adcode: str) -> None:
        p = by[adcode]
        name = p["name"]
        parent = by.get(str(p.get("parent")))
        # 归属校验用的两层名字：父级政区 + 国家。
        # 结构只有两种 country→province→city 与 country→city（单一制国家），
        # 所以「父级的父级」就是国家；父级的父级是 world 时父级本身即国家。
        country = by.get(str((parent or p).get("parent")))
        if not country or country.get("parent") == "world":
            country = parent
        candidates = [c for c in (country, parent) if c and c.get("name")]

        title, txt, net_fail = resolve_title(name)
        if net_fail or txt is None:
            with _locks:
                _done["fail"] += 1
            return
        if not txt or len(txt) < 200:
            with _locks:
                _done["skip"] += 1
            return
        if "{{disambig" in txt.lower() or "{{消歧义" in txt or "{{Disambig" in txt:
            with _locks:
                _done["skip"] += 1
            return

        lead = lead_of(txt)
        summ = first_sentences(lead)
        # 中文维基的导语常是繁体（「洛維奇州」），**先转简体再做归属校验**：
        # 放在校验之后，等于拿简体国名（「保加利亚」）去比繁体正文（「保加利亞」），
        # 逐个不匹配，实测把大量本可写入的条目误判成「跨洲错配」而跳过。
        try:
            import zhconv
            summ = zhconv.convert(summ, "zh-cn")
        except Exception:
            pass
        if len(summ) < 30:
            with _locks:
                _done["skip"] += 1
            return

        # 归属校验：**必须**在导语里出现国家名或父级政区名。
        #
        # 通名不能单独作为通过条件。撞过的实例：
        #   * 马耳他有两个「拉巴特」（马耳他岛与戈佐岛各一个），按裸名抓到的是
        #     **摩洛哥首都拉巴特**——导语里「首都」「城市」全都有，通名白名单
        #     一路放行，于是两条马耳他条目都写成了摩洛哥首都。这是引入通名
        #     白名单时最危险的一处：凡是首都/大城市名，全世界都有同名条目。
        #   * 北马其顿有个市镇索引名叫「椅」，抓到的是家具条目。
        # 所以：国家名或父级名必须出现；通名只用来在「名字出现在开头」时加分。
        NOT_PLACE = ("家具", "傢具", "用品", "工具", "服饰", "植物", "动物", "食品",
                     "化学", "数学", "物理量", "乐队", "专辑", "电影", "小说", "游戏")
        named = False
        for cand in candidates:
            if cand["name"] in summ:
                named = True
                break
        if not named:
            # 退一步：名字出现在开头 20 字内 + 导语含行政区通名，也算对上
            if not (name in summ[:20] and any(w in summ for w in PLACE_WORDS)):
                with _locks:
                    _done["skip"] += 1
                return
        if any(w in summ for w in NOT_PLACE):
            with _locks:
                _done["skip"] += 1
            return

        f = PLACES / f"{adcode}.json"
        o = json.loads(f.read_text(encoding="utf-8"))
        o["summary"] = summ
        srcs = o.get("sources") or []
        url = "https://zh.wikipedia.org/wiki/" + urllib.parse.quote(title)
        if not any(s.get("url") == url for s in srcs):
            srcs.append({"title": f"{title} — 维基百科", "url": url,
                         "publisher": "维基百科（中文）",
                         "accessed": date.today().isoformat(), "tier": "S2"})
        o["sources"] = srcs
        if o.get("status") == "待补充":
            o["status"] = "草稿"
        o["updated"] = date.today().isoformat()
        if not args.dry:
            f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
        with _locks:
            _done["ok"] += 1
            if _done["ok"] % 50 == 0:
                print(f"  已写 {_done['ok']}（跳过 {_done['skip']} 失败 {_done['fail']}）",
                      flush=True)

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(work, targets))
    print(f"\n{'（dry）' if args.dry else ''}写入 {_done['ok']} · 跳过 {_done['skip']}"
          f" · 抓取失败 {_done['fail']} · 用时 {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
