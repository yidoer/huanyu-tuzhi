"""optimize_images.py — 压缩条目实物图，减少纯静态站的首屏与仓库体积。

为什么需要：站点 1898 张实物图合计约 480 MB，多数是维基共享资源的 JPG/PNG
原图，单张可达 2.4 MB（PNG）或 1.8 MB（JPG）。图片既不懒加载到响应式尺寸，
也不做格式压缩，首屏与带宽都被拖累。地垫底图已经是 WebP，实物图应一致。

本脚本分四个独立子命令，各做一件事，互不耦合：

  report    只读扫描，估算「JPG/PNG 转 WebP 能省多少」，打印榜首与合计。
  convert   把目标条目的本地 JPG/PNG 转成 WebP；只有 WebP 确实更小才替换，
            并回写该条目 images[].src 为 .webp（原外链保留在 images[].origin）。
  prune     删除 assets/img/ 下已不被任何条目 images[].src 引用的 JPG/PNG。
            属破坏性操作，必须显式 --yes；默认只列出会删什么。
  check     校验每个 images[].src 指向的本地文件确实存在；缺一个就退出码 1。

用法：
  uv run --project tools --extra images python optimize_images.py --report --limit 15
  uv run --project tools --extra images python optimize_images.py --convert --prefix 14
  uv run --project tools --extra images python optimize_images.py --convert --adcode 410300
  uv run --project tools --extra images python optimize_images.py --prune --yes
  uv run --project tools python optimize_images.py --check      # 不需要 pillow

设计原则：
  - 只处理本地 JPG/PNG；SVG/GIF/WebP 原样跳过。
  - 只有 WebP 比原图小才替换（宁可不转，也不让体积反涨）。
  - 不改动图像授权字段；credit/license/source 保持原样，只是换文件格式。
  - 转换是可增量、可断点续跑的：按 --prefix / --adcode 分批执行即可。
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
IMG = ROOT / "assets" / "img"

DEFAULT_QUALITY = 82


def iter_places(args):
    """按 --prefix / --adcode / --all 筛选条目 JSON 文件。"""
    files = sorted(PLACES.glob("*.json"))
    if args.adcode:
        files = [PLACES / f"{args.adcode}.json"]
    elif args.prefix:
        files = [f for f in files if f.name.startswith(args.prefix)]
    return files


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def local_image_paths(place):
    """返回该条目 images[].src 中指向 assets/img/ 的本地图片路径（只含 jpg/png）。"""
    out = []
    for im in place.get("images", []):
        src = im.get("src", "")
        if not src.startswith("assets/img/"):
            continue
        p = ROOT / src
        if p.suffix.lower() in (".jpg", ".jpeg", ".png"):
            out.append(p)
    return out


def webp_bytes(path: Path, quality: int):
    """把一张图编码为 WebP，返回字节；失败返回 None（原样保留，不硬转）。"""
    from PIL import Image

    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            buf = io.BytesIO()
            im.save(buf, format="WEBP", quality=quality, method=6)
            return buf.getvalue()
    except Exception as e:  # 坏文件/非位图：跳过而不是让整批失败
        print(f"  skip {path.relative_to(ROOT)}: {e}", file=sys.stderr)
        return None


def cmd_report(args):
    from PIL import Image  # noqa: F401  # 仅报告也需 PIL 才能估算 WebP 大小

    rows = []
    for f in iter_places(args):
        place = load(f)
        for p in local_image_paths(place):
            if not p.exists():
                continue
            orig = p.stat().st_size
            wb = webp_bytes(p, args.quality)
            if wb is None or len(wb) >= orig:
                continue
            rows.append((orig - len(wb), orig, len(wb), p))

    rows.sort(reverse=True)
    if args.limit:
        rows = rows[: args.limit]
    total_saved = sum(r[0] for r in rows)
    total_orig = sum(r[1] for r in rows)
    print(f"可压缩图片 {len(rows)} 张：原 {total_orig/1e6:.1f} MB -> WebP "
          f"{sum(r[2] for r in rows)/1e6:.1f} MB，预计省 {total_saved/1e6:.1f} MB")
    for saved, orig, new, p in rows:
        print(f"  -{saved/1024:7.0f} KB  {orig/1024:7.0f} -> {new/1024:6.0f} KB  "
              f"{p.relative_to(ROOT)}")


def cmd_convert(args):
    changed_files = 0
    changed_entries = 0
    for f in iter_places(args):
        place = load(f)
        dirty = False
        for im in place.get("images", []):
            src = im.get("src", "")
            if not src.startswith("assets/img/"):
                continue
            p = ROOT / src
            if p.suffix.lower() not in (".jpg", ".jpeg", ".png") or not p.exists():
                continue
            wb = webp_bytes(p, args.quality)
            if wb is None or len(wb) >= p.stat().st_size:
                continue
            webp = p.with_suffix(".webp")
            webp.write_bytes(wb)
            # 注意：origin 字段按 fetch_images.py 的约定只存「原始外链」，不是本地
            # 路径。这里绝不能把本地 .jpg 写进 origin——那样 --prune 删掉原图后，
            # origin 会变成死链。原图尚未删除时已足够回滚，故不在此改动 origin。
            im["src"] = src[: -len(p.suffix)] + ".webp"
            dirty = True
            changed_files += 1
        if dirty:
            f.write_text(json.dumps(place, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
            changed_entries += 1
    print(f"转换 {changed_files} 张图，改写 {changed_entries} 个条目。"
          f"（未删原图，确认无误后跑 --prune 回收空间）")


def cmd_prune(args):
    referenced = set()
    for f in PLACES.glob("*.json"):
        place = load(f)
        for im in place.get("images", []):
            src = im.get("src", "")
            if src.startswith("assets/img/"):
                referenced.add((ROOT / src).name)
    candidates = [p for p in sorted(IMG.glob("*"))
                  if p.suffix.lower() in (".jpg", ".jpeg", ".png")
                  and p.name not in referenced]
    print(f"可删原图 {len(candidates)} 张（已不再被条目引用）：")
    for p in candidates:
        print(f"  {p.relative_to(ROOT)}  {p.stat().st_size/1024:.0f} KB")
    if not candidates:
        return
    if args.yes:
        for p in candidates:
            p.unlink()
        print("已删除。")
    else:
        print("（未删除，加 --yes 才执行）")


def cmd_check(args):
    missing = 0
    checked = 0
    for f in PLACES.glob("*.json"):
        place = load(f)
        for im in place.get("images", []):
            src = im.get("src", "")
            if not src.startswith("assets/img/"):
                continue
            checked += 1
            if not (ROOT / src).exists():
                missing += 1
                print(f"  ✗ {f.name}: 缺 {src}", file=sys.stderr)
    print(f"检查 {checked} 个站内图片引用，缺 {missing} 个。")
    if missing:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser(description="压缩条目实物图（WebP）并回写 images[].src")
    ap.add_argument("--report", action="store_true", help="只读扫描，估算压缩收益")
    ap.add_argument("--convert", action="store_true", help="转 WebP 并回写更小的图片")
    ap.add_argument("--prune", action="store_true", help="删除不再被引用的原图")
    ap.add_argument("--check", action="store_true", help="校验图片引用无死链")
    ap.add_argument("--prefix", help="只处理某省前缀的条目（如 14）")
    ap.add_argument("--adcode", help="只处理某个条目（如 410300）")
    ap.add_argument("--limit", type=int, help="报告只列前 N 张")
    ap.add_argument("--quality", type=int, default=DEFAULT_QUALITY, help="WebP 质量，默认 82")
    ap.add_argument("--yes", action="store_true", help="prune 时确认删除")
    args = ap.parse_args()

    modes = [args.report, args.convert, args.prune, args.check]
    if sum(modes) != 1:
        ap.error("必须且只能指定 --report / --convert / --prune / --check 之一")
    if args.report:
        cmd_report(args)
    elif args.convert:
        cmd_convert(args)
    elif args.prune:
        cmd_prune(args)
    else:
        cmd_check(args)


if __name__ == "__main__":
    main()
