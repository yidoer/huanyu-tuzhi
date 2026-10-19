# -*- coding: utf-8 -*-
"""把前缀匹配不上的安徽 GI 产品锚定到县（证据充分的 9 项），追加进提案。"""
import json
import pathlib

HERE = pathlib.Path(r'C:\Users\34748\Documents\寰宇图志\tools\_corpus')

# 产品 -> (adcode, 年份, 锚定依据)
ANCHOR = {
    '沱湖螃蟹': ('340322', '2009', '沱湖在五河县，县条目名胜即「沱湖（沱湖品蟹）」'),
    '凤丹': ('340706', '2006', '凤丹为铜陵凤凰山特产，凤凰山风景名胜区在义安区'),
    '符离集烧鸡': ('341302', '2005', '符离集在宿州市埇桥区符离镇'),
    '太平猴魁': ('341003', '2003', '太平猴魁产于黄山区（原太平县）新明乡，市条目已有此说'),
    '口子窖酒': ('340600', '2002', '口子窖产地淮北市'),
    '古井贡酒': ('341602', '2003', '古井镇在亳州市谯城区'),
    '迎驾贡酒': ('341525', '2007', '迎驾贡酒产地霍山县佛子岭镇'),
    '五城茶干': ('341022', '2010', '五城镇在休宁县'),
    '天柱山瓜篓籽': ('340882', '2010', '天柱山在潜山市'),
}

for fname in ['_ah_gi_proposal.json', '_ah_gi2_proposal.json']:
    fp = HERE / fname
    prop = json.loads(fp.read_text(encoding='utf-8'))
    added = 0
    for name, (ad, year, why) in ANCHOR.items():
        bucket = prop.setdefault(ad, [])
        if any((it['name'] if isinstance(it, dict) else it) == name for it in bucket):
            continue
        bucket.append({'name': name, 'year': year})
        added += 1
        print(f'{fname}: {name} -> {ad} ({why})')
    fp.write_text(json.dumps(prop, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{fname} 追加 {added}\n')
