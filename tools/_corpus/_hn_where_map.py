"""_hn_where_map.py — 河南国保名录 where 列 → 条目 adcode 的机械映射表。

名录（维基《河南省境内的全国重点文物保护单位列表》）的「所在」列有三种写法，
不能直接当条目名用，本表把它们逐条对到 data/places 里真实存在的 adcode：

  1. 旧县名：第 1-7 批用当时县名，撤县设区后条目名已变（偃师市→偃师区 …）；
  2. 市名+区名：第 8 批写成「开封市龙亭区」这类完整串；
  3. 多地合写：一处文保跨两地，如「范县、清丰县」「洛阳市、孟津县」；
  4. 「跨省区市」：大运河这类跨省线性遗产，落省级桶 {prefix}0000。

映射一律以仓库内 data/places/41*.json 的真实条目为准（脚本启动时会断言
目标 adcode 确实存在），不凭记忆写 adcode。
"""
from __future__ import annotations

# 旧县名 / 旧县级市名 → 现行条目名
STALE = {
    "偃师市": "偃师区",
    "淮阳县": "淮阳区",
    "许昌县": "建安区",
    "陕县": "陕州区",
    "孟津县": "孟津区",
}

# 市名+区名 合写 → 只取区名（与 data/places 的条目名一致）
CITY_PREFIXED = {
    "鹤壁市淇滨区": "淇滨区",
    "周口市淮阳区": "淮阳区",
    "开封市龙亭区": "龙亭区",
    "安阳市安阳县": "安阳县",
    "商丘市睢阳区": "睢阳区",
    "郑州市二七区": "二七区",
    "三门峡市陕州区": "陕州区",
    "洛阳市洛龙区": "洛龙区",
    "许昌市魏都区": "魏都区",
    "开封市祥符区": "祥符区",
    "开封市禹王台区": "禹王台区",
    "郑州市中原区": "中原区",
}

# 多地合写 → 多个条目名（一处文保同时落两地，两边都写，不挑一个）
MULTI = {
    "洛阳市、孟津县": ["洛阳市", "孟津区"],
    "开封市、尉氏县": ["开封市", "尉氏县"],
    "范县、清丰县": ["范县", "清丰县"],
}

# 跨省遗产 → 省级桶（对应条目 adcode 见 PROVINCIAL_BUCKET）
SPAN_PROVINCES = "跨省区市"


def resolve(where: str, names: set[str], province_bucket: str) -> list[str]:
    """把一个 where 值解析成条目名列表；解析不出则抛错（绝不静默丢弃）。"""
    w = (where or "").strip()
    if w in names:
        return [w]
    if w in STALE:
        return [check(STALE[w], names, where)]
    if w in CITY_PREFIXED:
        return [check(CITY_PREFIXED[w], names, where)]
    if w in MULTI:
        return [check(n, names, where) for n in MULTI[w]]
    if w == SPAN_PROVINCES:
        return [province_bucket]
    raise KeyError(f"未映射的 where 值：{where!r}（请先在 _hn_where_map.py 登记）")


def check(name: str, names: set[str], where: str) -> str:
    if name not in names:
        raise KeyError(f"where={where!r} 映射到 {name!r}，但仓库里没有该条目")
    return name
