#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""寰宇图志 — 来源链接可达性审计。

并发探测 data/places/*.json 中的 sources[].url（或 --images 时的 images[].origin），
按 host、按 adcode 前缀（省）汇总，并输出 JSON + Markdown 报告。

用法（在 tools/ 目录下）：
    C:/Users/34748/.local/bin/uv.exe run python check_sources_links.py
    C:/Users/34748/.local/bin/uv.exe run python check_sources_links.py --limit 50
    C:/Users/34748/.local/bin/uv.exe run python check_sources_links.py --host zh.wikipedia.org
    C:/Users/34748/.local/bin/uv.exe run python check_sources_links.py --prefix 41
    C:/Users/34748/.local/bin/uv.exe run python check_sources_links.py --images
    C:/Users/34748/.local/bin/uv.exe run python check_sources_links.py --no-proxy

退出码：
    0  正常（死链率未超阈值，或 --limit 试跑）
    1  死链率超过 --threshold（默认 0.10）
    2  网络不可达（--no-proxy 直连失败，或代理未启动），报告仍会写出

只依赖标准库，避免给 tools 的 uv 环境增加依赖。
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import random
import socket
import ssl
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

UA = "HuanyuTuzhi-LinkCheck/1.0 (https://huanyu-tuzhi-4z4.pages.dev; contact via repo)"
DEFAULT_PROXY = "http://127.0.0.1:7897"
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Range": "bytes=0-2047",
    "Connection": "close",
}

CATEGORY_LABELS = {
    "ok": "可达（2xx/3xx）",
    "not_found": "404/410 资源不存在",
    "forbidden": "401/403 拒绝访问（可能反爬）",
    "rate_limited": "429 限流",
    "server_error": "5xx 服务器错误",
    "timeout": "超时",
    "dns": "DNS 解析失败",
    "tls": "证书/TLS 错误",
    "connection": "连接失败（拒绝/重置/不可达）",
    "http_error": "其他 HTTP 错误（4xx 等）",
    "invalid": "URL 格式错误",
}
FAILURE_ORDER = ["not_found", "forbidden", "rate_limited", "server_error",
                 "timeout", "dns", "tls", "connection", "http_error", "invalid"]
HARD_FAILURES = {"not_found", "server_error", "timeout", "dns", "tls",
                 "connection", "http_error", "invalid"}


@dataclass
class Target:
    url: str
    refs: int = 0
    first_adcode: str = ""
    first_name: str = ""
    first_title: str = ""
    index: int = 0


@dataclass
class Result:
    url: str
    category: str
    status: int | None = None
    error: str = ""
    final_url: str = ""
    elapsed: float = 0.0
    attempts: int = 1


@dataclass
class Place:
    adcode: str
    name: str
    level: str
    parent: str
    sources: list = field(default_factory=list)
    images: list = field(default_factory=list)


def log(msg: str) -> None:
    print(msg, flush=True)


def load_places(root: Path) -> list[Place]:
    files = sorted((root / "data" / "places").glob("*.json"))
    places: list[Place] = []
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            log(f"[warn] 无法读取 {f.name}: {exc}")
            continue
        places.append(Place(
            adcode=str(d.get("adcode", "")),
            name=str(d.get("name", "")),
            level=str(d.get("level", "")),
            parent=str(d.get("parent", "")),
            sources=d.get("sources") or [],
            images=d.get("images") or [],
        ))
    places.sort(key=lambda p: p.adcode)
    return places


def build_targets(places: list[Place], images: bool) -> dict[str, Target]:
    targets: dict[str, Target] = {}
    for p in places:
        if images:
            items = p.images
            key = "origin"
        else:
            items = p.sources
            key = "url"
        for item in items:
            if not isinstance(item, dict):
                continue
            url = (item.get(key) or "").strip()
            if not url:
                continue
            t = targets.get(url)
            if t is None:
                t = Target(url=url, first_adcode=p.adcode, first_name=p.name,
                           first_title=str(item.get("title") or item.get("caption") or ""),
                           index=len(targets))
                targets[url] = t
            t.refs += 1
    return targets


def build_province_names(places: list[Place]) -> dict[str, str]:
    names: dict[str, str] = {}
    for p in places:
        if p.level == "province" and len(p.adcode) == 6:
            names[p.adcode[:2]] = p.name
    return names


def group_of(adcode: str, province_names: dict[str, str]) -> str:
    if len(adcode) == 3:
        return "00 海外·国家条目"
    if adcode == "100000":
        return "10 中国"
    pref = adcode[:2]
    if pref in province_names:
        return f"{pref} {province_names[pref]}"
    return f"{pref} 其他"


def resolve_proxy(args: argparse.Namespace) -> str | None:
    if args.no_proxy:
        return None
    if args.proxy:
        return args.proxy
    for var in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        val = os.environ.get(var)
        if val:
            return val
    return DEFAULT_PROXY


def make_opener(proxy: str | None) -> urllib.request.OpenerDirector:
    handlers: list = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    else:
        # 显式空 ProxyHandler，避免环境变量里的代理在 --no-proxy 时仍生效
        handlers.append(urllib.request.ProxyHandler({}))
    ctx = ssl.create_default_context()
    handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


def classify_status(status: int) -> str:
    if 200 <= status < 400:
        return "ok"
    if status in (404, 410):
        return "not_found"
    if status in (401, 403, 451):
        return "forbidden"
    if status == 429:
        return "rate_limited"
    if 500 <= status < 600:
        return "server_error"
    return "http_error"


def classify_reason(reason) -> str:  # noqa: ANN001
    if isinstance(reason, socket.gaierror):
        return "dns"
    if isinstance(reason, ssl.SSLError):
        return "tls"
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(reason, (ConnectionRefusedError, ConnectionResetError, ConnectionAbortedError)):
        return "connection"
    text = str(reason).lower()
    if "getaddrinfo" in text or "name or service not known" in text or "nodename nor servname" in text:
        return "dns"
    if "certificate" in text or "ssl" in text or "tls" in text:
        return "tls"
    if "timed out" in text or "timeout" in text:
        return "timeout"
    if "refused" in text or "reset" in text or "unreachable" in text or "eof" in text:
        return "connection"
    return "connection"


def normalize_url(url: str) -> str:
    """把中文/空格等非 ASCII 字符百分号编码；已有 %XX 保持原样。"""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return url
    safe = "/?&=#%+@[]!$'()*,;~:"
    path = urllib.parse.quote(parts.path, safe=safe)
    query = urllib.parse.quote(parts.query, safe=safe)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, query, parts.fragment))


def check_url(url: str, timeout: float, proxy: str | None, retries: int) -> Result:
    attempts = max(1, retries + 1)
    last = Result(url=url, category="connection", error="未执行")
    started_all = time.monotonic()
    request_url = normalize_url(url)

    for attempt in range(1, attempts + 1):
        started = time.monotonic()
        retry_after = 0.0
        try:
            req = urllib.request.Request(request_url, headers=HEADERS, method="GET")
            opener = make_opener(proxy)
            with opener.open(req, timeout=timeout) as resp:
                status = getattr(resp, "status", None) or resp.getcode()
                try:
                    resp.read(2048)
                except Exception:  # noqa: BLE001 — 只要拿到响应头就算可达
                    pass
                final = resp.geturl()
                return Result(url=url, category=classify_status(int(status)),
                              status=int(status), final_url=final,
                              elapsed=time.monotonic() - started, attempts=attempt)
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            cat = classify_status(status)
            last = Result(url=url, category=cat, status=status,
                          error=f"HTTP {status} {exc.reason}",
                          elapsed=time.monotonic() - started, attempts=attempt)
            try:
                ra = exc.headers.get("Retry-After") if exc.headers else None
                if ra and str(ra).strip().isdigit():
                    retry_after = float(str(ra).strip())
            except Exception:  # noqa: BLE001
                retry_after = 0.0
            try:
                exc.close()
            except Exception:  # noqa: BLE001
                pass
            if cat in ("not_found", "http_error"):
                return last
        except urllib.error.URLError as exc:
            cat = classify_reason(exc.reason)
            last = Result(url=url, category=cat, error=f"{type(exc.reason).__name__}: {exc.reason}",
                          elapsed=time.monotonic() - started, attempts=attempt)
        except (TimeoutError, socket.timeout) as exc:
            last = Result(url=url, category="timeout", error=f"{type(exc).__name__}: {exc}",
                          elapsed=time.monotonic() - started, attempts=attempt)
        except ssl.SSLError as exc:
            last = Result(url=url, category="tls", error=f"{type(exc).__name__}: {exc}",
                          elapsed=time.monotonic() - started, attempts=attempt)
        except ValueError as exc:
            return Result(url=url, category="invalid", error=str(exc), attempts=attempt)
        except Exception as exc:  # noqa: BLE001 — 单条 URL 的异常不能中断整批
            last = Result(url=url, category="connection",
                          error=f"{type(exc).__name__}: {exc}",
                          elapsed=time.monotonic() - started, attempts=attempt)

        if attempt < attempts:
            # 429/403 往往是站点限流，退避久一点；优先遵守 Retry-After
            base = 3.0 if last.category in ("rate_limited", "forbidden") else 0.6
            delay = base * attempt + random.random() * 0.4
            if retry_after:
                delay = max(delay, min(90.0, retry_after) + random.random())
            time.sleep(delay)

    last.elapsed = time.monotonic() - started_all
    return last


def fmt_pct(num: int, den: int) -> str:
    return f"{num / den * 100:.1f}%" if den else "—"


def summarize(results: list[Result], targets: dict[str, Target],
              province_names: dict[str, str]) -> dict:
    cats = Counter(r.category for r in results)
    by_host: dict[str, dict] = {}
    by_prefix: dict[str, dict] = {}

    for r in results:
        t = targets[r.url]
        host = urllib.parse.urlparse(r.url).netloc or "(空)"
        group = group_of(t.first_adcode, province_names)
        for bucket, key in ((by_host, host), (by_prefix, group)):
            item = bucket.setdefault(key, {"urls": 0, "ok": 0, "dead": 0,
                                           "records": 0, "failures": Counter(),
                                           "failure_records": Counter()})
            item["urls"] += 1
            item["records"] += t.refs
            if r.category == "ok":
                item["ok"] += 1
            else:
                item["dead"] += 1
                item["failures"][r.category] += 1
                item["failure_records"][r.category] += t.refs

    def finalize(bucket: dict[str, dict]) -> dict:
        out = {}
        for key, item in bucket.items():
            out[key] = {
                "urls": item["urls"],
                "records": item["records"],
                "ok": item["ok"],
                "dead": item["dead"],
                "dead_rate": round(item["dead"] / item["urls"], 4) if item["urls"] else 0,
                "failures": dict(sorted(item["failures"].items(),
                                        key=lambda kv: (-kv[1], kv[0]))),
                "failure_records": dict(sorted(item["failure_records"].items(),
                                               key=lambda kv: (-kv[1], kv[0]))),
            }
        return dict(sorted(out.items(), key=lambda kv: (-kv[1]["urls"], kv[0])))

    total = len(results)
    ok = cats.get("ok", 0)
    dead = total - ok
    hard = sum(cats.get(c, 0) for c in HARD_FAILURES)
    cat_records = Counter()
    for r in results:
        cat_records[r.category] += targets[r.url].refs
    dead_links = []
    for r in results:
        if r.category == "ok":
            continue
        t = targets[r.url]
        suspicious = bool("条目内" in r.url or "Weather_box" in r.url
                          or "{" in r.url or "}" in r.url)
        dead_links.append({
            "url": r.url,
            "category": r.category,
            "category_label": CATEGORY_LABELS.get(r.category, r.category),
            "status": r.status,
            "error": r.error,
            "refs": t.refs,
            "first_adcode": t.first_adcode,
            "first_name": t.first_name,
            "host": urllib.parse.urlparse(r.url).netloc,
            "final_url": r.final_url,
            "suspicious_url": suspicious,
        })
    dead_links.sort(key=lambda d: (-d["refs"], d["category"], d["url"]))

    return {
        "checked": total,
        "ok": ok,
        "dead": dead,
        "dead_rate": round(dead / total, 4) if total else 0,
        "hard_dead": hard,
        "hard_dead_rate": round(hard / total, 4) if total else 0,
        "categories": {c: cats.get(c, 0) for c in ["ok"] + FAILURE_ORDER if cats.get(c, 0)},
        "category_records": {c: cat_records.get(c, 0) for c in ["ok"] + FAILURE_ORDER
                             if cat_records.get(c, 0)},
        "by_host": finalize(by_host),
        "by_prefix": finalize(by_prefix),
        "dead_links": dead_links,
        "suspicious_urls": sum(1 for d in dead_links if d["suspicious_url"]),
    }


def probe_connectivity(targets: dict[str, Target], timeout: float,
                       proxy: str | None) -> list[Result]:
    """对最多 3 个不同 host 做一次轻量预检。"""
    seen: set[str] = set()
    picks: list[Target] = []
    for t in targets.values():
        host = urllib.parse.urlparse(t.url).netloc
        if host and host not in seen:
            seen.add(host)
            picks.append(t)
        if len(picks) >= 3:
            break
    return [check_url(t.url, timeout=timeout, proxy=proxy, retries=0) for t in picks]


def datav_special(places: list[Place], results: list[Result],
                  targets: dict[str, Target], full_run: bool,
                  timeout: float, proxy: str | None) -> dict:
    """S0 边界链接专项：DataV 的 leaf 引用与 _full.json 存在性。"""
    children = Counter(p.parent for p in places)
    datav_total = 0
    datav_urls: set[str] = set()
    leaf_total = 0
    leaf_parent = 0
    leaf_own = 0
    leaf_other = 0
    leaf_own_items: list[dict] = []
    datav_refs = 0

    for p in places:
        for s in p.sources:
            if not isinstance(s, dict):
                continue
            url = (s.get("url") or "").strip()
            m = _datav_code(url)
            if not m:
                continue
            datav_total += 1
            datav_urls.add(url)
            datav_refs += 1
            if children.get(p.adcode, 0) != 0:
                continue
            leaf_total += 1
            if m == p.adcode:
                leaf_own += 1
                leaf_own_items.append({"adcode": p.adcode, "name": p.name,
                                       "url": url, "refs": 1})
            elif m == p.parent:
                leaf_parent += 1
            else:
                leaf_other += 1

    # 已探测的 DataV URL 结果
    cited_ok = cited_dead = 0
    cited_dead_items = []
    for r in results:
        if _datav_code(r.url):
            if r.category == "ok":
                cited_ok += 1
            else:
                cited_dead += 1
                t = targets[r.url]
                cited_dead_items.append({"url": r.url, "category": r.category,
                                         "status": r.status, "error": r.error,
                                         "refs": t.refs, "first_adcode": t.first_adcode})

    samples = []
    if full_run:
        # 每个省抽一个叶子条目，验证“自己的 _full.json”是否真的 404
        by_prov: dict[str, Place] = {}
        for p in places:
            if children.get(p.adcode, 0) == 0 and p.adcode not in ("100000",):
                if len(p.adcode) == 6:
                    by_prov.setdefault(p.adcode[:2], p)
        picks = list(by_prov.values())
        for p in picks:
            url = f"https://geo.datav.aliyun.com/areas_v3/bound/{p.adcode}_full.json"
            r = check_url(url, timeout=timeout, proxy=proxy, retries=0)
            samples.append({"adcode": p.adcode, "name": p.name,
                            "url": url, "category": r.category,
                            "status": r.status, "error": r.error})

    return {
        "datav_source_records": datav_total,
        "datav_unique_urls": len(datav_urls),
        "leaf_entries_with_datav_source": leaf_total,
        "leaf_cites_parent": leaf_parent,
        "leaf_cites_own": leaf_own,
        "leaf_cites_other": leaf_other,
        "leaf_own_items": leaf_own_items,
        "cited_urls_checked": cited_ok + cited_dead,
        "cited_urls_ok": cited_ok,
        "cited_urls_dead": cited_dead,
        "cited_dead_items": cited_dead_items,
        "own_file_sample": {
            "probed": len(samples),
            "not_found": sum(1 for s in samples if s["category"] == "not_found"),
            "ok": sum(1 for s in samples if s["category"] == "ok"),
            "items": samples,
        } if full_run else {"probed": 0, "note": "非全量模式未做抽样探测"},
    }


def _datav_code(url: str) -> str | None:
    marker = "geo.datav.aliyun.com/areas_v3/bound/"
    if marker not in url:
        return None
    tail = url.split(marker, 1)[1]
    code = tail.split("_full.json", 1)[0]
    return code if code.isdigit() else None


def write_markdown(path: Path, meta: dict, summary: dict, dead_links: list[dict],
                  label: str, datav: dict | None = None) -> None:
    lines: list[str] = []
    lines.append(f"# {label}可达性审计报告")
    lines.append("")
    lines.append(f"- 生成时间：{meta['generated_at']}")
    lines.append(f"- 仓库：`{meta['repo']}`")
    lines.append(f"- 探测模式：{meta['mode_label']}")
    lines.append(f"- 代理：{meta['proxy'] or '不使用（--no-proxy）'}")
    lines.append(f"- 并发：{meta['concurrency']}（单 host 上限 {meta.get('per_host', '—')}，"
                 f"最小间隔 {meta.get('min_interval', 0)}s）；"
                 f"超时：{meta['timeout']}s；重试：{meta['retries']} 次")
    lines.append(f"- 筛选：host={meta['host'] or '全部'}；prefix={meta['prefix'] or '全部'}；limit={meta['limit'] or '无'}")
    lines.append(f"- 耗时：{meta['elapsed_seconds']:.1f}s")
    lines.append("")

    s = summary
    lines.append("## 总体统计")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("|---|---:|")
    lines.append(f"| 扫描条目数 | {meta['places']} |")
    lines.append(f"| {meta['record_label']} | {meta['records']} |")
    lines.append(f"| 唯一 URL（筛选前） | {meta['unique_before_limit']} |")
    lines.append(f"| 实际探测 URL | {s['checked']} |")
    lines.append(f"| 可达 URL | {s['ok']} |")
    lines.append(f"| 死链 URL | {s['dead']} |")
    lines.append(f"| **死链率** | **{s['dead_rate'] * 100:.2f}%** |")
    lines.append(f"| 硬死链（不含 401/403/429） | {s['hard_dead']}（{s['hard_dead_rate'] * 100:.2f}%） |")
    lines.append(f"| 引用记录总数 | {meta['records']} |")
    lines.append(f"| 实际探测 URL 的引用记录数 | {meta['records_checked']} |")
    lines.append(f"| 其中疑似拼接的坏 URL | {s.get('suspicious_urls', 0)} |")
    lines.append("")

    lines.append("## 失败分类")
    lines.append("")
    lines.append("| 分类 | 唯一 URL 数 | 引用记录数 | 占已探测 URL |")
    lines.append("|---|---:|---:|---:|")
    for cat, count in s["categories"].items():
        recs = s["category_records"].get(cat, 0)
        lines.append(f"| {CATEGORY_LABELS.get(cat, cat)} | {count} | {recs} | {fmt_pct(count, s['checked'])} |")
    lines.append("")

    lines.append("## 按 host 分组")
    lines.append("")
    lines.append("| host | 唯一 URL | 引用记录 | 可达 | 死链 | 死链率 | 404 | 401/403 | 5xx | 超时 | DNS/TLS | 其他失败 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for host, item in s["by_host"].items():
        f = item["failures"]
        other = sum(v for k, v in f.items()
                    if k not in ("not_found", "forbidden", "server_error", "timeout", "dns", "tls"))
        dns_tls = f.get("dns", 0) + f.get("tls", 0)
        lines.append(
            f"| {host} | {item['urls']} | {item['records']} | {item['ok']} | {item['dead']} | "
            f"{item['dead_rate'] * 100:.1f}% | {f.get('not_found', 0)} | "
            f"{f.get('forbidden', 0)} | {f.get('server_error', 0)} | "
            f"{f.get('timeout', 0)} | {dns_tls} | {other} |")
    lines.append("")

    lines.append("## 按 adcode 前缀（省）分组")
    lines.append("")
    lines.append("| 分组 | 唯一 URL | 引用记录 | 可达 | 死链 | 死链率 |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for group, item in s["by_prefix"].items():
        lines.append(f"| {group} | {item['urls']} | {item['records']} | {item['ok']} | {item['dead']} | "
                     f"{item['dead_rate'] * 100:.1f}% |")
    lines.append("")

    if datav is not None:
        lines.append("## DataV S0 边界链接专项")
        lines.append("")
        lines.append("| 指标 | 数值 |")
        lines.append("|---|---:|")
        lines.append(f"| DataV 来源记录 | {datav['datav_source_records']} |")
        lines.append(f"| DataV 唯一 URL | {datav['datav_unique_urls']} |")
        lines.append(f"| 含 DataV 来源的叶子条目 | {datav['leaf_entries_with_datav_source']} |")
        lines.append(f"| 叶子条目引用父级 `{'{parent}'}_full.json` | {datav['leaf_cites_parent']} |")
        lines.append(f"| **叶子条目引用自己 `{'{adcode}'}_full.json`** | **{datav['leaf_cites_own']}** |")
        lines.append(f"| 叶子条目引用其他 adcode | {datav['leaf_cites_other']} |")
        lines.append(f"| 已探测 DataV URL 可达 / 死链 | {datav['cited_urls_ok']} / {datav['cited_urls_dead']} |")
        if datav["own_file_sample"]["probed"]:
            sm = datav["own_file_sample"]
            lines.append(f"| 抽样：叶子自己的 `_full.json` 404 | {sm['not_found']} / {sm['probed']} |")
            lines.append("")
            lines.append("抽样明细（每个省取第一个叶子条目，直接探测其自身 `_full.json`）：")
            lines.append("")
            lines.append("| adcode | 名称 | HTTP/分类 | URL |")
            lines.append("|---|---|---|---|")
            for it in sm["items"]:
                lines.append(f"| {it['adcode']} | {it['name']} | {it['category']}"
                             f"{('/' + str(it['status'])) if it['status'] else ''} | {it['url']} |")
        if datav["cited_dead_items"]:
            lines.append("")
            lines.append("已引用 DataV URL 中的死链：")
            lines.append("")
            for it in datav["cited_dead_items"]:
                lines.append(f"- [{it['category']}] {it['url']}（引用 {it['refs']} 次，"
                             f"首见 {it['first_adcode']}）")
        lines.append("")

    lines.append("## 死链明细")
    lines.append("")
    if not dead_links:
        lines.append("无死链。")
    else:
        lines.append(f"共 {len(dead_links)} 条唯一死链，按引用次数降序。每条均给出可复制 URL、"
                     f"首次出现条目 adcode 与引用次数。完整数据见 `{meta['json_name']}` 与 `dead_links.csv`。")
        lines.append("")
        current = None
        for d in dead_links:
            if d["category"] != current:
                current = d["category"]
                lines.append(f"### {CATEGORY_LABELS.get(current, current)}（"
                             f"{sum(1 for x in dead_links if x['category'] == current)} 条）")
                lines.append("")
            status = f" HTTP {d['status']}" if d["status"] else ""
            err = f"；{d['error']}" if d["error"] else ""
            flag = " ⚠️疑似拼接 URL" if d.get("suspicious_url") else ""
            lines.append(f"- [refs={d['refs']}] {d['url']} — 首见 `{d['first_adcode']}` "
                         f"{d['first_name']}{status}{err}{flag}")
        lines.append("")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_csv(path: Path, dead_links: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["url", "category", "status", "refs", "first_adcode", "first_name", "error"])
        for d in dead_links:
            w.writerow([d["url"], d["category"], d["status"] or "", d["refs"],
                        d["first_adcode"], d["first_name"], d["error"]])


def main() -> int:
    parser = argparse.ArgumentParser(
        description="寰宇图志来源链接可达性审计（sources[].url / images[].origin）")
    parser.add_argument("--limit", type=int, default=0, help="只查前 N 个唯一 URL（试跑）")
    parser.add_argument("--host", default="", help="只查某 host（支持逗号分隔的多个）")
    parser.add_argument("--prefix", default="", help="只查某 adcode 前缀（如 41，支持逗号分隔）")
    parser.add_argument("--timeout", type=float, default=25.0, help="单次请求超时秒数（默认 25）")
    parser.add_argument("--concurrency", type=int, default=20, help="并发数（默认 20）")
    parser.add_argument("--per-host", type=int, default=6,
                        help="同一 host 的并发上限（默认 6，避免被维基等站点限流）")
    parser.add_argument("--min-interval", type=float, default=0.0,
                        help="同一 host 两次请求的最小间隔秒数（默认 0；Wikimedia 建议 0.6–1.0）")
    parser.add_argument("--numeric-adcode", action="store_true",
                        help="只审计 adcode 为纯数字的条目（锁定中国区 3299 条快照，排除并发生成的海外骨架）")
    parser.add_argument("--retries", type=int, default=1, help="失败重试次数（默认 1，即至少两次尝试）")
    parser.add_argument("--images", action="store_true", help="改查 images[].origin")
    parser.add_argument("--no-proxy", action="store_true", help="不使用代理（默认走 127.0.0.1:7897）")
    parser.add_argument("--proxy", default="", help="代理 URL（默认取环境变量或 http://127.0.0.1:7897）")
    parser.add_argument("--threshold", type=float, default=0.10, help="死链率阈值（默认 0.10）")
    parser.add_argument("--output-dir", default="", help="报告输出目录（默认 tmp/accept/links）")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

    root = Path(__file__).resolve().parent.parent
    out_dir = Path(args.output_dir) if args.output_dir else root / "tmp" / "accept" / "links"
    out_dir.mkdir(parents=True, exist_ok=True)

    places = load_places(root)
    if args.numeric_adcode:
        import re
        places = [p for p in places if re.fullmatch(r"\d{3,6}", p.adcode)]
    if not places:
        log(f"[错误] 没有在 {root / 'data' / 'places'} 找到条目 JSON。")
        return 2

    province_names = build_province_names(places)
    targets = build_targets(places, images=args.images)
    total_unique = len(targets)
    total_records = sum(t.refs for t in targets.values())

    hosts = [h.strip().lower() for h in args.host.split(",") if h.strip()]
    prefixes = [p.strip() for p in args.prefix.split(",") if p.strip()]

    def host_match(url: str) -> bool:
        if not hosts:
            return True
        netloc = urllib.parse.urlparse(url).netloc.lower()
        return any(netloc == h or netloc.endswith("." + h) for h in hosts)

    filtered = [t for t in targets.values()
                if host_match(t.url) and (not prefixes or any(t.first_adcode.startswith(p) for p in prefixes))]
    filtered.sort(key=lambda t: t.index)
    unique_before_limit = len(filtered)
    if args.limit and args.limit > 0:
        filtered = filtered[:args.limit]

    # 重新编号，保持稳定顺序
    for i, t in enumerate(filtered):
        t.index = i
    target_map = {t.url: t for t in filtered}

    mode_label = "图片 origin（images[].origin）" if args.images else "来源链接（sources[].url）"
    record_label = "图片 origin 记录" if args.images else "来源记录"
    log(f"寰宇图志链接审计：{len(places)} 条目，{total_records} 条{record_label}，"
        f"{total_unique} 个唯一 URL；筛选后待查 {len(filtered)} 个。")
    log(f"模式：{mode_label}；并发 {args.concurrency}（单 host {args.per_host}）；超时 {args.timeout}s；"
        f"重试 {args.retries} 次；代理 {resolve_proxy(args) or '无'}")

    proxy = resolve_proxy(args)

    # --no-proxy 且直连不通时，先给出明确中文提示，避免整批超时后抛栈
    if args.no_proxy and filtered:
        log("预检直连连通性……")
        probes = probe_connectivity(target_map, timeout=min(8.0, args.timeout), proxy=None)
        if probes and all(p.category in ("timeout", "dns", "tls", "connection") for p in probes):
            detail = "；".join(f"{p.url} → {CATEGORY_LABELS[p.category]}" for p in probes)
            log("")
            log("[网络不可达] 当前使用 --no-proxy 直连，所有预检目标均失败：")
            log(f"  {detail}")
            log("  本仓库的来源链接大量位于 zh.wikipedia.org / geo.datav.aliyun.com 等境外或需代理的站点。")
            log("  需要本地代理：请先启动 http://127.0.0.1:7897（或设置 HTTPS_PROXY），")
            log("  然后去掉 --no-proxy 重跑；若无代理环境，本审计无法给出可信结果。")
            return 2

    started = time.monotonic()
    results: list[Result] = []
    done = 0
    total = len(filtered)
    lock = threading.Lock()
    host_sems: dict[str, threading.Semaphore] = {}
    host_lock = threading.Lock()
    host_next: dict[str, float] = {}
    gate_lock = threading.Lock()
    partial_path = out_dir / ("partial_images.json" if args.images else "partial_sources.json")

    def wait_host_slot(host: str) -> None:
        if args.min_interval <= 0:
            return
        with gate_lock:
            now = time.monotonic()
            nxt = host_next.get(host, 0.0)
            wait = max(0.0, nxt - now)
            host_next[host] = max(now, nxt) + args.min_interval
        if wait > 0:
            time.sleep(wait)

    def get_host_sem(host: str) -> threading.Semaphore:
        with host_lock:
            sem = host_sems.get(host)
            if sem is None:
                sem = threading.Semaphore(max(1, args.per_host))
                host_sems[host] = sem
            return sem

    def work(t: Target) -> Result:
        host = urllib.parse.urlparse(t.url).netloc
        with get_host_sem(host):
            wait_host_slot(host)
            return check_url(t.url, timeout=args.timeout, proxy=proxy, retries=args.retries)

    def write_partial() -> None:
        try:
            partial_path.write_text(json.dumps(
                [{"url": r.url, "category": r.category, "status": r.status,
                  "error": r.error} for r in results],
                ensure_ascii=False), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as pool:
        futures = {pool.submit(work, t): t for t in filtered}
        for fut in as_completed(futures):
            try:
                res = fut.result()
            except Exception as exc:  # noqa: BLE001
                t = futures[fut]
                res = Result(url=t.url, category="connection",
                             error=f"{type(exc).__name__}: {exc}")
            results.append(res)
            with lock:
                done += 1
                if done % 100 == 0 or done == total:
                    cats = Counter(r.category for r in results)
                    elapsed = time.monotonic() - started
                    rate = done / elapsed if elapsed else 0
                    eta = (total - done) / rate if rate else 0
                    detail = "，".join(
                        f"{CATEGORY_LABELS[c].split(' ')[0]} {n}"
                        for c, n in cats.most_common() if c != "ok")
                    log(f"  [{done}/{total}] 可达 {cats.get('ok', 0)}，"
                        f"死链 {done - cats.get('ok', 0)}（{detail or '无'}），"
                        f"已用 {elapsed:.0f}s，预计剩余 {eta:.0f}s")
                if done % 500 == 0:
                    write_partial()

    elapsed = time.monotonic() - started
    results.sort(key=lambda r: target_map[r.url].index)
    try:
        partial_path.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass
    summary = summarize(results, target_map, province_names)

    full_run = (not args.limit and not hosts and not prefixes)
    datav = None
    if not args.images:
        log("DataV S0 边界专项统计……")
        datav = datav_special(places, results, target_map, full_run,
                              timeout=args.timeout, proxy=proxy)

    now = datetime.now().astimezone()
    suffix = "images" if args.images else "sources"
    json_name = f"report_{suffix}.json" if not args.images else "report_images.json"
    md_name = "report_images.md" if args.images else "report.md"
    meta = {
        "generated_at": now.isoformat(timespec="seconds"),
        "repo": str(root),
        "mode": suffix,
        "mode_label": mode_label,
        "record_label": record_label,
        "places": len(places),
        "records": total_records,
        "records_checked": sum(t.refs for t in filtered),
        "unique_before_limit": unique_before_limit,
        "checked": len(results),
        "proxy": proxy,
        "concurrency": args.concurrency,
        "per_host": args.per_host,
        "min_interval": args.min_interval,
        "numeric_adcode": args.numeric_adcode,
        "timeout": args.timeout,
        "retries": args.retries,
        "host": args.host,
        "prefix": args.prefix,
        "limit": args.limit,
        "threshold": args.threshold,
        "elapsed_seconds": round(elapsed, 1),
        "json_name": json_name,
        "note": "死链率 = (唯一 URL - 可达 URL) / 已探测唯一 URL；401/403/429 计入总死链率，"
                "同时单列“硬死链率”供参考。",
    }
    report = {
        "meta": meta,
        "summary": {k: v for k, v in summary.items() if k != "dead_links"},
        "by_host": summary["by_host"],
        "by_prefix": summary["by_prefix"],
        "dead_links": summary["dead_links"],
    }
    if datav is not None:
        report["datav_special"] = datav

    json_path = out_dir / json_name
    md_path = out_dir / md_name
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_markdown(md_path, meta, summary, summary["dead_links"],
                   "来源链接" if not args.images else "图片 origin", datav)
    csv_path = out_dir / ("dead_links_images.csv" if args.images else "dead_links.csv")
    write_csv(csv_path, summary["dead_links"])

    s = summary
    log("")
    log("===== 审计结果 =====")
    log(f"唯一 URL：{s['checked']}（筛选前 {unique_before_limit}）")
    log(f"可达：{s['ok']}；死链：{s['dead']}；死链率：{s['dead_rate'] * 100:.2f}%；"
        f"硬死链率：{s['hard_dead_rate'] * 100:.2f}%")
    for cat, count in s["categories"].items():
        if cat != "ok":
            log(f"  {CATEGORY_LABELS.get(cat, cat)}：{count}")
    if datav is not None:
        log(f"DataV：{datav['datav_source_records']} 条记录 / {datav['datav_unique_urls']} 个唯一 URL；"
            f"叶子引用自己 _full.json：{datav['leaf_cites_own']} 条")
    log(f"报告：{md_path}")
    log(f"      {json_path}")

    # 全失败且都是连接类错误：视为网络/代理问题，而不是 100% 死链
    if s["checked"] and s["ok"] == 0:
        conn = sum(s["categories"].get(c, 0) for c in ("timeout", "dns", "tls", "connection"))
        if conn >= s["checked"] * 0.9:
            log("")
            log("[网络不可达] 所有 URL 均因超时/连接/DNS/TLS 失败，疑似代理未启动或网络不通。")
            log(f"  请确认本地代理可用（默认 {DEFAULT_PROXY}），或检查 --proxy / HTTPS_PROXY。")
            return 2

    if args.limit:
        log("提示：--limit 为试跑模式，不因死链率返回 1。")
        return 0
    if s["dead_rate"] > args.threshold:
        log(f"死链率 {s['dead_rate'] * 100:.2f}% 超过阈值 {args.threshold * 100:.0f}%，退出码 1。")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log("\n已中断。")
        sys.exit(130)
    except Exception:  # noqa: BLE001 — 顶层兜底：打印可读错误，不把栈甩给用户
        log("[错误] 审计脚本异常终止：")
        traceback.print_exc()
        sys.exit(2)
