# -*- coding: utf-8 -*-
"""_x_37gap_gen.py — 为山东审计的 10 条缺口条目生成 content_37XX.py。

原则：
  * 已落库的字段原样搬进字典（父代理重建时字典即来源，漏搬等于抹掉）；
  * 只新增语料确有依据的字段（逐条在本文件注释里标出语料出处）；
  * 语料没有的一律不写（people/foods/customs 多数如此）。

用法：uv run --project .. python -I _x_37gap_gen.py [--dry]
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
PLACES = HERE.parents[1] / "data" / "places"

FIELDS = ["alias", "summary", "stats", "climate", "admin", "history",
          "timeline", "layout", "customs", "people", "foods"]

# adcode -> 追加/覆盖的字段（全部有语料依据，出处见注释）
ADD = {
    # 语料 370103_市中区.txt「==自然条件==」：地势南高北低、坡差较大，
    # 南有群山、北依平原，最高处海拔高程450.5米，最低处海拔高程30米，
    # 水力资源以地下水源为主；首段：南部有兴隆山、桃花山、大寨山，东部有
    # 佛峪沟、青铜山，北部有登州泉、望水泉、东高泉、杜康泉、双桃泉、
    # 西密脂泉、石湾泉等七大名泉。
    "370103": {
        "layout": "市中区位于济南市区中部，是济南市中心城区。地势南高北低、坡差较大，"
                  "南有群山、北依平原，最高处海拔 450.5 米、最低处 30 米；南部有兴隆山、"
                  "桃花山、大寨山，东部有佛峪沟、青铜山，北部有登州泉、望水泉、东高泉、"
                  "杜康泉、双桃泉、西密脂泉、石湾泉等七大名泉。水力资源以地下水源为主。",
    },
    # 语料 370502_东营区.txt infobox：post code 257029、phone code 546。
    "370502": {
        "stats_add": {"邮政编码": "257029", "电话区号": "546"},
    },
    # 语料 370703_寒亭区.txt infobox：post code 261100、phone code 536、carlicense 鲁G。
    "370703": {
        "stats_add": {"邮政编码": "261100", "电话区号": "536", "车牌代码": "鲁G"},
    },
    # 语料 370682_莱阳市.txt「== 历史行政区划 =="：=== 古代 === 莱夷地/莱国/齐国/
    # 齐郡/胶东国与东莱郡/长广郡与济南郡/东莱与长广郡/东莱郡/莱州/登州府；
    # === 清灭亡后至今 === 中华民国山东省莱阳 → 南海专区、莱阳专区、烟台专区 →
    # 山东省烟台市莱阳市。（「学校与科技」段的办学纪年属教育史，不入历史变迁轴。）
    "370682": {
        "timeline_add": [
            {"period": "先秦", "event": "古时为莱夷地，商朝、西周、春秋时为莱国，战国属齐国。"},
            {"period": "秦汉", "event": "秦属齐郡；汉为胶东国与东莱郡。"},
            {"period": "晋南北朝", "event": "晋为长广郡与济南郡；南北朝为东莱与长广郡。"},
            {"period": "隋", "event": "为东莱郡。"},
            {"period": "唐宋元", "event": "置莱州。"},
            {"period": "明清", "event": "为登州府。"},
            {"period": "民国", "event": "属山东省莱阳。"},
            {"period": "中华人民共和国", "event": "先后属南海专区、莱阳专区、烟台专区，"
                                                 "今为山东省烟台市莱阳市。"},
        ],
    },
    # 语料 370831_泗水县.txt「== 历史文化 ==」：商为卞明国，周秦为鲁卞邑，
    # 汉置卞县，隋改泗水县；孔子出生在尼山（今曲阜南28里），当时属泗水。
    "370831": {
        "timeline_add": [
            {"period": "商", "event": "为卞明国。"},
            {"period": "周", "event": "为鲁卞邑（语料作「周秦为鲁卞邑」）。"},
            {"period": "春秋", "event": "孔子出生在尼山（今曲阜南 28 里），当时属泗水，"
                                       "故泗水有「圣源」之称。"},
            {"period": "汉", "event": "置卞县。"},
            {"period": "隋", "event": "改泗水县。"},
        ],
    },
    # 语料 371324_兰陵县.txt「==歷史==」
    "371324": {
        "timeline_add": [
            {"period": "前261年", "event": "楚国占领兰陵，始置兰陵县（位于今兰陵镇）。"},
            {"period": "汉", "event": "为东海郡襄贲县、兰陵县辖境。"},
            {"period": "291年", "event": "兰陵郡从东海郡中析置。"},
            {"period": "隋", "event": "废兰陵郡，分属临沂县、兰陵县。"},
            {"period": "元", "event": "兰陵县取消，分属益都路峄州和沂州临沂县。"},
            {"period": "明清", "event": "分属沂州府兰山县、费县、郯城县。"},
            {"period": "1947年3月", "event": "为纪念 1933 年 7 月中国共产党领导的「苍山暴动」，"
                                            "中共鲁南区委决定在卞庄设立苍山县。"},
            {"period": "1953年7月", "event": "撤销兰陵县，其地并入苍山县与峄县，隶属临沂地区。"},
            {"period": "2013年12月27日", "event": "国务院批准苍山县更名兰陵县；2014 年 1 月 8 日"
                                                 "民政部同意并批复，21 日举行揭牌仪式。"},
        ],
    },
    # 语料 371521_阳谷县.txt「==歷史==」
    "371521": {
        "timeline_add": [
            {"period": "春秋", "event": "为齐国邑。"},
            {"period": "前657年", "event": "鲁僖公三年，齐侯、宋公、江人、黄人会于阳谷，谋伐楚，即此。"},
            {"period": "汉", "event": "为须昌县地。"},
            {"period": "隋开皇十六年", "event": "析置阳谷县，取县界故阳谷亭为名。"},
            {"period": "宋太平兴国四年", "event": "以河水冲破县城，移于今治。"},
            {"period": "明清", "event": "皆属兖州府。"},
            {"period": "1947年", "event": "为纪念抗日战争中牺牲的中共烈士徐翼，以阳谷县东部和"
                                         "东阿县西部析置徐翼县。"},
            {"period": "1949年", "event": "徐翼县并入阳谷县。"},
        ],
    },
}

# adcode -> 目标文件名
TARGETS = {
    "370103": "content_370100.py",
    "370402": "content_370400.py",
    "370502": "content_370500.py",
    "370682": "content_370600.py",
    "370703": "content_370700.py",
    "370831": "content_370800.py",
    "370902": "content_370900.py",
    "371312": "content_371300.py",
    "371324": "content_371300.py",
    "371521": "content_371500.py",
}

HEADER = {
    "content_370100.py": "# content_370100.py — 济南市及下辖区（370103 市中区语料重抓后补全）；\n"
                         "# 从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3701*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_370400.py": "# content_370400.py — 枣庄市及下辖区（370402 市中区语料重抓后复核）；\n"
                         "# 从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3704*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_370500.py": "# content_370500.py — 东营市及下辖区县；从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3705*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_370600.py": "# content_370600.py — 烟台市及下辖县市；从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3706*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_370700.py": "# content_370700.py — 潍坊市及下辖区县市；从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3707*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_370800.py": "# content_370800.py — 济宁市及下辖区县市；从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3708*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_370900.py": "# content_370900.py — 泰安市及下辖区县市（370902 泰山区语料重抓后复核）；\n"
                         "# 从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3709*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_371300.py": "# content_371300.py — 临沂市及下辖区县（371312 河东区、371324 兰陵县）；\n"
                         "# 从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3713*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
    "content_371500.py": "# content_371500.py — 聊城市及下辖区县市（371521 阳谷县）；\n"
                         "# 从维基语料提炼；引擎 build_province_city.py 消费\n"
                         "# 语料：tools/_corpus/_corpus/wiki_cn/3715*.txt（繁体为主，保持原文表述，引擎做繁简归一）",
}


def entry_for(ad: str) -> dict:
    d = json.loads((PLACES / f"{ad}.json").read_text(encoding="utf-8"))
    add = ADD.get(ad, {})
    out: dict = {}
    for k in FIELDS:
        v = d.get(k)
        if v in ("", None, [], {}):
            continue
        out[k] = v
    # stats 合并新键（原键在前，新键在后，去重）
    for k, v in add.get("stats_add", {}).items():
        out.setdefault("stats", {})[k] = v
    # timeline 追加（原有项保留其自带 source；新项由引擎补本条目 URL）
    if add.get("timeline_add"):
        out["timeline"] = list(out.get("timeline") or []) + add["timeline_add"]
    out.update({k: v for k, v in add.items()
                if k not in ("stats_add", "timeline_add")})
    return out


def main() -> int:
    dry = "--dry" in sys.argv
    by_file: dict[str, dict] = {}
    for ad, fn in TARGETS.items():
        by_file.setdefault(fn, {})[ad] = entry_for(ad)
    for fn in sorted(by_file):
        body = json.dumps(by_file[fn], ensure_ascii=False, indent=4)
        text = HEADER[fn] + "\n\nCONTENT = " + body + "\n"
        p = HERE / fn
        if dry:
            print(f"--- {fn}: {sorted(by_file[fn])} ({len(text)} bytes)")
            continue
        p.write_text(text, encoding="utf-8")
        print(f"wrote {fn}: {sorted(by_file[fn])} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
