"""Fetch the 广东省 national ICH register from ihchina.cn (文化和旅游部 project database).

Same endpoint as _fetch_ih_shandong.py: the 代表性项目名录 page at
https://www.ihchina.cn/project.html loads rows via /getProject.html, and
`province=440000` is 广东省 (adcode). `limit=100` is accepted, so the whole
province comes back in a couple of pages.

Output: tools/_corpus/_ih_guangdong.json — the raw record schema the API returns,
untouched.

Run: python _fetch_ih_guangdong.py
"""
from __future__ import annotations

import json
import pathlib
import time
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "_ih_guangdong.json"

API = "https://www.ihchina.cn/getProject.html?province=440000&limit=100&p={p}"
UA = {
    "User-Agent": "huanyu-tuzhi/1.0 (gazetteer data collection)",
    "Referer": "https://www.ihchina.cn/project.html",
    "X-Requested-With": "XMLHttpRequest",
}


def get(url: str, tries: int = 10) -> bytes:
    """The host drops TLS handshakes intermittently; retry with backoff."""
    last: Exception | None = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=45).read()
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 + i)
    raise SystemExit(f"FAILED after {tries} tries: {url} ({last})")


def main() -> int:
    items: list[dict] = []
    seen: set[str] = set()
    p = 1
    while True:
        raw = get(API.format(p=p))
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
        print(f"page {p}: +{len(page)} (total reported {total}, kept {len(items)})", flush=True)
        if len(items) >= (total or 0) or p >= 100:
            break
        p += 1
        time.sleep(1)  # be polite to a public government site

    OUT.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT.name}: {len(items)} records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
