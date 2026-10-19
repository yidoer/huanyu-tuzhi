"""Annotate the audit with 待复核 for entries whose JSON is dirty in the working tree
(concurrent content agents may already be filling them), and emit the priority list."""
import json
import os
import subprocess

ROOT = r'C:/Users/34748/Documents/寰宇图志'
CHAN = os.path.join(ROOT, 'tools', '_corpus')

out = subprocess.run(['git', 'status', '--porcelain', '--', 'data/places'],
                     cwd=ROOT, capture_output=True, text=True, encoding='utf-8').stdout
dirty = set()
for line in out.splitlines():
    parts = line.split()
    if len(parts) >= 2:
        dirty.add(os.path.basename(parts[-1]).replace('.json', ''))

OVERLAP = {'layout', 'customs', 'climate', 'summary', 'stats', 'timeline', 'foods'}

for prefix in ('32', '33'):
    p = os.path.join(CHAN, f'_audit_{prefix}.json')
    res = json.load(open(p, encoding='utf-8'))
    for e in res['entries']:
        e['file_dirty'] = e['adcode'] in dirty
        if e['file_dirty'] and (set(e['missing']) & OVERLAP):
            e['note'] = (e['note'] + '；' if e['note'] else '') + '待复核（工作区文件已改动，可能正被并行补写）'
    json.dump(res, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    n = sum(1 for e in res['entries'] if e.get('file_dirty'))
    print(prefix, 'entries:', len(res['entries']), 'dirty:', n)

    # priority: entries with the most fillable fields, richest corpus, still missing
    def score(e):
        fills = sum(1 for v in e['per_field'].values() if v == 'fill')
        return (fills, e['corpus_bytes'])
    top = sorted([e for e in res['entries'] if e['action'] == 'fill'], key=score, reverse=True)[:10]
    print(f'  top-10 priority ({prefix}):')
    for e in top:
        print('   ', e['adcode'], e['name'], 'corpus=%d' % e['corpus_bytes'],
              'fill=', [k for k, v in e['per_field'].items() if v == 'fill'],
              'skip=', [k for k, v in e['per_field'].items() if v == 'skip'])
