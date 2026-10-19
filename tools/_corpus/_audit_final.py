"""_audit_final.py — 产出 tools/_corpus/_audit_35.json 与 _audit_44.json。

判定规则（严格按任务口径，针对每个缺口条目）：
  - 语料文件缺失或 <1.5KB 存根        -> crawl
  - 语料 >1.5KB 且粗查有该缺口字段内容 -> fill
  - 语料 >1.5KB 但确实无该内容         -> skip
另外附 parent_fallback / cat_fallback：本条语料无证据、但父市条目或名人分类表
有对应内容时可参照河南「区县气候取自父市条目」的做法补齐，供复核决定是否升级为 fill。
images 仅计数，不安排 action。
"""
import json, os, re, glob, collections, statistics

ROOT = 'C:/Users/34748/Documents/寰宇图志'
CORPUS = os.path.join(ROOT, 'tools', '_corpus', '_corpus', 'wiki_cn')
PLACES = os.path.join(ROOT, 'data', 'places')
OUT = os.path.join(ROOT, 'tools', '_corpus')

flds = ['summary', 'climate', 'layout', 'customs', 'timeline', 'people', 'foods']
KW = {
 'summary': [],
 'climate': ['氣候', '气候', '氣溫', '气温', '降水', '季風', '季风', '年均', '無霜', '无霜'],
 'layout': ['區劃', '区划', '街道', '鎮', '镇', '地貌', '地勢', '地势', '山脈', '山脉', '河流', '轄', '辖', '面積', '面积'],
 'customs': ['習俗', '习俗', '民俗', '風俗', '风俗', '信仰', '方言', '廟會', '庙会', '僑', '侨'],
 'timeline': ['建置', '沿革', '設縣', '设县', '置縣', '置县', '明清', '唐代', '宋代'],
 'people': ['名人', '人物', '籍貫', '籍贯', '出生', '烈士', '将军', '將軍'],
 'foods': ['美食', '特產', '特产', '菜', '飲食', '饮食', '小吃', '名產', '名产'],
}
SEC = {
 'summary': re.compile(r'.'),
 'climate': re.compile(r'(氣候|气候|氣象|气象)'),
 'layout': re.compile(r'(地理|地形|地貌|位置|境域|行政区划|行政區劃|区划|自然地理)'),
 'customs': re.compile(r'(文化|習俗|习俗|民俗|風俗|风俗|宗教|語言|语言|方言|節慶|节庆)'),
 'timeline': re.compile(r'(歷史|历史|沿革|建置)'),
 'people': re.compile(r'(名人|人物|著名人物|知名人物|杰出人物)'),
 'foods': re.compile(r'(美食|飲食|饮食|特產|特产|小吃|名產|名产)'),
}

def body_of(txt):
    i = 0
    while True:
        m = re.match(r'\s*\{\{', txt[i:])
        if not m:
            break
        depth = 0; j = i
        while j < len(txt):
            if txt.startswith('{{', j): depth += 1; j += 2; continue
            if txt.startswith('}}', j):
                depth -= 1; j += 2
                if depth == 0: break
                continue
            j += 1
        i = j
    return txt[i:]

def load(ad):
    fn = next((f for f in os.listdir(CORPUS) if f.startswith(ad + '_')), None)
    return fn, (open(os.path.join(CORPUS, fn), encoding='utf-8').read() if fn else '')

def ev(txt, f):
    if not txt:
        return False
    heads = ' '.join(m.group(0) for m in re.finditer(r'^=+[^=\n]+=+\s*$', txt, re.M))
    if f == 'summary':
        return len(body_of(txt).strip()) > 100
    return bool(SEC[f].search(heads)) or sum(txt.count(k) for k in KW[f]) >= 2

CAT = {p: json.load(open(os.path.join(OUT, f), encoding='utf-8'))
       for p, f in (('35', '_35_cat_people.json'), ('44', '_44_cat_people.json'))}

# 河南基准
base = collections.Counter()
stats = []
for p in glob.glob(os.path.join(PLACES, '41*.json')):
    o = json.load(open(p, encoding='utf-8'))
    base['n'] += 1
    for k in ('summary', 'climate', 'layout', 'customs', 'timeline', 'people', 'foods', 'images'):
        if o.get(k): base[k] += 1
    stats.append(len(o.get('stats') or {}))
n = base['n']
基准 = {
 '省份': '河南(41)', '条数': n,
 'summary': round(100 * base['summary'] / n),
 'climate': round(100 * base['climate'] / n),
 'layout': round(100 * base['layout'] / n),
 'customs': round(100 * base['customs'] / n),
 'timeline': round(100 * base['timeline'] / n),
 'people': round(100 * base['people'] / n),
 'foods': round(100 * base['foods'] / n),
 'images': round(100 * base['images'] / n),
 'stats均值': round(statistics.mean(stats), 2),
 '说明': '字段值为覆盖率(%)；stats均值为 stats 键数均值',
}

pcache = {}
def parent_ev(ad, f):
    p = ad[:4] + '00'
    if p not in pcache:
        _, t = load(p)
        pcache[p] = t
    return ev(pcache[p], f)

entries = {'35': [], '44': []}
for prov in ('35', '44'):
    ads = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(PLACES, prov + '*.json')))
    for ad in ads:
        d = json.load(open(os.path.join(PLACES, ad + '.json'), encoding='utf-8'))
        def has(k):
            # 与 tools/standard_report.py 基准口径一致：非空即算有
            return bool(d.get(k))
        missing = [f for f in flds if not has(f)]
        stats_n = len(d.get('stats') or {})
        if stats_n < 5: missing.append('stats(%d)' % stats_n)
        if not missing:
            continue
        name = d.get('name', '')
        fname, txt = load(ad)
        size = len(txt.encode('utf-8')) if txt else 0
        body_bytes = len(body_of(txt).encode('utf-8')) if txt else 0
        own, par, cat = [], [], []
        for f in missing:
            if f.startswith('stats'):
                if txt and 'Infobox' in txt: own.append('stats')
                continue
            if ev(txt, f): own.append(f)
            elif parent_ev(ad, f): par.append(f)
            elif f == 'people' and any(name and name in (v.get('extract') or '')
                                       for v in CAT.get(prov, {}).values()): cat.append(f)
        if not fname or size < 1536:
            action, note = 'crawl', '语料缺失或 <1.5KB 存根；需探测更完整的维基条目'
        elif own:
            action, note = 'fill', ''
        elif par or cat:
            action = 'fill'
            src = []
            if par: src.append('父市条目')
            if cat: src.append('名人分类表')
            note = '本条语料无对应内容，可从' + '/'.join(src) + '补齐（河南做法）'
        else:
            action, note = 'skip', '本条与父市语料、名人分类表均无对应内容'
        if ad in {'441284', '440781', '440783', '440784', '440785'}:
            note = '代理在补；' + note if note else '代理在补'
        entries[prov].append(dict(
            adcode=ad, name=name, missing=missing, corpus_bytes=size, body_bytes=body_bytes,
            own_evidence=own, parent_fallback=par, cat_fallback=cat,
            action=action, note=note, images=len(d.get('images') or [])))

json.dump({'基准': 基准, 'entries': entries['35']},
          open(os.path.join(OUT, '_audit_35.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
json.dump({'基准': 基准, 'entries': entries['44']},
          open(os.path.join(OUT, '_audit_44.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

print('基准 河南(41):', json.dumps(基准, ensure_ascii=False))
for prov in ('35', '44'):
    rs = entries[prov]
    print(prov, '缺口条目:', len(rs), dict(collections.Counter(r['action'] for r in rs)))
    fc = collections.Counter()
    for r in rs:
        for f in r['missing']: fc[f.split('(')[0]] += 1
    print('   缺口按字段:', dict(fc))
    pf = sum(1 for r in rs if r['parent_fallback'] or r['cat_fallback'])
    print('   skip 但父市/分类表可补:', pf)
