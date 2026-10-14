"""fetch_images.py — 下载条目中的实物图到本地 assets/img/，并回写站内路径。

用法：
    uv run python fetch_images.py --all              # 处理所有条目
    uv run python fetch_images.py --adcode 410100    # 只处理某条目
    uv run python fetch_images.py --prefix 14        # 只处理某前缀（省级批量）
    uv run python fetch_images.py --all --dry-run    # 只报告，不下载

只处理 images[].src 为 http(s) 外链的条目；下载后：
  - 存为 assets/img/{adcode}-{n}.{ext}
  - 把 images[].src 改写为站内相对路径 assets/img/...
  - 记录原始外链到 images[].origin
失败不影响其他条目。
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
IMG = ROOT / "assets" / "img"

UA = {"User-Agent": "huanyu-tuzhi/1.0 (https://github.com/yidoer; local gazetteer project) "
                    "python-urllib/3"}
# Wikimedia's robot policy throttles rapid downloads; pace requests.
PACE_SECONDS = 4.0
EXT_BY_MIME = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
               "image/gif": ".gif", "image/svg+xml": ".svg"}

# 维基共享资源原图往往数 MB；改抓 960px 缩略图，控制仓库体积（与既有实物图一致）。
WIKI_FILE_RE = re.compile(
    r"^https://upload\.wikimedia\.org/wikipedia/commons/(?:thumb/)?([0-9a-f])/([0-9a-f]{2})/([^/?]+)")
THUMB_WIDTH = 960


def to_thumb(url: str, width: int = THUMB_WIDTH) -> str:
    """把共享资源原图 URL 改写为指定宽度的缩略图 URL；非共享资源或已是缩略图则原样返回。"""
    if "/thumb/" in url:
        return url
    m = WIKI_FILE_RE.match(url.split("?")[0])
    if not m:
        return url
    a, b, name = m.groups()
    if name.lower().endswith(".svg"):
        return url
    return f"https://upload.wikimedia.org/wikipedia/commons/thumb/{a}/{b}/{name}/{width}px-{name}"


def download(url: str, dest_base: Path) -> str | None:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        data = r.read()
        ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip()
    if not ctype.startswith("image/"):
        return None
    ext = EXT_BY_MIME.get(ctype)
    if not ext:
        ext = Path(re.sub(r"[?#].*$", "", url)).suffix or ".jpg"
    dest = dest_base.with_suffix(ext)
    dest.write_bytes(data)
    return dest.name


def process(path: Path, dry: bool) -> int:
    o = json.loads(path.read_text(encoding="utf-8"))
    imgs = o.get("images") or []
    changed = 0
    for i, im in enumerate(imgs, 1):
        src = im.get("src", "")
        if not re.match(r"^https?://", src):
            continue
        if dry:
            print(f"  [{o.get('adcode')}] 将下载 {src}")
            continue
        # already localized: skip re-download
        if not re.match(r"^https?://", src):
            continue
        name = None
        dl = to_thumb(src)
        for attempt in range(4):
            try:
                name = download(dl, IMG / f"{o.get('adcode')}-{i}")
                break
            except Exception as e:
                msg = str(e)
                if "429" in msg and attempt < 3:
                    wait = PACE_SECONDS * (attempt + 2)
                    print(f"  … [{o.get('adcode')}] 限流，{wait:.0f}s 后重试")
                    time.sleep(wait)
                    continue
                print(f"  ✗ [{o.get('adcode')}] {e}")
                break
        if name:
            im["origin"] = src
            im["src"] = f"assets/img/{name}"
            changed += 1
            print(f"  ✓ [{o.get('adcode')}] {name}")
        time.sleep(PACE_SECONDS)
    if changed and not dry:
        path.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changed


def main() -> int:
    ap = argparse.ArgumentParser(description="下载实物图到本地")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--adcode")
    ap.add_argument("--prefix",
                    help="只处理 adcode 以此开头的条目（如 14=山西、37=山东），"
                         "与 --all 互不干扰")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    IMG.mkdir(parents=True, exist_ok=True)
    if args.adcode:
        files = [PLACES / f"{args.adcode}.json"]
    elif args.prefix:
        files = sorted(PLACES.glob(f"{args.prefix}*.json"))
    else:
        files = sorted(PLACES.glob("*.json"))

    total = sum(process(f, args.dry_run) for f in files if f.exists())
    print(f"\n完成：{total} 张图片{'（预览）' if args.dry_run else '已本地化'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
