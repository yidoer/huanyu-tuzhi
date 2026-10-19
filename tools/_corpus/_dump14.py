# -*- coding: utf-8 -*-
"""Dump corpus text for an adcode/name, de-wiki'd, for reading."""
import os, re, sys, json

BASE = os.path.dirname(os.path.abspath(__file__))
CORP = os.path.join(BASE, '_corpus')

def find(adcode, name):
    cands = [
        os.path.join(CORP, 'wiki_cn', f'{adcode}_{name}.txt'),
        os.path.join(CORP, 'wiki', f'{name}.txt'),
        os.path.join(CORP, 'wiki2', f'{name}.txt'),
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    # loose search
    for d in ('wiki_cn','wiki','wiki2'):
        p = os.path.join(CORP, d)
        if not os.path.isdir(p): continue
        for fn in os.listdir(p):
            if fn.endswith('.txt') and name in fn:
                return os.path.join(p, fn)
    return None

def strip(s):
    s = re.sub(r'<ref[^>]*>.*?</ref>', '', s, flags=re.S)
    s = re.sub(r'<ref[^>]*/>', '', s)
    s = re.sub(r'\[\[[^\]|]*\|([^\]]*)\]\]', r'\1', s)
    s = re.sub(r'\[\[([^\]]*)\]\]', r'\1', s)
    s = re.sub(r"'''?", '', s)
    s = re.sub(r'\{\{[^{}]*\}\}', '', s)
    s = re.sub(r'<[^>]+>', '', s)
    return s

if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'list':
        d = json.load(open(os.path.join(BASE, '_audit_14.json'), encoding='utf-8'))
        for e in d['entries']:
            if e['adcode'][:4] in ('1407','1408','1409','1410','1411') and e['action'] in ('fill','crawl'):
                p = find(e['adcode'], e['name'])
                print(e['adcode'], e['name'], e['action'], (os.path.getsize(p) if p else 'MISSING'), e['missing'])
    else:
        adcode, name = sys.argv[1], sys.argv[2]
        p = find(adcode, name)
        if not p:
            print('MISSING'); sys.exit(1)
        raw = open(p, encoding='utf-8').read()
        print('### FILE:', p, len(raw))
        txt = strip(raw)
        txt = re.sub(r'\n{3,}', '\n\n', txt)
        print(txt)
