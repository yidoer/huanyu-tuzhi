"""Rebuild the audit with corrected detectors, verified against sampled corpus text.

Fixes over the first pass:
  - climate: also accept a section whose *body* carries >=2 climate keywords, even when the
    header is 地理/自然条件 rather than 气候 (e.g. 建邺区's 地理環境).
  - timeline: a 历史/沿革 section counts when its body has a dynasty/year marker, even if short.
"""
import collections
import glob
import json
import os
import re

ROOT = r'C:/Users/34748/Documents/寰宇图志'
PLACES = os.path.join(ROOT, 'data', 'places')
CORPUS = os.path.join(ROOT, 'tools', '_corpus', '_corpus', 'wiki_cn')
CHAN = os.path.join(ROOT, 'tools', '_corpus')

BASELINE = {
    '省份': '河南(41)',
    '条数': 175,
    'summary': 100.0,
    'climate': 98.3,
    'layout': 99.4,
    'customs': 96.0,
    'timeline': 98.3,
    'people': 90.9,
    'foods': 87.4,
    'images': 90.9,
    'stats均值': 5.68,
    '说明': '字段值为覆盖率(%)；stats均值为 stats 键数均值；实测自 data/places/41*.json',
}


def load_corpus(adcode):
    for f in os.listdir(CORPUS):
        if f.startswith(adcode + '_') and f.endswith('.txt'):
            p = os.path.join(CORPUS, f)
            return f, open(p, encoding='utf-8', errors='replace').read()
    return None, None


def split_sections(text):
    parts = re.split(r'^(={2,4}[^=].*?)$', text, flags=re.M)
    return [(parts[i].strip('=').strip(), parts[i + 1] if i + 1 < len(parts) else '')
            for i in range(1, len(parts), 2)]


def ib(text, key):
    m = re.search(r'\|\s*' + re.escape(key) + r'\s*=\s*([^\n|]*)', text)
    return m.group(1).strip() if m else ''


CLIM_W = ['气候', '氣候', '降水', '降雨', '雨量', '气温', '氣溫', '季风', '季風',
          '亚热带', '亞熱帶', '毫米', '无霜', '無霜', '年平均', '温带', '溫帶', '湿润', '濕潤']
CLIM_H = ['气候', '氣候', '地理', '自然条件', '自然環境', '自然环境', '水文']
LAY_H = ['地理', '位置', '地貌', '地形', '自然条件', '自然環境', '自然环境', '水文', '山脉', '山脈']
LAY_W = ['接壤', '毗邻', '毗鄰', '东临', '東臨', '西接', '南濒', '北依', '地势', '地勢',
         '地貌', '海拔', '河流', '地形', '平原', '丘陵', '位于', '位於', '地处', '地處', '盆地']
CUS_H = ['方言', '语言', '語言', '风俗', '風俗', '民俗', '习俗', '習俗', '宗教', '民族', '文化']
CUS_W = ['方言', '风俗', '風俗', '民俗', '习俗', '習俗', '信仰', '庙会', '廟會', '戏曲', '戲曲',
         '饮食', '飲食', '话', '話', '文化', '宗教', '民族']
TIM_H = ['历史', '歷史', '沿革']
DYNASTY = re.compile(r'(秦|汉|漢|三国|三國|晋|晉|隋|唐|宋|元|明|清|民国|民國|中华人民共和国|中華人民共和國|新石器|春秋|战国|戰國)')
PEO_H = ['人物', '名人', '知名人士', '著名人物']
PEO_W = re.compile(r'\[\[([^\]|]{2,8})\]\][（(][^）)]{0,6}(?:1[0-9]|20)[0-9]{2}')
FOOD_H = ['特产', '特產', '物产', '物產', '饮食', '飲食', '小吃', '美食', '名菜']
FOOD_W = re.compile(r'\[\[([^\]|]{1,12}(?:面|麵|糕|饼|餅|茶|鸭|鴨|鸡|雞|蟹|虾|蝦|鱼|魚|汤|湯|圆|圓|酥|粥|螺|鳗|鰻|藕|梨|桃|梅|豆|油|酒|醋|瓜))\]\]')
FOOD_T = ['特产', '特產', '小吃', '美食', '名菜', '土特产', '土特產']


def body_kw(sects, names, kws, min_len=40, need=2):
    """A named section whose body carries >= need of the keywords."""
    for h, b in sects:
        if any(n in h for n in names) and len(b.strip()) >= min_len:
            if sum(b.count(k) for k in kws) >= need:
                return True
    return False


def has_section(sects, names, min_len=60):
    return any(any(n in h for n in names) and len(b.strip()) >= min_len for h, b in sects)


def decide(text, sects, field):
    if not text:
        return False
    if field == 'summary':
        return len(text.encode('utf-8')) >= 1536
    if field == 'stats':
        return sum(1 for k in ('pop', 'area', 'GDP', 'census yr', 'dialect', 'seat')
                   if ib(text, k)) >= 2
    if field == 'climate':
        if body_kw(sects, CLIM_H, CLIM_W, 40, 2):
            return True
        return sum(text.count(w) for w in CLIM_W) >= 4
    if field == 'layout':
        if has_section(sects, LAY_H, 80):
            return True
        return sum(text.count(w) for w in LAY_W) >= 4
    if field == 'customs':
        # a named 方言/民俗/文化/宗教/民族 section with real body text is enough
        if has_section(sects, CUS_H, 60):
            return True
        if body_kw(sects, CUS_H, CUS_W, 80, 3):
            return True
        return sum(text.count(w) for w in CUS_W) >= 5
    if field == 'timeline':
        for h, b in sects:
            if any(n in h for n in TIM_H) and len(b.strip()) >= 30 and DYNASTY.search(b):
                return True
        return len(re.findall(r'(?:1[0-9]{3}|20[0-9]{2})\s*年', text)) >= 4
    if field == 'people':
        return has_section(sects, PEO_H, 40) or len(PEO_W.findall(text)) >= 2
    if field == 'foods':
        return (has_section(sects, FOOD_H, 40) or bool(FOOD_W.search(text))
                or sum(text.count(w) for w in FOOD_T) >= 2)
    return False


FIELD_ORDER = ['summary', 'stats', 'climate', 'layout', 'customs', 'timeline', 'people', 'foods']


def missing_fields(d):
    cl = d.get('climate')
    cl_len = len(cl) if isinstance(cl, str) else len(json.dumps(cl or {}, ensure_ascii=False))
    miss = []
    if len(d.get('summary') or '') < 100:
        miss.append('summary')
    if len(d.get('stats') or {}) < 5:
        miss.append('stats')
    if cl_len < 50:
        miss.append('climate')
    if not d.get('layout'):
        miss.append('layout')
    if not d.get('customs'):
        miss.append('customs')
    if not d.get('timeline'):
        miss.append('timeline')
    if not d.get('people'):
        miss.append('people')
    if not d.get('foods'):
        miss.append('foods')
    return miss


def cat_index(prov):
    p = os.path.join(CHAN, f'_{prov}_cat_people.json')
    if not os.path.exists(p):
        return collections.defaultdict(list)
    d = json.load(open(p, encoding='utf-8'))
    idx = collections.defaultdict(list)
    for name, v in d.items():
        for c in v.get('cats', []):
            if c.startswith('Category:'):
                idx[c[9:]].append(name)
    return idx


def variants(name):
    base = re.sub(r'(特别行政区|自治县|自治州|市辖区|区|县|市|省|自治区)$', '', name)
    return [name + '人', base + '人', base + '市人', base + '县人', base + '區人']


# District names that recur across prefectures (or collide with a well-known place elsewhere);
# their "X人" category mixes several places, so the count is an upper bound needing manual filtering.
AMBIGUOUS = {'鼓楼区', '通州区', '江北区', '海州区', '新北区', '南湖区', '西湖区',
             '普陀区', '栖霞区', '泉山区', '武进区', '吴中区', '相城区', '姑苏区',
             '滨湖区', '梁溪区', '钟楼区', '天宁区', '江宁区', '浦口区', '六合区'}


def people_from_channel(name, idx):
    out = []
    for v in variants(name):
        out += idx.get(v, [])
    return out


def build(prefix):
    idx = cat_index(prefix)
    entries = []
    for f in sorted(glob.glob(os.path.join(PLACES, prefix + '*.json'))):
        d = json.load(open(f, encoding='utf-8'))
        ad = str(d.get('adcode', ''))
        miss = missing_fields(d)
        if not miss:
            continue
        fn, text = load_corpus(ad)
        cb = len(text.encode('utf-8')) if text else 0
        sects = split_sections(text) if text else []
        per = {}
        for m in miss:
            if not text:
                per[m] = 'crawl'
            elif cb < 1536 and m not in ('summary', 'stats'):
                per[m] = 'crawl'
            elif m == 'people' and people_from_channel(d.get('name', ''), idx):
                per[m] = 'fill'
            elif decide(text, sects, m):
                per[m] = 'fill'
            else:
                per[m] = 'skip'
        vals = set(per.values())
        act = 'crawl' if 'crawl' in vals else ('fill' if 'fill' in vals else 'skip')
        npeople = len(people_from_channel(d.get('name', ''), idx))
        if act == 'crawl':
            note = '语料缺失或 <1.5KB 存根，需重新抓取/探测条目名'
        elif act == 'skip':
            note = '语料确无这些字段的内容'
        elif 'skip' in vals:
            note = '部分字段可补（%s），其余语料确无' % '/'.join(k for k, v in per.items() if v == 'fill')
        else:
            note = ''
        if per.get('people') == 'fill' and npeople:
            extra = f'人物可经 Category 通道补 {npeople} 人'
            if d.get('name') in AMBIGUOUS:
                extra += '（区名跨市重名，需人工筛选，数字为上界）'
            note = (note + '；' if note else '') + extra
        if per.get('timeline') == 'fill' and not has_section(sects, TIM_H, 30):
            note = (note + '；' if note else '') + 'timeline 仅凭零散年份推得（无专门历史节），宜复核'
        entries.append({
            'adcode': ad,
            'name': d.get('name', ''),
            'missing': miss,
            'corpus_bytes': cb,
            'action': act,
            'note': note,
            'per_field': per,
            'images_n': len(d.get('images') or []),
            'stats_keys': len(d.get('stats') or {}),
        })
    return {'基准': BASELINE, 'entries': entries}


def summarize(entries, label):
    act = collections.Counter(e['action'] for e in entries)
    fld = collections.Counter()
    for e in entries:
        for k, v in e['per_field'].items():
            fld[(k, v)] += 1
    print(f'--- {label}: {len(entries)} 缺口条目 ---')
    print('动作分布:', dict(act))
    for k in FIELD_ORDER:
        print(f'  {k}: fill={fld[(k, "fill")]} skip={fld[(k, "skip")]} crawl={fld[(k, "crawl")]}')


def main():
    for prefix, name in (('32', '江苏省'), ('33', '浙江省')):
        res = build(prefix)
        out = os.path.join(CHAN, f'_audit_{prefix}.json')
        json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('wrote', out)
        summarize(res['entries'], name)


if __name__ == '__main__':
    main()
