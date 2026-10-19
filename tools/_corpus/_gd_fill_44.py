"""_gd_fill_44.py — 补广东(44)的 climate / customs / summary / layout。

写进 content_44*.py 的 CONTENT 字典（引擎语义是**整字段替换**），再跑
build_province_city.py 44 重建。不直接改 data/places/44*.json。

数据来源与规则：
  1. 本县/市维基语料里**自己写了**气候数值的（如 441223 广宁县「1月均温12.5℃」、
     440113 番禺区「年均降水量1646.9毫米」）→ 直接落库，不带「市域值」标记。
  2. 县级条目本身没有独立气候数值时，用**父市**条目的维基气候数据，键值**逐条**
     标注「（<父市>市域值）」，不冒充本县实测——与山东/安徽同市下位区县既有写法一致
     （370102 历下区、370112 历城区）。刻意保持父市原有的键名（气候类型 / 气温 /
     降水 / …），不重排成河南的 年平均气温 / 年降水量，以免把父市的几个数值
     拆错键（广州市气候同时给了 21.7～23.1℃ 与 极端最高 39.1℃ 两种口径）。
  3. 只补**空**的字段；已有内容一律不动。
  4. customs 只用语料正文明确写到的方言/民俗/饮食/称号，查不到就留空。

用法：
    uv run --project ../.. python -I _gd_fill_44.py            # 写入字典
    uv run --project ../.. python -I _gd_fill_44.py --dry      # 只看改哪些
"""
from __future__ import annotations

import ast
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

# --------------------------------------------------------------------------
# climate
# --------------------------------------------------------------------------
# 本县语料自带数值的，直接写（不带标记）
OWN: dict[str, dict] = {
    # 语料「气候」节：1月均溫12.5℃，7月均溫28.5℃，年降水量1,734毫米。
    "441223": {
        "一月均温": "12.5℃",
        "七月均温": "28.5℃",
        "年降水量": "1,734 毫米",
    },
    # 语料「气候」节：一月份均温11.3℃，七月份均溫28℃，年均降水量1,785毫米。
    "441224": {
        "一月均温": "11.3℃",
        "七月均温": "28℃",
        "年降水量": "1,785 毫米",
    },
    # 语料正文：番禺属南亚热带海洋性季风气候，年均降水量1646.9毫米，
    # 年均温22.2℃，「无气象意义上之冬季」，年平均日照时数1807.6小时。
    "440113": {
        "气候类型": "南亚热带海洋性季风气候",
        "年平均气温": "22.2℃",
        "年降水量": "1,646.9 毫米",
        "年日照时数": "1,807.6 小时",
        "四季特征": "热量充足、降水丰沛，水热同期；按气象标准无真正意义上的冬季（本区语料原文）",
    },
}

# 父市维基气候数据 → 下位区县（键原样保留，后缀注明市域值）
CITY_CLIMATE: dict[str, dict] = {
    "440100": {
        "气候类型": "海洋性亚热带季风气候，北回归线从北部穿过，温暖多雨、光热充足、夏季长、霜期短",
        "气温": "全年平均气温 21.7～23.1℃，历史极端最低 0.0℃（1957 年、1999 年），极端最高 39.1℃（2004 年）",
        "降水": "市区年平均降雨量约 1,923 毫米，最多 2,637.8 毫米（2016 年），最少 1,239.5 毫米（1990 年）",
        "湿度": "平均相对湿度 77%",
        "季节特征": "3 月多回南天，4 至 6 月为雨季多暴雨，7 至 9 月高温炎热多台风，10、11 月晴朗干燥，12 至 2 月为阴凉冬季",
    },
    "440200": {
        "气候类型": "亚热带湿润型季风气候（副热带季风气候），温暖潮湿",
        "气温": "年平均气温 20℃ 左右，1 月平均 10℃ 左右，7 月平均 30℃",
        "降水": "年降雨量 1,400–1,900 毫米，春夏雨量大、秋冬雨量小",
        "无霜期": "平均 310 天，仅北部山地有降雪",
    },
    "440300": {
        "气候类型": "亚热带季风气候，长夏短冬，年均温约23.0℃",
        "气温": "最冷月（1月）平均15.7℃，最热月（7月）平均29.0℃；极端最高38.7℃（1980年7月10日），极端最低0.2℃（1957年2月11日）",
        "降水": "年均降水量约1,930毫米，约86%集中于4—9月汛期",
        "台风": "每年7—9月为台风多发季，年均受影响台风约4至5个，市区遭正面袭击约两年一次",
    },
    "440400": {
        "气候类型": "南亚热带季风气候，只分夏季和冬季两季：每年11月至次年3月为冬季，多西北风；4月至10月为夏季，多东南风。4-9月降水最集中，4-6月雨水来自西南季风、多暴雨，7-9月多来自台风。年均气温22.4摄氏度，年均降水量2,090毫米。",
    },
    "440500": {
        "气候类型": "南亚热带季风气候；1月平均气温13.8℃，7月平均气温28.3℃，年平均气温21.5℃；年均降水量1,631.4毫米",
    },
    "440700": {
        "气候类型": "地处华南亚热带，属海洋性南亚热带季风气候，温暖多雨，四季常春。年均降水2,000毫米，年均气温21.8℃，日照平均在1,700小时以上，无霜期在360天以上，终年无雪；夏季会有台风和暴雨，冬天最低约5℃，夏天最高约38℃。",
    },
    "440800": {
        "气候类型": "大部属热带季风气候，北部属亚热带季风气候，雨季主要集中于5到9月，冬季平均高温约19-20度、低温约14度，夏季平均高温约32-34度、低温约26度",
    },
    "440900": {
        "气候类型": "地处热带和亚热带过渡地带，属亚热带季风气候，年平均气温22.3-23度，年降雨量1500-1800毫米，基本无霜；旱涝风寒灾害性天气较多，主要为热带气旋、暴雨、低温阴雨等",
    },
    "441200": {
        "气候类型": "亚热带季风气候",
    },
    "441300": {
        "气候类型": "亚热带季风气候，北回归线横贯全市，阳光充足、雨量充沛",
        "年平均气温": "19.5℃-22.2℃，最热月7月平均28.3℃，最冷月1月平均13.0℃",
        "年平均降水量": "1,700-2,000 毫米，雨量主要集中在4月和9月",
        "年平均日照时数": "2,023 小时",
    },
    "441400": {
        "气候类型": "亚热带季风气候，是南亚热带和中亚热带气候区的过渡地带；夏日长、冬日短，全年气温高、光照充足、雨水丰盈且集中",
    },
    "441500": {
        "气候类型": "亚热带季风气候，地处北回归线以南；年平均气温22.2℃左右，年平均降雨量约1,900毫米，夏季高温多雨，冬季温和少雨；是广东省三大暴雨中心之一，热带气旋影响频繁，霜冻罕见",
    },
    "441600": {
        "气候类型": "亚热带季风气候",
        "年平均气温": "约21℃（2007年年平均气温21.0℃）",
        "年平均降水量": "约1,742 毫米（2007年）",
        "年平均日照时数": "1,733.9 小时（2007年）",
    },
    "441700": {
        "气候类型": "亚热带季风气候，年平均气温22.5度，年均降水量2,442.7毫米",
    },
    "441800": {
        "气候类型": "中、南亚热带湿润季风气候",
        "气温": "年平均气温 22.0℃",
        "降水": "年降水量 2,069.2 毫米",
    },
    "445100": {
        "气候类型": "亚热带海洋性季风气候，紧靠北回归线；年平均气温21.4℃，日照1,986.1小时，雨量1,685.8毫米；冬无严寒，夏无酷暑",
    },
    "445200": {
        "气候类型": "亚热带季风性湿润气候，北回归线从北部穿过；日照充足，雨量充沛，终年无雪少霜，年平均气温21.4℃，平均降水量1723毫米；夏秋间常受强热带风暴袭击",
    },
    "445300": {
        "气候类型": "副热带（亚热带）季风气候",
        "气温": "年平均气温 22.1℃，因地势偏高，全年大部份气温一般比附近城市为低",
        "降水": "年降水量 1,546.5 毫米",
    },
}

# --------------------------------------------------------------------------
# customs —— 只用语料正文明确写到的内容
# --------------------------------------------------------------------------
# 注：广东各条目的 customs 已由其它 lane 大量写入，本表只保留语料确有、而且
# 当前 content 字典仍为空的条目。查过语料但**没有**民俗内容的（441223 广宁县只有
# 产业与竹资源、441704 阳东区只有五金刀剪产业、445302 云城区只有位置与交通、
# 445303 云安区只有特产名录）一律不写——那些是产业/物产，不是风土人情。
CUSTOMS: dict[str, str] = {
    # 下列三条是语料里确有「物产传统 / 地域称号 / 侨乡」这类风土内容的条目。
    # 与山西/浙江/江苏同市下位区县的既有写法一致（330111 富阳区、320114 雨花台区
    # 都把「特产…」写在 customs 里）。其余 7 条（440304 福田区、440804 坡头区、
    # 440811 麻章区、441203 鼎湖区、441721 阳西县、445302 云城区、445303 云安区）
    # 语料里只有行政区划、人口与交通，没有可核的风土内容，且 infobox 的方言字段为空
    # ——留空，不硬凑。
    # 441223 广宁县：语料「自然資源」节
    "441223": "广宁素有「竹子之乡」美誉，竹林面积 108 万亩，年产竹子 25 万吨；林木分用材竹（青皮竹、箭竹、茶杆竹）、食用竹（文笋、甜笋）与观赏竹（吊丝竹、扁竹、佛肚竹），竹器工艺是当地传统手工业之一。地方特产有广宁竹、广绿玉石、清桂茶。",
    # 441284 四会市：语料「特产」「华侨」节
    "441284": "四会种植柑橘已有四百多年历史，所产柑橘曾被列为贡品，2001 年被国家林业局评为「中国柑橘之乡」，四会砂糖橘被评为中国名优果品、仁稔与银稔（人面果）为本地传统果品。四会虽不出产玉石，却凭云集的各地玉器技师成为广东最大的玉器加工与集散中心。四会也是侨乡：截至 1993 年，祖籍四会的华侨有十四万多人，港澳台人士约四万五千人。",
    # 441203 鼎湖区：语料正文
    "441203": "鼎湖区素有「鱼米之乡」美誉，历朝贡品文庆鲤闻名于世；区名得自鼎湖山，鼎湖山是中国第一个国家级自然保护区，肇庆星湖旅游景区（国家 5A 级）鼎湖山片区位于区内。",
}

# --------------------------------------------------------------------------
# summary —— 441223 / 441224 现为空，按语料正文补
# --------------------------------------------------------------------------
SUMMARY: dict[str, str] = {
    "441223": "广宁县是广东省肇庆市下辖的县，位于肇庆市中西部，与清远市接壤，面积 2,455 平方公里，2020 年常住人口 40.81 万。县人民政府驻南街街道。县境属绥江中游谷地，绥江自西北向东南流经，形成两边高、中间低的斜凹地形；竹林面积 108 万亩，在全国有「竹子之乡」美誉。",
    "441224": "怀集县是广东省肇庆市下辖的县，位于肇庆市北部、绥江上游，处于粤西隆起带，面积 3,573 平方公里，2020 年常住人口 80.51 万。县人民政府驻怀城镇。西、中南部为盆地与低丘高丘区，东部及北部为山地区；怀集自置县以来县名一直沿用不变。",
}

# --------------------------------------------------------------------------
# layout —— 441704 阳东区现为空；父母市（阳江）有地势，区自身语料只有产业与建置
# --------------------------------------------------------------------------
LAYOUT: dict[str, str] = {
    "441704": "阳东区位于阳江市东部，区人民政府驻东城镇，下辖 11 个镇，面积 1,830 平方公里。东平镇一带临海，有海岸线；沈海高速、国道 228、国道 234、国道 325 过境，深湛铁路设阳东站。",
}


def _mark(v, city: str):
    """给父市气候的每个值加「（<市>市域值）」。"""
    if isinstance(v, str):
        return f"{v}" if v.endswith("。）") else f"{v}（{city}市域值）"
    return v


def targets() -> dict[str, dict]:
    """算出每个 adcode 要写入的 {字段: 值}（只含当前为空且我们确有来源的）。

    判空看的是 **content 字典**而不是 data/places/*.json：与其它 lane 并行时，
    字典才是引擎的真实输入；JSON 里已有的内容也可能正是别的 lane 刚写进字典的，
    拿 JSON 判空会重复追加同一个键（字典里出现两个同名键，引擎只认最后一个）。
    """
    city_name = {}
    for ad in CITY_CLIMATE:
        city_name[ad] = json.loads(
            (PLACES / f"{ad}.json").read_text(encoding="utf-8"))["name"]

    # 先按文件把各 CONTENT 字典的已有键读出来
    have: dict[str, set[str]] = {}
    for p in sorted(HERE.glob("content_44*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        node = find_dict_node(tree)
        if node is None:
            continue
        for k, v in zip(node.keys, node.values):
            if not isinstance(k, ast.Constant) or not isinstance(v, ast.Dict):
                continue
            have[str(k.value)] = {
                kk.value for kk in v.keys if isinstance(kk, ast.Constant)}

    out: dict[str, dict] = {}
    for f in sorted(PLACES.glob("44*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        ad = o["adcode"]
        h = have.get(ad, set())
        want: dict = {}
        if "summary" not in h and SUMMARY.get(ad):
            want["summary"] = SUMMARY[ad]
        if "climate" not in h:
            if ad in OWN:
                want["climate"] = OWN[ad]
            else:
                p = o.get("parent", "")
                if p in CITY_CLIMATE and ad != p:
                    cn = city_name[p]
                    want["climate"] = {
                        k: _mark(v, cn) for k, v in CITY_CLIMATE[p].items()}
        if "customs" not in h and CUSTOMS.get(ad):
            want["customs"] = CUSTOMS[ad]
        if "layout" not in h and LAYOUT.get(ad):
            want["layout"] = LAYOUT[ad]
        if want:
            out[ad] = want
    return out


def find_dict_node(tree: ast.Module) -> ast.Dict | None:
    for n in ast.walk(tree):
        if (isinstance(n, ast.Assign) and n.targets
                and getattr(n.targets[0], "id", "") == "CONTENT"
                and isinstance(n.value, ast.Dict)):
            return n.value
    return None


def patch_file(path: pathlib.Path, want: dict[str, dict], dry: bool) -> int:
    """在 CONTENT 字典里补齐/新建字段（整字段替换语义）。

    已存在的键：只**追加**缺失的字段（值用 python 字面量写出），不覆盖已写好的值。
    不存在的键：在 CONTENT 末尾整条插入。
    """
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    node = find_dict_node(tree)
    if node is None:
        return 0
    lines = src.split("\n")
    # 收集本文件已有的 adcode
    existing = {}
    for k, v in zip(node.keys, node.values):
        if isinstance(k, ast.Constant):
            existing[str(k.value)] = (k, v)

    n = 0
    inserts: list[tuple[int, str]] = []   # (行号, 文本)
    for ad, fields in sorted(want.items()):
        if ad in existing:
            _, vnode = existing[ad]
            if not isinstance(vnode, ast.Dict):
                continue
            have = {kk.value for kk in vnode.keys if isinstance(kk, ast.Constant)}
            todo = {k: v for k, v in fields.items() if k not in have}
            if not todo:
                continue
            # 插在该条目的收尾 `},` 之前
            end = vnode.end_lineno - 1          # 0-based，最后一行是 `}`
            text = "".join(
                f"        {json.dumps(k, ensure_ascii=False)}: "
                f"{json.dumps(v, ensure_ascii=False)},\n"
                for k, v in todo.items())
            inserts.append((end, text))
            n += len(todo)
        else:
            body = "".join(
                f"        {json.dumps(k, ensure_ascii=False)}: "
                f"{json.dumps(v, ensure_ascii=False)},\n"
                for k, v in fields.items())
            # 在 CONTENT 字典收尾行之前插入整条
            end = node.end_lineno - 1
            inserts.append((end, f'    "{ad}": {{\n{body}    }},\n'))
            n += len(fields)
    if dry or not inserts:
        return n
    # 从后往前插，行号才不会错位
    for ln, text in sorted(inserts, reverse=True):
        lines.insert(ln, text)
    path.write_text("\n".join(lines), encoding="utf-8")
    return n


def main() -> int:
    dry = "--dry" in sys.argv
    want = targets()
    print(f"目标条目 {len(want)}")
    # 按 content 文件名分发：文件名为 content_{adcode 前 4 位}*.py
    by_file: dict[pathlib.Path, dict] = {}
    for ad, f in want.items():
        # 找到真正装着该 adcode 的文件；否则用前 4 位同名文件
        cands = sorted(HERE.glob(f"content_{ad[:4]}*.py"))
        holder = None
        for c in cands:
            t = c.read_text(encoding="utf-8")
            if f'"{ad}"' in t:
                holder = c
                break
        if holder is None:
            holder = HERE / f"content_{ad[:4]}.py"
        by_file.setdefault(holder, {})[ad] = f
    total = 0
    for path, fields in sorted(by_file.items()):
        k = patch_file(path, fields, dry)
        total += k
        print(f"  {'[dry] ' if dry else ''}{path.name}: {len(fields)} 条 / {k} 字段")
    print(f"合计 {total} 个字段")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
