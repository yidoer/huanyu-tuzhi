"""Measure the Henan (41) baseline coverage, matching the sibling audit convention."""
import glob
import json
import os

PLACES = r'C:/Users/34748/Documents/寰宇图志/data/places'


def truthy(v):
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, dict)):
        return bool(v)
    return False


files = sorted(glob.glob(os.path.join(PLACES, '41*.json')))
n = len(files)
c = {k: 0 for k in ('summary', 'climate', 'layout', 'customs', 'timeline', 'people', 'foods', 'images')}
stats_sum = 0
for f in files:
    d = json.load(open(f, encoding='utf-8'))
    if truthy(d.get('summary')):
        c['summary'] += 1
    if truthy(d.get('climate')):
        c['climate'] += 1
    if truthy(d.get('layout')):
        c['layout'] += 1
    if truthy(d.get('customs')):
        c['customs'] += 1
    if truthy(d.get('timeline')):
        c['timeline'] += 1
    if truthy(d.get('people')):
        c['people'] += 1
    if truthy(d.get('foods')):
        c['foods'] += 1
    if truthy(d.get('images')):
        c['images'] += 1
    stats_sum += len(d.get('stats') or {})
print('Henan entries:', n)
for k, v in c.items():
    print(f'  {k}: {round(v / n * 100, 1)}%')
print('  stats keys mean:', round(stats_sum / n, 2))
