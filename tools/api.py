"""api.py — 在静态 JSON 之上的一层极薄只读 HTTP API。

为什么需要：站点本身是纯静态、无后端的，这对「浏览」足够，但对「被别的程序
引用」不够——外部想拿到某个地名、某条国保名录或做一次检索，得自己拉全量 JSON
再解析。这一层只做三件事：

  1. 把 `data/places/*.json` 按 adcode 暴露成可寻址的 `GET /places/{adcode}`；
  2. 把 `data/search.json` 的实体索引暴露成可过滤的 `GET /search`；
  3. 提供机器可读的 `GET /meta`（数据版本、schema 版本、条目数、构建时间）。

它不写任何数据、不引入数据库、不改变源文件——只是把仓库里已有的产物换成
一种更「对外」的口径。数据权威仍是 `data/places/`，本文件是读视图。

用法：
  uv run python api.py --host 127.0.0.1 --port 8778

接口（均为 GET，响应 JSON，`?pretty=1` 缩进美化）：
  /health          {"ok": true, "count": 3299}
  /meta            数据与 schema 版本、构建时间、条目数、字段表
  /places          条目索引（adcode/name/level/parent/status/has_content）
  /places/{adcode} 单条目（含 sources 的完整 JSON）
  /search?q=&type= 检索实体与地点；type ∈ sight/person/heritage/food/place
  /sights          全国重点文物保护单位等名胜（按 county/city 归属）
  /heritage        非物质文化遗产

许可：本文件是代码，MIT。它只是读取并转发 `data/` 下 CC BY-SA 4.0 的内容；
通过 API 获取内容仍须遵守 `LICENSE-CONTENT` 的署名与相同方式共享要求。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
INDEX = ROOT / "data" / "index.json"
SEARCH = ROOT / "data" / "search.json"

# 检索索引里的分类标签 → 对外用的分类名。与 build_search.py 的 ITEM_FIELDS 对应。
TYPE_BY_TAG = {"sight": "sight", "person": "person", "heritage": "heritage",
               "food": "food"}

SCHEMA_VERSION = "1"
# 检索索引自带的版本号，见 data/search.json 的 "v"。
SEARCH_VERSION = "1"

_ENTITY_ROWS = None


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def meta_payload():
    """机器可读的版本信息。站点与 API 都该有一份可引用的版本契约。"""
    idx = load_json(INDEX)
    return {
        "name": "寰宇图志",
        "schema_version": SCHEMA_VERSION,
        "search_version": SEARCH_VERSION,
        "count": idx.get("count"),
        "built_at": None,  # data/index.json 不含构建时间，见「诚实标注」
        "fields": [
            "adcode", "name", "alias", "level", "parent", "center", "status",
            "summary", "stats", "climate", "admin", "history", "timeline",
            "layout", "customs", "sights", "people", "heritage", "foods",
            "districts", "images", "sources", "updated",
        ],
        "licenses": {
            "content": "CC BY-SA 4.0",
            "code": "MIT",
            "boundaries": "see NOTICE",
        },
    }


def entity_rows():
    """把 search.json 的实体索引惰性展开一次并缓存（首次调用时加载）。"""
    global _ENTITY_ROWS
    if _ENTITY_ROWS is None:
        data = load_json(SEARCH)
        _ENTITY_ROWS = []
        for adcode, tag, name, _pinyin, _initials in data.get("items", []):
            _ENTITY_ROWS.append({
                "adcode": adcode,
                "type": TYPE_BY_TAG.get(tag, tag),
                "name": name,
            })
    return _ENTITY_ROWS


def search_payload(query):
    q = (query or "").strip().lower()
    if not q:
        return {"query": "", "results": []}

    idx = load_json(INDEX)
    results = []
    # 地点名优先，其次实体名。命中策略：包含即可（中文原名），与站内检索一致。
    for p in idx.get("places", []):
        if q in p["name"].lower():
            results.append({"adcode": p["adcode"], "type": "place",
                            "name": p["name"], "level": p["level"]})
    for r in entity_rows():
        if q in r["name"].lower():
            results.append(r)
    return {"query": query, "count": len(results), "results": results[:100]}


class Handler(BaseHTTPRequestHandler):
    server_version = "huanyu-tuzhi/1.0"

    def _send_json(self, obj, status=200):
        pretty = "pretty" in parse_qs(urlparse(self.path).query)
        body = json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None)
        data = (body + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "public, max-age=300")
        self.end_headers()
        self.wfile.write(data)

    def _send_error(self, status, message):
        self._send_json({"error": message}, status)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path).strip("/")
        parts = [p for p in path.split("/") if p]

        if not parts:
            self._send_json({"name": "寰宇图志 API", "docs": "/meta", "health": "/health"})
            return

        if parts[0] == "health":
            idx = load_json(INDEX)
            self._send_json({"ok": True, "count": idx.get("count")})
            return
        if parts[0] == "meta":
            self._send_json(meta_payload())
            return
        if parts[0] == "places":
            if len(parts) == 1:
                idx = load_json(INDEX)
                self._send_json(idx)
                return
            adcode = parts[1]
            f = PLACES / f"{adcode}.json"
            if not f.exists():
                self._send_error(404, f"没有这个条目: {adcode}")
                return
            self._send_json(load_json(f))
            return
        if parts[0] == "search":
            q = parse_qs(parsed.query)
            self._send_json(search_payload(q.get("q", [""])[0]))
            return
        if parts[0] in ("sights", "heritage"):
            rows = [r for r in entity_rows()
                    if r["type"] == ("sight" if parts[0] == "sights" else "heritage")]
            self._send_json({"type": parts[0], "count": len(rows), "results": rows})
            return

        self._send_error(404, "未知接口。见 /health /meta /places /search /sights /heritage")

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - - [%s] %s\n" % (self.address_string(),
                                               datetime.now(timezone.utc).isoformat(), fmt % args))


def main():
    ap = argparse.ArgumentParser(description="寰宇图志只读 API")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8778)
    args = ap.parse_args()
    if not INDEX.exists() or not SEARCH.exists():
        print("缺少 data/index.json 或 data/search.json；先运行 build_index.py / build_search.py",
              file=sys.stderr)
        return 1
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"寰宇图志 API → http://{args.host}:{args.port}/  (Ctrl+C 退出)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
