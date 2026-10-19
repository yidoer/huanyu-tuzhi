"""fix_henan_errors.py — 河南审计查出的 4 处事实错误定点修正（2026-10-14）。

来源：`_tmp_hn_audit.py` 查错档（条目有、名录无），逐条已核：

  1. 410185 登封市「嵩阳书院」level 误标国保 → 省级文物保护单位
     依据：不在 420 行国保名录内；维基登封市条目自述「河南省省级重点文物」，
     其为世界文化遗产「天地之中」历史建筑群组成部分，另计。
  2. 410600 鹤壁市「五岩寺石窟」误标国保 → 省级文物保护单位（省保 2-35）
  3. 410600 鹤壁市「鹤壁集古瓷窑遗址」误标国保 → 省级文物保护单位
     （省保名录作「鹤壁瓷窑遗址」1-235）
  4. 410100 郑州市「超化吹歌」heritage note 年份错：写「2006 年列入第一批」，
     实为第二批（2008）。依据 ihchina 项目页 https://www.ihchina.cn/project_details/12696
     （410183 新密市同名条目即作「第二批」，两条目此前自相矛盾）。

只改 level / note，不动 desc 与 source。幂等：重复运行无副作用。
"""
from __future__ import annotations

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"

SIGHT_FIXES = [
    ("410185", "嵩阳书院", "省级文物保护单位"),
    ("410600", "五岩寺石窟", "省级文物保护单位"),
    ("410600", "鹤壁集古瓷窑遗址", "省级文物保护单位"),
]

HERITAGE_FIXES = [
    ("410100", "超化吹歌",
     "流传于新密市超化镇的古老吹打乐，2008 年列入第二批国家级非物质文化遗产名录。"),
]


def main() -> int:
    changed = 0
    for ad, name, new_level in SIGHT_FIXES:
        f = PLACES / f"{ad}.json"
        j = json.loads(f.read_text(encoding="utf-8"))
        for s in j.get("sights", []):
            if s.get("name") == name and s.get("level") != new_level:
                print(f"[{ad}] {name}: level {s.get('level')!r} → {new_level!r}")
                s["level"] = new_level
                changed += 1
        f.write_text(json.dumps(j, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")

    for ad, name, new_note in HERITAGE_FIXES:
        f = PLACES / f"{ad}.json"
        j = json.loads(f.read_text(encoding="utf-8"))
        for h in j.get("heritage", []):
            if h.get("name") == name and h.get("note") != new_note:
                print(f"[{ad}] {name}: note 年份修正")
                h["note"] = new_note
                changed += 1
        f.write_text(json.dumps(j, ensure_ascii=False, indent=2) + "\n",
                     encoding="utf-8")

    print(f"修正 {changed} 处")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
