"""make_promo.py — 把站点真实截图排成宣发图。

只做排版：裁切、加标题条、留白。**不修改截图内容**——宣发图上的界面必须
和读者打开站点看到的一样，否则就是虚假宣传。

所有数字都从站点数据现算（条目数、图片数、来源数），不写死。

用法（有 pillow 即可，推荐 uv）：
    uv run --no-project --with pillow python tools/make_promo.py
产物：tmp/shots/promo/*.png
"""
from __future__ import annotations

import json
import glob
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "tmp" / "shots"
OUT = SHOTS / "promo"
OUT.mkdir(parents=True, exist_ok=True)

FONT_DIR = Path(r"C:/Windows/Fonts")
W, H = 1200, 1600          # 闲鱼主图偏竖版：浏览时占屏大，文字更易读
MARGIN = 60

INK = (34, 38, 32)
INK_DIM = (104, 110, 96)
PAPER = (247, 244, 236)
ACCENT = (146, 86, 54)
RULE = (214, 206, 191)


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (name, "msyh.ttc", "simhei.ttf"):
        p = FONT_DIR / candidate
        if p.exists():
            try:
                return ImageFont.truetype(str(p), size)
            except OSError:
                continue
    return ImageFont.load_default()


def stats() -> dict:
    idx = json.loads((ROOT / "data" / "index.json").read_text(encoding="utf-8"))
    places = idx.get("places") or []
    imgs = sights = sources = heritage = 0
    for f in glob.glob(str(ROOT / "data" / "places" / "*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        imgs += len(d.get("images") or [])
        sights += len(d.get("sights") or [])
        sources += len(d.get("sources") or [])
        heritage += len(d.get("heritage") or [])
    return {
        "places": len(places),
        "counties": sum(1 for p in places if p.get("level") == "county"),
        "cities": sum(1 for p in places if p.get("level") == "city"),
        "provinces": sum(1 for p in places if p.get("level") == "province"),
        "images": imgs,
        "sights": sights,
        "sources": sources,
        "heritage": heritage,
    }


def wrap(draw: ImageDraw.ImageDraw, text: str, f, max_w: int) -> list[str]:
    """按像素宽度折行（中文没有空格，不能按 word 折）。"""
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=f) <= max_w:
            cur += ch
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def base_canvas(draw_title: str, subtitle: str, st: dict) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    canvas = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, 0, W, 6], fill=ACCENT)

    f_brand = font("msyhbd.ttc", 30)
    f_sub = font("msyh.ttc", 22)
    d.text((MARGIN, 46), "寰宇图志", font=f_brand, fill=INK)
    d.text((MARGIN + d.textlength("寰宇图志", font=f_brand) + 18, 56),
           "一部可浏览的地理图志", font=f_sub, fill=INK_DIM)

    f_h1 = font("msyhbd.ttc", 46)
    y = 120
    for line in wrap(d, draw_title, f_h1, W - 2 * MARGIN):
        d.text((MARGIN, y), line, font=f_h1, fill=INK)
        y += 60

    f_sub2 = font("msyh.ttc", 25)
    y += 6
    for line in wrap(d, subtitle, f_sub2, W - 2 * MARGIN):
        d.text((MARGIN, y), line, font=f_sub2, fill=INK_DIM)
        y += 38
    return canvas, d, y


def paste_shot(canvas: Image.Image, shot: str, top: int, max_h: int | None = None,
               bottom_limit: int | None = None, fit: str = "crop") -> int:
    """把截图贴到画布上，返回底边 y。

    截图是 16:10 横图，画布是 3:4 竖图。只做等比缩放的话，要么下方大片留白，
    要么缩得太小看不清字。所以默认先按目标框裁切（去掉左右或上下多余的边），
    再缩放——裁切只删画面，不改变任何界面内容。

    bottom_limit：图片底边不许越过的 y，用它反推可用高度。
    """
    img = Image.open(SHOTS / shot).convert("RGB")
    avail_w = W - 2 * MARGIN
    avail_h = (bottom_limit - top) if bottom_limit else (max_h or img.height)
    if max_h:
        avail_h = min(avail_h, max_h)

    target_ratio = avail_w / avail_h
    src_ratio = img.width / img.height
    if fit == "crop":
        if src_ratio > target_ratio:
            # 源图更宽：裁掉左右
            new_w = int(img.height * target_ratio)
            x0 = (img.width - new_w) // 2
            img = img.crop((x0, 0, x0 + new_w, img.height))
        else:
            # 源图更高：裁掉上下（保留顶部，界面主体通常在顶部）
            new_h = int(img.width / target_ratio)
            img = img.crop((0, 0, img.width, new_h))

    new = img.resize((avail_w, avail_h), Image.LANCZOS)
    x = (W - new.width) // 2
    canvas.paste(new, (x, top))
    ImageDraw.Draw(canvas).rectangle(
        [x - 1, top - 1, x + new.width, top + new.height], outline=RULE, width=2)
    return top + new.height


def footer(canvas: Image.Image, st: dict) -> None:
    d = ImageDraw.Draw(canvas)
    y = H - 96
    d.line([MARGIN, y - 24, W - MARGIN, y - 24], fill=RULE, width=2)
    f = font("msyh.ttc", 23)
    left = f"{st['places']:,} 个条目 · {st['images']:,} 张实物图 · {st['sights']:,} 处名胜 · {st['sources']:,} 条来源"
    d.text((MARGIN, y), left, font=f, fill=INK)
    f2 = font("msyh.ttc", 19)
    d.text((MARGIN, y + 40), "代码 MIT · 文字与数据 CC BY-SA 4.0 · 图片各自保留原许可",
           font=f2, fill=INK_DIM)


def card_cover(st: dict) -> None:
    canvas, d, y = base_canvas(
        "从世界地图，一路钻到县城",
        "滚动滚轮缩放、点击下钻。每处地方一条条目：概况、气候、历史、名胜、风土、名人、非遗、饮食。",
        st)
    paste_shot(canvas, "01-world.png", y + 20, bottom_limit=H - 130)
    footer(canvas, st)
    canvas.save(OUT / "01-cover.png")


def card_depth(st: dict) -> None:
    canvas, d, y = base_canvas(
        "每一处名胜都标了保护级别",
        "全国重点文物保护单位、世界文化遗产分级标注，条目末尾附逐条来源链接。",
        st)
    paste_shot(canvas, "04b-sights.png", y + 20, bottom_limit=H - 130)
    footer(canvas, st)
    canvas.save(OUT / "02-sights.png")


def card_sources(st: dict) -> None:
    canvas, d, y = base_canvas(
        "查不到可靠来源的字段，宁可留空",
        "条文与数据来自公开可查的官方名录与百科，逐条记录出处；不编造、不凭印象补全。",
        st)
    paste_shot(canvas, "04c-sources.png", y + 20, bottom_limit=H - 130)
    footer(canvas, st)
    canvas.save(OUT / "03-sources.png")


def card_coverage(st: dict) -> None:
    canvas, d, y = base_canvas(
        f"{st['provinces']} 个省级行政区已建条目",
        f"下钻到 {st['cities']} 个地级市、{st['counties']} 个区县。河南、山东、安徽、广东等省内容最深。",
        st)
    paste_shot(canvas, "02-henan-map.png", y + 20, bottom_limit=H - 130)
    footer(canvas, st)
    canvas.save(OUT / "04-coverage.png")


def card_mobile(st: dict) -> None:
    canvas, d, y = base_canvas(
        "手机上也能看",
        "同一套页面自适应，通勤路上翻一个县的历史。",
        st)
    img = Image.open(SHOTS / "08-mobile.png").convert("RGB")
    # 竖屏截图很高，取上半部分并留出圆角边框
    crop_h = int(img.height * 0.82)
    img = img.crop((0, 0, img.width, crop_h))
    target_h = 960
    scale = target_h / img.height
    new = img.resize((int(img.width * scale), target_h), Image.LANCZOS)
    x = (W - new.width) // 2
    canvas.paste(new, (x, y + 20))
    ImageDraw.Draw(canvas).rectangle([x - 2, y + 18, x + new.width, y + 20 + target_h],
                                     outline=RULE, width=3)
    footer(canvas, st)
    canvas.save(OUT / "05-mobile.png")


def card_what(st: dict) -> None:
    """纯文字说明卡：买家最先想知道「我买到的是什么」。"""
    canvas = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(canvas)
    d.rectangle([0, 0, W, 6], fill=ACCENT)
    y = 90
    d.text((MARGIN, y), "你买到的是什么", font=font("msyhbd.ttc", 54), fill=INK)
    y += 110

    items = [
        ("一份可直接部署的静态网站", "HTML + JS + JSON，无后端、无数据库，传到任意静态托管即可运行。"),
        ("完整内容数据", f"{st['places']:,} 个条目的结构化 JSON，字段定义见附带的数据规范文档。"),
        ("地图数据", "世界、分省、地级市边界，以及地势底图，均已本地化，不依赖外部 CDN。"),
        ("溯源记录", f"每条内容带来源链接，共 {st['sources']:,} 条；图片均为自由许可，附许可说明。"),
        ("部署与维护文档", "含一键部署脚本、数据校验脚本、浏览器回归测试脚本。"),
        ("明确的许可", "代码 MIT；文字与数据 CC BY-SA 4.0，可商用，需署名并相同方式共享。"),
        ("可二次开发", "数据结构与渲染分离，加一个地区的条目只需新增一个 JSON 文件。"),
    ]
    f_h = font("msyhbd.ttc", 30)
    f_b = font("msyh.ttc", 25)
    for head, body in items:
        d.ellipse([MARGIN, y + 10, MARGIN + 12, y + 22], fill=ACCENT)
        d.text((MARGIN + 32, y), head, font=f_h, fill=INK)
        y += 44
        for line in wrap(d, body, f_b, W - 2 * MARGIN - 32):
            d.text((MARGIN + 32, y), line, font=f_b, fill=INK_DIM)
            y += 36
        y += 34

    footer(canvas, st)
    canvas.save(OUT / "00-what-you-get.png")


def main() -> None:
    st = stats()
    print("统计：", st)
    card_what(st)
    card_cover(st)
    card_depth(st)
    card_sources(st)
    card_coverage(st)
    card_mobile(st)
    for p in sorted(OUT.glob("*.png")):
        im = Image.open(p)
        print(f"  ✓ {p.name}  {im.width}x{im.height}  {p.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
