"""pick_images_lane.py — 从候选池按「地名必须真的相符」规则挑选图片并落库。

复盘 _index/image_candidates_*.json 的实测：候选池是**原始检索结果**，不是可用图。
文本检索（用条目 sight 名去搜 Commons）会带回大量跨省误配，例如
    陵水黎族自治县 469028 的候选里出现 白云山伍仙桥门岗（广州）、
    祁头山玉器（江苏）、福州洪山桥 —— 一个都不在陵水。
海南 57 张候选里这类噪声占相当比例，故必须过规则，不能整池落库。

规则（宁可无图，不可错图）：
  1. 授权必须自由（CC0/PD/CC BY/CC BY-SA），来源是 pool 里已过滤的，复核一次；
  2. 文件名或描述里必须出现**该行政区划名或其上级市名**（去掉「市/区/县/自治县」等
     后缀后取 2 字以上词干），否则丢弃——这是唯一能挡住跨省误配的有效判据；
  3. 标题含地图/旗徽/图表/文档类一律丢弃（pool 已滤，此处再滤一次以防池子来源变动）；
  4. 每个条目最多取 3 张，按宽高比接近 4:3 与页名含该地名优先排序。

落库前**必须**先下载并确认可解码，避免写入一个 404 或损坏的图。
下载到 assets/img/，命名沿用既有条目约定 {adcode}-{n}.jpg。

用法：
    uv run --project .. python -I pick_images_lane.py --dry-run 46
    uv run --project .. python -I pick_images_lane.py 46 36
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
IMGDIR = ROOT / "assets" / "img"
INDEX = HERE / "_index"
sys.path.insert(0, str(ROOT / "tools"))
import commons_candidates as cc  # noqa: E402

# 去后缀取词干，用于判断文件名是否提到该地
SUFFIX = re.compile(
    r"(特别行政区|自治县|自治州|自治区|地区|盟|省|市|区|县|林区|新区)$")
REJECT = re.compile(
    r"\b(ISS|Earth|map|flag|logo|coat of arms|locator|diagram|chart|"
    r"seal|emblem|banknote|stamp)\b", re.I)
# 卫星/航拍影像与地图类不是「实物图」，即使标题里带了地名也要拒绝。
# 实例：File:Yuban Ancient Salt Road in 1970 by CORONA satellite.jpg
# 因描述提到「平陆」而被选中，但它是一张 1970 年的侦察卫星照片。
REJECT_SAT = re.compile(r"\b(CORONA|satellite|satellite imagery|aerial photo|"
                        r"NASA|Landsat|Sentinel|SPOT|imagery)\b", re.I)
# 页顶横幅、地铁/火车站站台与出口：拍的不是「该地」本身。
# 实例：File:Tieling banner.jpg（铁岭市条目页的横幅）、
# File:Exit A of Shuangta Station（沈阳地铁双塔站出口，与朝阳双塔区同名）、
# File:Huaining Railway Station（怀宁县，车站建筑本身不是该县的代表景物）。
REJECT_META = re.compile(r"\b(banner|panorama banner|wordmark|"
                         r"railway station|metro station|"
                         r"exit [a-d] of|platform \d+ of)\b", re.I)
# 只挡**明确在别处**的馆藏照：标题里带「国家博物馆」「故宫博物院藏品」等
# 国家级馆名，而本条目不是该馆所在地——文物出土于本地、现藏于北京，拍的是展柜。
# 实例：武安市 130481、安乡县 430721 命中 National Museum of China。
# 不挡本地的馆：合肥市有安徽省博物馆陈列大楼、北关区有中国文字博物馆（安阳）、
# 万柏林区有中国煤炭博物馆——这些馆**就在该地**，拍建筑是对的。
REJECT_MUSEUM = re.compile(
    r"(National Museum of China|故宫博物院的?藏品|现藏(中国)?国家博物馆)", re.I)
# 平面图/示意图/分布图：不是照片。
REJECT_SCHEMA = re.compile(r"(平面图|示意图|分布图|line ?drawing|"
                           r"schematic|diagram|plan of|map of)", re.I)
REJECT_EXT = re.compile(r"\.(pdf|djvu|svg|tif|tiff|ogv|webm|gif)$", re.I)
# 平面图/示意图/线图：即使扩展名不是 svg，也常常是 .png 的图示而非照片。
REJECT_SCHEMA = re.compile(r"(平面图|示意图|分布图|图示|line ?drawing|"
                           r"schematic|diagram|plan of|map of)", re.I)
REJECT_EXT = re.compile(r"\.(pdf|djvu|svg|tif|tiff|ogv|webm|gif)$", re.I)
FREE = re.compile(r"^(CC0|CC[- ]BY|Public domain|GFDL|PD)", re.I)


# Commons 文件名多用罗马字（File:Dongpo Academy, Danzhou …），只比中文会漏掉
# 大量正确图（儋州 460400 的东坡书院因此被误杀）。故给常见地名补一份罗马字表；
# 不在表内的地名仍只比中文，宁可少取也不错取。
PINYIN = {
    "儋州": "Danzhou", "文昌": "Wenchang", "陵水": "Lingshui", "琼海": "Qionghai",
    "万宁": "Wanning", "东方": "Dongfang", "五指山": "Wuzhishan", "三沙": "Sansha",
    "龙华": "Longhua", "琼山": "Qiongshan", "秀英": "Xiuying", "美兰": "Meilan",
    "朔城": "Shuocheng", "高平": "Gaoping", "大同": "Datong", "平城": "Pingcheng",
    "云冈": "Yungang", "晋城": "Jincheng", "运城": "Yuncheng", "临汾": "Linfen",
    "阳泉": "Yangquan", "长治": "Changzhi", "晋中": "Jinzhong", "忻州": "Xinzhou",
    "吕梁": "Lvliang", "太原": "Taiyuan", "石家庄": "Shijiazhuang",
    "南昌": "Nanchang", "景德镇": "Jingdezhen", "九江": "Jiujiang",
    "长沙": "Changsha", "岳阳": "Yueyang", "衡阳": "Hengyang", "湘潭": "Xiangtan",
    "成都": "Chengdu", "西安": "Xian", "兰州": "Lanzhou", "西宁": "Xining",
    "银川": "Yinchuan", "乌鲁木齐": "Urumqi", "拉萨": "Lhasa", "昆明": "Kunming",
    "贵阳": "Guiyang", "南宁": "Nanning", "桂林": "Guilin", "重庆": "Chongqing",
    "天津": "Tianjin", "上海": "Shanghai", "北京": "Beijing",
    "香港": "Hong Kong", "澳门": "Macau", "台湾": "Taiwan",
}


def stems(name: str) -> list[str]:
    """「陵水黎族自治县」→ ['陵水黎族', '陵水', 'Lingshui']；「朔城区」→ ['朔城', 'Shuocheng']。

    同时给出「去掉末字」的短词干，因为 Commons 文件名常只写简称
    （File:Lingshui …/陵水 …），全名反而匹配不上。只保留 ≥2 字者。
    """
    base = SUFFIX.sub("", name or "")
    out = []
    for cand in (base, re.sub(r"(黎族|苗族|回族|壮族|藏族|蒙古族|土家族|"
                              r"哈萨克|维吾尔|自治)$", "", base)):
        if len(cand) >= 2 and cand not in out:
            out.append(cand)
    if len(base) >= 3:
        out.append(base[:-1])
    # 罗马字：先试整名，再试去民族/后缀的短名
    for cand in (base, out[0] if out else ""):
        py = PINYIN.get(cand)
        if py and py.lower() not in [x.lower() for x in out]:
            out.append(py)
    return [x for x in out if len(x) >= 2]


def mentions(text: str, st: list[str]) -> bool:
    low = text.lower()
    return any(s.lower() in low for s in st)


def score(c: dict, st: list[str]) -> tuple:
    """越小越优：页名直接提到地名 > 描述提到 > 宽高比接近 4:3 > 分辨率高。"""
    title = c.get("title", "")
    desc = c.get("desc", "") or ""
    w, h = c.get("width") or 0, c.get("height") or 0
    ar = (w / h) if h else 0
    return (
        0 if mentions(title, st) else 1,
        0 if mentions(desc, st) else 1,
        abs(ar - 4 / 3),
        -w,
    )


def thumb_url(c: dict, width: int = 1280) -> str:
    """把原图 URL 换成 Commons 的缩略图 URL。

    原图常有 4~10 MB（实测海南 9 张共 57 MB），既有条目的图平均 211 KB，
    直接落原图会让页面重几十倍。

    两个坑：
      - imageinfo 返回的 url 带 `?utm_source=…` 查询串，原样拼接会得到
        `…/Foo.jpg?utm…/1280px-Foo.jpg` 这种畸形 URL（400）。故先剥查询串。
      - Commons 只接受**固定档宽度**（320/640/800/1024/1280/1920/2560），
        其它值一律 400 "Use thumbnail sizes listed on https://w.wiki"。故吸附到档位。
    """
    STD = [320, 640, 800, 1024, 1280, 1920, 2560]
    width = max([w for w in STD if w <= width] or [STD[0]])
    url = (c.get("url") or "").split("?")[0]
    m = re.match(
        r"^(https?://upload\.wikimedia\.org/wikipedia/commons)/([0-9a-f])/([0-9a-f]{2})/(.+)$",
        url)
    if not m:
        return url
    base, d1, d2, fname = m.groups()
    if (c.get("width") or 0) and c["width"] <= width:
        return url                      # 原图本就更窄，别放大
    return f"{base}/thumb/{d1}/{d2}/{fname}/{width}px-{fname}"


def download(url: str, dest: pathlib.Path) -> bool:
    """下载并确认确实是一张可用的位图。

    沿用 tools/fetch_images.py 的判据（Content-Type + 魔数），不引入 Pillow：
    本项目的 venv 里没有 PIL，而「文件非空」并不能说明它能显示——一个
    HTML 错误页也非空。故同时看响应头的 image/* 与文件头魔数。
    """
    MAGIC = (
        b"\xff\xd8\xff",          # JPEG
        b"\x89PNG\r\n\x1a\n",     # PNG
        b"GIF87a", b"GIF89a",     # GIF
        b"RIFF",                  # WebP（RIFF....WEBP）
    )
    try:
        req = urllib.request.Request(url, headers=cc.UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
            ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip()
        if not ctype.startswith("image/"):
            print(f"      跳过 {dest.name}: Content-Type={ctype or '空'}")
            return False
        if len(data) < 5000:
            print(f"      跳过 {dest.name}: 仅 {len(data)} 字节")
            return False
        if not any(data.startswith(m) for m in MAGIC):
            print(f"      跳过 {dest.name}: 文件头不是已知位图格式")
            return False
        if data[:4] == b"RIFF" and data[8:12] != b"WEBP":
            print(f"      跳过 {dest.name}: RIFF 但不是 WebP")
            return False
        dest.write_bytes(data)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"      下载失败 {dest.name}: {type(e).__name__} {str(e)[:60]}")
        return False


# adcode 前缀 → 省级名，用于识别「X省博物馆」是不是本地馆
PROV_OF = {
    "11": "北京", "12": "天津", "13": "河北", "14": "山西", "15": "内蒙古",
    "21": "辽宁", "22": "吉林", "23": "黑龙江", "31": "上海", "32": "江苏",
    "33": "浙江", "34": "安徽", "35": "福建", "36": "江西", "37": "山东",
    "41": "河南", "42": "湖北", "43": "湖南", "44": "广东", "45": "广西",
    "46": "海南", "50": "重庆", "51": "四川", "52": "贵州", "53": "云南",
    "54": "西藏", "61": "陕西", "62": "甘肃", "63": "青海", "64": "宁夏",
    "65": "新疆", "71": "台湾", "81": "香港", "82": "澳门",
}


def load_pool(path: pathlib.Path) -> dict:
    """读候选池，兼容两种形态。

    collect_image_candidates_lane.py 现在写 {_tried: [...], _pool: {...}}，
    以便重跑时跳过「试过但颗粒无收」的条目；更早的小文件是扁平的
    {adcode: {name, candidates}}（山西/江苏等既有省，以及本 lane 前几省）。
    """
    blob = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(blob, dict) and "_pool" in blob:
        return blob["_pool"] or {}
    return blob if isinstance(blob, dict) else {}


def process(prefix: str, dry: bool) -> tuple[int, int]:
    pool_f = INDEX / f"image_candidates_{prefix}.json"
    if not pool_f.exists():
        print(f"== {prefix}: 无候选池，跳过")
        return 0, 0
    pool = load_pool(pool_f)
    picked = skipped = 0
    for ad, v in sorted(pool.items()):
        f = PLACES / f"{ad}.json"
        if not f.exists():
            continue
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("images"):
            continue                      # 已有图不覆盖
        st = stems(o["name"])
        cands = []
        for c in v.get("candidates", []):
            title = c.get("title", "")
            if not FREE.match(c.get("license") or ""):
                continue
            if REJECT.search(title) or REJECT_EXT.search(title):
                continue
            if REJECT_SAT.search(title):
                continue
            if REJECT_META.search(title):
                continue
            if REJECT_MUSEUM.search(title):
                continue
            if REJECT_SCHEMA.search(title):
                continue
            if (c.get("width") or 0) < 800:
                continue
            # 判据：标题**或描述**必须提到本地地名。
            # 不能只看标题：Commons 上大量正确照片是拼音命名、描述写中文，例如
            # 「File:Hongji Bridge 1.jpg」+「弘济桥位于河北邯郸市永年县…」——
            # 只看标题会把永年区唯一正确的弘济桥照片丢掉。
            # 也不能只看描述：描述里常写文物的来历（「…出土于X县，现藏江西省博物馆」），
            # 于是别处的展柜照也会过关。二者其一即可，辅以下面的排除规则。
            if not (mentions(title, st) or mentions(c.get("desc") or "", st)):
                continue
            cands.append(c)
        if not cands:
            continue
        cands.sort(key=lambda c: score(c, st))
        cands = cands[:3]
        picked += 1
        print(f"  {ad} {o['name']}: 取 {len(cands)} 张（候选 {len(v['candidates'])} 张）")
        for i, c in enumerate(cands, 1):
            print(f"      [{c['license']}] {c['title'][:60]}")
        skipped += len(v["candidates"]) - len(cands)
        if dry:
            continue
        imgs = []
        for i, c in enumerate(cands, 1):
            dest = IMGDIR / f"{ad}-{i}.jpg"
            if not download(thumb_url(c), dest):
                continue
            # 字段名以 docs/数据规范.md 与 assets/js/place.js 为准：
            # 渲染读的是 im.src（不是 file），origin 记原图地址便于回溯。
            # 早期写死 file 时图都落盘了却全部显示为空 —— 断言 naturalWidth 才抓到。
            imgs.append({
                "src": f"assets/img/{dest.name}",
                "caption": re.sub(r"^File:", "", c["title"]),
                "credit": c.get("artist") or "",
                "license": c["license"],
                "source": c.get("page") or "",
                "origin": thumb_url(c),
            })
        if imgs:
            o["images"] = imgs
            f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    print(f"== {prefix}: 落图条目 {picked}，因地名不符丢弃候选 {skipped}")
    return picked, skipped


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("provinces", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if not a.provinces:
        raise SystemExit(__doc__)
    IMGDIR.mkdir(parents=True, exist_ok=True)
    tp = ts = 0
    for p in a.provinces:
        p2, s2 = process(p, a.dry_run)
        tp += p2
        ts += s2
    print(f"\n合计落图 {tp} 条，丢弃候选 {ts} 张")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
