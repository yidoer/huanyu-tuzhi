"""xianyu_check.py — 上架前的一致性检查。

为什么需要：宣传文案里的数字（条目数、非遗数、图片数）与许可措辞都容易过期，
而这些错误在二手平台上直接变成「货不对板」。这个脚本把能机检的部分拦下来。

检查三类：
  1. **数字**：文案里出现的条目/市/县/图/名胜/非遗/来源数，必须与数据现算一致。
  2. **违禁措辞**：与 CC BY-SA 4.0 冲突的说法（独家、买断、禁止转售……），
     以及把草稿说成「已核实」的说法。
  3. **素材新鲜度**：宣发图必须比最新的数据文件新，否则是旧图配新数据。

用法：
    uv run python xianyu_check.py
    uv run python xianyu_check.py --copy docs/闲鱼发布材料.md
退出码非 0 表示有问题。
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 与 make_promo.stats() 同源的现算逻辑，但这里独立实现，
# 避免「两个地方一起写错」被互相掩盖。
def actual() -> dict:
    idx = json.loads((ROOT / "data" / "index.json").read_text(encoding="utf-8"))
    places = idx.get("places") or []
    n = {"places": len(places)}
    for lv, key in (("province", "provinces"), ("city", "cities"), ("county", "counties")):
        n[key] = sum(1 for p in places if p.get("level") == lv)
    tot = {"images": 0, "sights": 0, "heritage": 0, "sources": 0}
    for f in glob.glob(str(ROOT / "data" / "places" / "*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        for k in tot:
            tot[k] += len(d.get(k) or [])
    n.update(tot)
    return n


# 与 CC BY-SA 4.0 冲突：这些说法承诺了卖家无权承诺的东西。
FORBIDDEN = [
    (r"独家(授权|版权|源码|数据)?", "「独家」与 CC BY-SA 允许任意再分发冲突"),
    (r"买断", "「买断」意味着排他，CC BY-SA 不允许这样承诺"),
    (r"禁止(转售|转卖|二次销售)", "CC BY-SA 明确允许商业再分发，不能这样限制买家"),
    (r"版权(转让|归你|归买方)", "版权不随之转让；买家只获得许可"),
    (r"已核实", "条目状态是草稿，不能声称已核实"),
    (r"(权威|官方)(认证|背书)", "没有官方认证，不能这样写"),
]

# 文案里可能出现的数字表述 → 对应的真实字段
NUM_PATTERNS = [
    (r"([\d,]{3,})\s*个条目", "places"),
    (r"([\d,]{3,})\s*个?地级市", "cities"),
    (r"([\d,]{3,})\s*个?区县", "counties"),
    (r"([\d,]{3,})\s*个?省级", "provinces"),
    (r"([\d,]{3,})\s*张(?:实物)?图", "images"),
    (r"([\d,]{3,})\s*处名胜", "sights"),
    (r"([\d,]{3,})\s*项非遗", "heritage"),
    (r"([\d,]{3,})\s*条来源", "sources"),
]


def fmt(n: int) -> str:
    return f"{n:,}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--copy", default="docs/闲鱼发布材料.md")
    ap.add_argument("--promo", default="tmp/shots/promo")
    args = ap.parse_args()

    act = actual()
    problems: list[str] = []
    print("现算数据：", json.dumps(act, ensure_ascii=False))

    # 1) 数字
    # 允许绝对路径与相对仓库根的路径；从 tools/ 里跑时不必写 ../
    copy_path = Path(args.copy)
    if not copy_path.is_absolute():
        copy_path = ROOT / args.copy
    if not copy_path.exists():
        problems.append(f"找不到文案文件 {args.copy}")
        text = ""
    else:
        text = copy_path.read_text(encoding="utf-8")
        for pat, key in NUM_PATTERNS:
            for m in re.finditer(pat, text):
                raw = m.group(1).replace(",", "")
                try:
                    got = int(raw)
                except ValueError:
                    continue
                want = act[key]
                # 「3300 条条目」这类取整是允许的：差在 1% 以内且是整百
                rounded = got % 100 == 0 and abs(got - want) < max(50, want * 0.01)
                # 反例说明里会引用错误写法（如「不要写成 3300 个区县」），
                # 那不是商品文案，跳过——与 FORBIDDEN 的否定语境豁免同一规则。
                para = text[max(0, m.start() - 120):m.end() + 120]
                instructional = re.search(r"(不要|不能|禁止|实数|实际)", para)
                if got != want and not rounded and not instructional:
                    problems.append(
                        f"数字不符：文案写「{m.group(0)}」= {fmt(got)}，实际 {key} = {fmt(want)}")

    # 2) 措辞
    for pat, why in FORBIDDEN:
        for m in re.finditer(pat, text):
            line = text[:m.start()].count("\n") + 1
            # 允许出现在「不要写 X」这类说明里：只看**同一行**的否定语境。
            # 早期用前后各 200 字的窗口，结果说明段的「不要用旧图」把下一行
            # 真正的「禁止转售」也豁免掉了——窗口一宽，豁免就退化成漏检。
            line_text = text.splitlines()[line - 1]
            # 否定词可以出现在行内任何位置（「文案里不要写『独家』……」），
            # 不限于行首，所以这里用 search 而不是 match。
            if re.search(r"(不要|不能|禁止写|违禁|冲突|应当避免|不适合)", line_text):
                continue
            problems.append(f"第 {line} 行出现「{m.group(0)}」：{why}")

    # 3) 素材新鲜度
    promo = ROOT / args.promo
    if promo.is_dir():
        latest_data = max(
            (p.stat().st_mtime for p in (ROOT / "data" / "places").glob("*.json")),
            default=0,
        )
        for img in sorted(promo.glob("*.png")):
            if img.stat().st_mtime < latest_data:
                problems.append(
                    f"{img.name} 比最新条目数据旧，可能是旧图配新数据，请重跑 make_promo.py")
    else:
        problems.append(f"找不到宣发图目录 {args.promo}，先跑 make_promo.py")

    if problems:
        print(f"\n✗ {len(problems)} 个问题：", file=sys.stderr)
        for p in dict.fromkeys(problems):
            print("  - " + p, file=sys.stderr)
        return 1
    print("✓ 数字、措辞、素材新鲜度全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
