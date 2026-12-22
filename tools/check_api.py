"""check_api.py — 只读 API 的回归检查。

为什么需要：api.py 是把静态站点升级成「数据源」的那一层，但它一旦把字段或
路由改坏，站点本身不会报错（api.py 与页面渲染互不相干），只能靠这里拦住。
这层检查断言的是「外部程序拿到的口径」：

  - /health 报 ok 且条目数与 data/index.json 一致；
  - /meta 暴露 schema/search 版本与许可声明；
  - /places/{adcode} 返回的 adcode 与请求一致；
  - /search 对中文原名命中，且结果里带 type/adcode；
  - /sights 与 /heritage 的分类过滤正确；
  - 不存在的 adcode 返回 404（而不是 500 或空 body）。

用法：
  uv run python check_api.py
退出码非 0 表示有回归。
"""
from __future__ import annotations

import json
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

from api import Handler, load_json, INDEX, SEARCH  # noqa: E402  (tools/ 同目录)


def fetch(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def check(cond, label):
    if cond:
        print(f"  ✓ {label}")
    else:
        print(f"  ✗ {label}")
        global FAILED
        FAILED = True


FAILED = False


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()

    try:
        idx = load_json(INDEX)
        total = idx["count"]

        _, health = fetch(f"{base}/health")
        check(health.get("ok") is True and health.get("count") == total,
              f"/health 报 ok 且 count={total}")

        _, meta = fetch(f"{base}/meta")
        check(meta.get("schema_version") == "1", "/meta 暴露 schema_version=1")
        check(meta.get("licenses", {}).get("content") == "CC BY-SA 4.0",
              "/meta 声明内容许可 CC BY-SA 4.0")
        check(meta.get("count") == total, "/meta 的 count 与索引一致")

        _, place = fetch(f"{base}/places/410300")
        check(place.get("adcode") == "410300", "/places/410300 返回匹配条目")
        check(isinstance(place.get("sources"), list), "条目带 sources 数组")

        _, res = fetch(f"{base}/search?q=" + urllib.parse.quote("龙门"))
        check(res.get("count", 0) > 0 and any(r["type"] == "sight" for r in res["results"]),
              "/search 中文原名命中且含 sight 类型")

        _, sights = fetch(f"{base}/sights")
        check(sights["type"] == "sights" and all(r["type"] == "sight" for r in sights["results"]),
              "/sights 只返回 sight 类型")
        _, heritage = fetch(f"{base}/heritage")
        check(heritage["type"] == "heritage"
              and all(r["type"] == "heritage" for r in heritage["results"]),
              "/heritage 只返回 heritage 类型")

        try:
            fetch(f"{base}/places/999999")
            check(False, "/places/999999 返回 404")
        except urllib.error.HTTPError as e:
            check(e.code == 404, "/places/999999 返回 404")

        print(f"\nAPI 检查{'未通过' if FAILED else '通过'}（条目数 {total}）")
        return 1 if FAILED else 0
    finally:
        server.shutdown()


if __name__ == "__main__":
    sys.exit(main())
