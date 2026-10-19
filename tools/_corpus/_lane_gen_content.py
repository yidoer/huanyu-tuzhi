"""_lane_gen_content.py — 25 省 lane 的**生成层**内容（机械可得、有据可查的部分）。

产出 content_{city4}_gen.py，由 build_province_city.py 按字段合并；
人工层优先，生成层只补人工层空着的字段，故可反复重跑，不会覆盖别人写的字。

两层内容，都严格照来源写：

  1. climate —— 中文维基 {{Weather box}}，来自 `Template:<地名>气候数据`。
     条目正文里只有一句 {{XX气候数据}}，数字全在模板里（这正是 climate 覆盖率
     低的主因）。本条目有自己的模板就用本条目值；没有就退回父市模板，每个数值
     后明标「（<市>域值）」，不冒充本县实测；直辖市与省直辖县级行政区没有地级市
     这一层，退回**省**模板并标「（<省>域值）」。
     极端最高/最低气温只取模板的 record high/low，绝不拿月平均高温冒名。

  2. customs（仅 `--customs`）—— 只写 _index/{prefix}_ich_by_county.json 里该县
     **实际列入**的国家级非遗项目名称、类别与批次，数据源 S1（ihchina）。
     这是「本地确有哪些民俗/技艺获国家级认定」的断言，不是「当地怎么过节」的
     叙述；条目自己的维基正文若写过民俗，人工层会覆盖本字段，生成层自动让位。

用法：
    D:/crawl4ai/.venv/Scripts/python.exe -I _climate_from_template.py 13   # 先取模板
    python -I _lane_gen_content.py 13 [--customs]
    python -I _lane_gen_content.py --all [--customs]
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

# 25 省 lane（台湾 71 与港澳 81/82 无 _index，另论）
LANE = ["11", "12", "13", "15", "21", "22", "23", "31", "36", "43", "45",
        "46", "50", "51", "52", "53", "54", "61", "62", "63", "64", "65"]
# 省下直接是区县、没有地级市层：气候退回省模板时用「<省>域值」
DIRECT_ADMIN = {"11", "12", "31", "50"}


def mark_parent(val: str, tag: str) -> str:
    """给父级域值标注来源，且不与值里已有的括号串成「）（）（」。

    "455.1 毫米（1981—2010）（各月合计）" → "455.1 毫米（临汾市域值；1981—2010）（各月合计）"
    """
    i = val.find("（")
    if i < 0:
        return f"{val}（{tag}）"
    return f"{val[:i]}（{tag}；{val[i + 1:]}"


# 分隔符必须允许「年至」这种**两字**写法（[年至] 只吃一个字，会漏掉绝大多数模板）。
YEAR = re.compile(r"((?:19|20)\d{2})\s*[年至到–—~\-]+\s*((?:19|20)\d{2})")


def clean_period(val: str) -> str:
    """把模板 location 里那段「<地名>气象数据（1971年至2000年）」压成「1971年至2000年」。

    模板的 location 字段整句是 "银川市气象数据（1971年至2000年）"，直接写进条目会
    变成「-7.9℃（银川市气象数据（1971年至2000年））」——地名在条目里已经写明，重复。
    山西的既有写法是「（1981年至2010年）」，这里对齐它。

    只压缩**含年份区间**的括号组；「（各月均温算术平均）」「（各月合计）」这类
    不含年份的后缀原样保留。故意不剥「（石嘴山市的平均气象数据）」之外的信息：
    它同一组里也带年份，会被同一规则压成年份区间。
    """
    out, i, n = [], 0, len(val)
    while i < n:
        if val[i] != "（":
            out.append(val[i])
            i += 1
            continue
        depth, j = 1, i + 1
        while j < n and depth:
            if val[j] == "（":
                depth += 1
            elif val[j] == "）":
                depth -= 1
            j += 1
        inner = val[i + 1:j - 1] if depth == 0 else val[i + 1:]
        m = YEAR.search(inner)
        if m and "各月" not in inner:
            out.append(f"（{m.group(1)}年至{m.group(2)}年）")
        else:
            out.append(val[i:j])
        i = j
    return "".join(out)


def customs_from_ich(ich: dict, ad: str) -> str:
    rows = ich.get(ad) or []
    if not rows:
        return ""
    parts, seen = [], set()
    for r in rows:
        nm = (r.get("name") or "").strip()
        if not nm or nm in seen:
            continue
        seen.add(nm)
        lvl = "扩展项目" if (r.get("cate") or "").strip() == "扩展项目" else "新增项目"
        parts.append(f"{nm}（{r.get('type') or '传统'}，{r.get('batch') or ''}"
                     f"{('，' + r['year']) if r.get('year') else ''}，{lvl}）")
    return ("境内列入国家级非物质文化遗产代表性项目名录的有：" + "、".join(parts)
            + "。以上项目为文化和旅游部公布的国家级名录项目（数据源 ihchina.cn）；"
              "本节只据名录写明项目名称、类别与批次，未据地方志补叙其活动方式。")


def load_engine():
    """载入 build_province_city，用它自己的 cities_of 对齐轮次口径。"""
    spec = importlib.util.spec_from_file_location(
        "_bpc", HERE / "build_province_city.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def make_round_city_of(engine, prefix: str):
    """条目 ad 落在 build_province_city.py 的哪一轮（哪一次 load_content）。

    引擎按 `content_{city[:4]}*.py` 取字典、targets = [city] + 其下区县，
    所以生成层的文件名必须是该轮 city 的前 4 位，才能被那一轮读到。

    轮次口径**直接问引擎的 cities_of**，不自己按 adcode 形状猜：省直辖县级
    行政区（海南 469001 五指山市、新疆 659001 石河子市…）**自成一市轮**，
    猜成 `ad[:4] + "00"` 会得到一个不存在的 469000，文件再也读不到。
    实测 _lane_plan.py 就是这么崩的（KeyError: '469000'）。
    """
    cities = set(engine.cities_of(prefix))

    def f(ad: str) -> str:
        if ad.endswith("0000") or ad in cities:
            return ad
        return ad[:4] + "00"

    return f


def main() -> int:
    do_customs = "--customs" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    todo = LANE if "--all" in sys.argv or not args else args

    engine = load_engine()
    for prefix in todo:
        pp = HERE / f"_climate_prop_{prefix}.json"
        prop = json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {}
        ip = HERE / "_index" / f"{prefix}_ich_by_county.json"
        ich = json.loads(ip.read_text(encoding="utf-8")) if ip.exists() else {}
        places: dict[str, dict] = {}
        for f in sorted(PLACES.glob(f"{prefix}*.json")):
            if len(f.stem) != 6 or not f.stem.isdigit():
                continue
            o = json.loads(f.read_text(encoding="utf-8"))
            places[o["adcode"]] = o
        name_of = {a: o["name"] for a, o in places.items()}

        round_city_of = make_round_city_of(engine, prefix)
        by_city: dict[str, dict] = {}
        n_own = n_parent = n_prov = n_none = 0
        for ad, o in sorted(places.items()):
            ent: dict = {}
            v = prop.get(ad)
            if v:
                gen_cl = {k: clean_period(x) for k, x in v["climate"].items()}
                gen_tmpl = v["template"]
                n_own += 1
            else:
                # 父市模板；直辖市/省直辖县级行政区没有父市，退回省模板
                par = ad[:4] + "00"
                if par in name_of and not par.endswith("0000"):
                    src, srcname, n_parent = prop.get(par), name_of[par], n_parent + 1
                elif ad[:2] in DIRECT_ADMIN and f"{ad[:2]}0000" in name_of:
                    src, srcname, n_prov = (prop.get(f"{ad[:2]}0000"),
                                            name_of[f"{ad[:2]}0000"], n_prov + 1)
                else:
                    src = srcname = None
                if src:
                    tag = srcname + "域值"
                    # 先压年份、再插域值标签：顺序反了会把「域值」两字一起压掉
                    gen_cl = {k: mark_parent(clean_period(val), tag)
                              for k, val in src["climate"].items()}
                    gen_tmpl = src["template"]
                else:
                    gen_cl, gen_tmpl = None, None
                    n_none += 1
            if gen_cl:
                ent["_climate_template"] = gen_tmpl
                ent["climate"] = gen_cl
            if do_customs:
                cu = customs_from_ich(ich, ad)
                if cu:
                    ent["customs"] = cu
            if ent:
                # 按 **city[:4]** 分组，不是按轮 city 本身：输出文件名是
                # f"content_{city[:4]}_gen.py"，而直辖市/省直辖县级行政区每一区
                # **各自成一市轮**（110101、110102…），若按轮 city 分组，16 个区
                # 会算成 16 个键、却全部写到同一个 content_1101_gen.py，
                # **后写的覆盖先写的**——北京/上海/重庆的 15/17 条气候数据就是这样
                # 无声丢掉的（报表里 climate 只有 11%）。引擎读字典是按
                # `content_{city[:4]}*.py` 取文件，所以按 4 位分组正是它要的粒度。
                by_city.setdefault(round_city_of(ad)[:4], {})[ad] = ent

        for city4, items in sorted(by_city.items()):
            L = [f'# content_{city4}_gen.py — 由 _lane_gen_content.py 生成，勿手改',
                 '# climate: 中文维基 {{Weather box}} Template:<地名>气候数据（S2）',
                 '# customs: _index/{p}_ich_by_county.json ← 国家级非遗名录（S1）',
                 'CONTENT = {']
            for ad, v in sorted(items.items()):
                L.append(f'    "{ad}": {{')
                for k, val in v.items():
                    if k == "climate":
                        L.append('        "climate": {')
                        for kk, vv in val.items():
                            L.append(f'            {json.dumps(kk, ensure_ascii=False)}: '
                                     f'{json.dumps(vv, ensure_ascii=False)},')
                        L.append('        },')
                    else:
                        L.append(f'        {json.dumps(k, ensure_ascii=False)}: '
                                 f'{json.dumps(val, ensure_ascii=False)},')
                L.append('    },')
            L.append('}')
            (HERE / f"content_{city4}_gen.py").write_text("\n".join(L) + "\n",
                                                             encoding="utf-8")
        n_cl = sum(1 for it in by_city.values() for v in it.values() if v.get("climate"))
        print(f"{prefix}: {len(places)} 条 → {len(by_city)} 个生成层文件；"
              f"climate {n_cl}（本条目 {n_own} / 父市 {n_parent} / 省 {n_prov} / 无源 {n_none}）"
              + (f"；customs {sum(1 for it in by_city.values() for v in it.values() if v.get('customs'))}"
                 if do_customs else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
