"""fetch_ih.py — 抓取各省国家级非遗名录（ihchina.cn 代表性项目名录）。

与 _fetch_ih_jiangsu.py 同一端点、同一记录模式、同一限速，只是把省份参数化：
`province=<省级 adcode>` 换成目标省即可，limit=100 被接受，故整省两三页取完。

输出 tools/_corpus/_ih_{slug}.json —— API 原样返回的记录，不做加工。

用法：
    uv run --project .. python -I fetch_ih.py 36 43 51
    uv run --project .. python -I fetch_ih.py --mine      # 本 lane 全部 22 省
"""
from __future__ import annotations

import json
import pathlib
import sys
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent

# 省级 adcode -> (文件 slug, 省全称)。slug 与既有 _ih_jiangsu.json 等保持一致。
PROVS: dict[str, tuple[str, str]] = {
    "11": ("beijing", "北京市"),
    "12": ("tianjin", "天津市"),
    "13": ("hebei", "河北省"),
    "15": ("neimenggu", "内蒙古自治区"),
    "21": ("liaoning", "辽宁省"),
    "22": ("jilin", "吉林省"),
    "23": ("heilongjiang", "黑龙江省"),
    "31": ("shanghai", "上海市"),
    "36": ("jiangxi", "江西省"),
    "43": ("hunan", "湖南省"),
    "45": ("guangxi", "广西壮族自治区"),
    "46": ("hainan", "海南省"),
    "50": ("chongqing", "重庆市"),
    "51": ("sichuan", "四川省"),
    "52": ("guizhou", "贵州省"),
    "53": ("yunnan", "云南省"),
    "54": ("xizang", "西藏自治区"),
    "61": ("shaanxi", "陕西省"),
    "62": ("gansu", "甘肃省"),
    "63": ("qinghai", "青海省"),
    "64": ("ningxia", "宁夏回族自治区"),
    "65": ("xinjiang", "新疆维吾尔自治区"),
}

API = "https://www.ihchina.cn/getProject.html?province={ad}&limit=100&p={p}"
UA = {
    "User-Agent": "huanyu-tuzhi/1.0 (gazetteer data collection)",
    "Referer": "https://www.ihchina.cn/project.html",
    "X-Requested-With": "XMLHttpRequest",
}


def get(url: str, tries: int = 10) -> bytes:
    """该站 TLS 握手间歇性被断，带退避重试（同 _fetch_ih_jiangsu.py）。"""
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=45).read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 + i)
    raise SystemExit(f"FAILED after {tries} tries: {url} ({last})")


def fetch_one(prefix: str) -> int:
    slug, cn = PROVS[prefix]
    ad = f"{prefix}0000"
    out = HERE / f"_ih_{slug}.json"
    if out.exists() and out.stat().st_size > 200:
        try:
            have = json.loads(out.read_text(encoding="utf-8"))
            print(f"[HAVE] {cn}: {len(have)} 条")
            return len(have)
        except Exception:
            pass

    items: list[dict] = []
    seen: set[str] = set()
    p = 1
    while True:
        raw = get(API.format(ad=ad, p=p))
        d = json.loads(raw.decode("utf-8"))
        page = d.get("list") or []
        total = d.get("total")
        if not page:
            break
        for x in page:
            rid = str(x.get("id") or "")
            if rid and rid in seen:
                continue
            if rid:
                seen.add(rid)
            items.append(x)
        if p == 1:
            print(f"  {cn}: total={total}", flush=True)
        if len(items) >= (total or 0) or p >= 100:
            break
        p += 1
        time.sleep(1)

    out.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[OK]   {cn}: {len(items)} 条 -> {out.name}")
    return len(items)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    todo = list(PROVS) if "--mine" in sys.argv else args
    if not todo:
        raise SystemExit(__doc__)
    total = 0
    for p in todo:
        if p not in PROVS:
            print(f"[SKIP] {p}: 非本 lane")
            continue
        try:
            total += fetch_one(p)
        except SystemExit as e:
            print(f"[FAIL] {p}: {e}")
        time.sleep(1)
    print(f"\n合计 {total} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
