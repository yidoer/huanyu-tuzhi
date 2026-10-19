"""check_deployable.py — 站点引用的资源是否都存在、且已入库。

为什么需要这个：本站是纯静态、按文件路径取数据的。少一个文件不会让站点报错，
只会在读者点开那个地方时静默 404——索引说「有这个地方」，页面却打不开。
2026-10 就撞上过：366 张地势 WebP 与 61 个条目 JSON 全躺在工作区里没被跟踪，
按当时的仓库状态部署出去，就是「地势全 404、61 个新条目打不开」。

它检查两件互相独立的事：
  1. **存在**：索引点名的文件真的在磁盘上。CI 里跑这一步 —— 在全新的克隆上，
     这也正是「推上去之后站点上有没有这个文件」。
  2. **已跟踪**：本地跑时，这些文件还必须被 git 跟踪。文件在磁盘上却没入库，
     推送到远端就没有它，而本地一切正常——这是最难自己发现的一类故障。

用法：
    uv run python check_deployable.py
退出码非 0 表示有缺失。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLACES = ROOT / "data" / "places"
TERRAIN = ROOT / "assets" / "terrain"
CITY3D = ROOT / "assets" / "city3d"
INDEX = ROOT / "data" / "index.json"

# 城市立体产物里指文件的字段。grid/buildings/roads/transit 只写文件名，
# 落在 assets/city3d/ 下；texture 写的是仓库相对路径——两者不同，别混。
CITY3D_NAME_FIELDS = ("grid", "buildings", "roads", "transit")


def load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"  ✗ 读不了 {path.relative_to(ROOT)}: {e}", file=sys.stderr)
        return None


def tracked_set() -> set[str] | None:
    """git 跟踪的路径集合（仓库相对、正斜杠）。不在 git 仓库里返回 None。"""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT, capture_output=True, check=True,
        ).stdout
    except Exception:
        return None
    return {p.replace("\\", "/") for p in out.decode("utf-8", "replace").split("\0") if p}


def main() -> int:
    missing: list[str] = []
    untracked: list[str] = []
    checked = 0

    def want(rel: str) -> None:
        """登记一个「站点会去取」的仓库相对路径。"""
        nonlocal checked
        checked += 1
        if not (ROOT / rel).is_file():
            missing.append(rel)

    idx = load(INDEX)
    if idx is None:
        return 1

    # 1) 索引里的每个条目都必须有 data/places/{adcode}.json
    for p in idx.get("places") or []:
        want(f"data/places/{p.get('adcode')}.json")

    # 2) 世界底图（首屏就要用，缺了整站没有第一屏）
    want("geo/world-110m.json")
    want("data/search.json")

    # 2b) 可下钻的省/市：点进去时 store.js 的 childGeo() 会取 geo/{adcode}.json。
    # 判据与 store.js「有子条目指向它就不是末端」一致（它在运行时无法预读索引，
    # 这里直接看索引里的 parent）。台湾省 710000 就是这样被漏掉的——它是 province、
    # 有 22 个县市子条目，但 geo/710000.json 曾经不在版本库里。
    parents = {p.get("parent") for p in idx.get("places") or []}
    drillable_geo = sorted(
        f"geo/{p['adcode']}.json"
        for p in idx.get("places") or []
        if p.get("level") in ("province", "city") and p.get("adcode") in parents
    )
    for rel in drillable_geo:
        want(rel)

    # 2c) 条目里的实物图：images[].src 是仓库相对路径。站点按这个路径直取，
    # 文件没入库就是一个静默的破图——图片体积大，最容易被遗忘在 .gitignore 或
    # 工作区里（本机显示正常，线上 404）。
    image_refs: set[str] = set()
    for p in idx.get("places") or []:
        d = load(PLACES / f"{p.get('adcode')}.json")
        if not d:
            continue
        for im in d.get("images") or []:
            src = im.get("src") if isinstance(im, dict) else None
            if isinstance(src, str) and src:
                image_refs.add(src)
                want(src)

    # 3) 每个地势 meta 点名的图片
    referenced_images = set()
    for meta_path in sorted(TERRAIN.glob("*.meta.json")):
        meta = load(meta_path)
        if not meta:
            continue
        f = meta.get("file")
        if not f:
            print(f"  ! {meta_path.name} 没有 file 字段（fetch_terrain.py 的产物格式变了？）",
                  file=sys.stderr)
            continue
        rel = f"assets/terrain/{f}"
        referenced_images.add(rel)
        want(rel)

    # 4) 城市立体：索引点名的城市 → meta → 各层文件
    c3_idx = load(CITY3D / "index.json")
    if c3_idx:
        for ad in c3_idx.get("adcodes") or []:
            meta_rel = f"assets/city3d/{ad}.meta.json"
            want(meta_rel)
            meta = load(ROOT / meta_rel) if (ROOT / meta_rel).is_file() else None
            if not meta:
                continue
            for field in CITY3D_NAME_FIELDS:
                layer = meta.get(field)
                if isinstance(layer, dict) and layer.get("file"):
                    # 产物里只写文件名，位置固定在 assets/city3d/ 下
                    want(f"assets/city3d/{layer['file']}")
            tex = meta.get("texture")
            if isinstance(tex, str) and tex:
                want(tex)

    # 5) 已跟踪性（只在仓库里查）
    tracked = tracked_set()
    if tracked is None:
        print("  ! 不在 git 仓库里（或 git 不可用），跳过「是否已入库」这一步", file=sys.stderr)
    else:
        candidates = {f"data/places/{p.get('adcode')}.json" for p in idx.get("places") or []}
        candidates |= {"geo/world-110m.json", "data/search.json"}
        candidates |= set(drillable_geo)
        candidates |= image_refs
        candidates |= referenced_images
        if c3_idx:
            for ad in c3_idx.get("adcodes") or []:
                candidates.add(f"assets/city3d/{ad}.meta.json")
        for rel in sorted(candidates):
            if (ROOT / rel).is_file() and rel not in tracked:
                untracked.append(rel)

    # 6) 反向：磁盘上有、但没有 meta 指它的地势图（不致命，是白占体积的孤儿）
    orphans = sorted(
        p.name for p in TERRAIN.glob("*.webp")
        if f"assets/terrain/{p.name}" not in referenced_images
    )

    if orphans:
        print(f"  ! {len(orphans)} 张地势图没有任何 meta 指它（孤儿文件，"
              f"可在 fetch_terrain.py 清理后重建）：{', '.join(orphans[:5])}")

    if missing:
        print(f"✗ {len(missing)} 个被引用的文件不存在：", file=sys.stderr)
        for rel in missing[:20]:
            print("    " + rel, file=sys.stderr)
    if untracked:
        print(f"✗ {len(untracked)} 个文件在磁盘上但没入库（推送后远端不会有它们）：",
              file=sys.stderr)
        for rel in untracked[:20]:
            print("    " + rel, file=sys.stderr)

    if missing or untracked:
        return 1
    print(f"✓ {checked} 个被引用资源全部存在且已入库"
          f"（{len(drillable_geo)} 个下钻边界 · {len(image_refs)} 张实物图 · "
          f"{len(referenced_images)} 张地势图 · "
          f"{len(c3_idx.get('adcodes') or []) if c3_idx else 0} 个城市立体产物）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
