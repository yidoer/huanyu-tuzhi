# -*- coding: utf-8 -*-
"""Extract the useful sections of a Shandong corpus file, stripped of wiki noise."""
import re, sys, io, os
sys.stdout.reconfigure(encoding='utf-8')

ROOT = os.path.dirname(os.path.abspath(__file__))
WIKI = os.path.join(ROOT, '_corpus', 'wiki')
WIKI2 = os.path.join(ROOT, 'wiki2')

WANT = ['历史沿革', '历史', '建置沿革', '地理', '气候', '行政区划', '人口', '文化', '方言',
        '民俗', '特产', '饮食', '著名人物', '名人', '人物', '旅游', '交通', '荣誉', '经济社会',
        '经济', '名称由来', '自然资源', '风景名胜', '文物', '非物质文化遗产', '友好', '教育',
        '社会', '市区建设', '乡村建设', '人口分布', '名胜', '沿革', '建置', '概况']


def load(name):
    p = os.path.join(WIKI, name + '.txt')
    if os.path.exists(p):
        return open(p, encoding='utf-8').read()
    p = os.path.join(WIKI2, name + '.md')
    if os.path.exists(p):
        return open(p, encoding='utf-8').read()
    return None


def strip(s):
    s = re.sub(r'<ref[^>]*?/>', '', s)
    s = re.sub(r'<ref.*?</ref>', '', s, flags=re.S)
    s = re.sub(r'<!--.*?-->', '', s, flags=re.S)
    s = re.sub(r'\{\{[\w\s\|\[\]:;,.、（）()·\-–—]+\}\}', '', s)
    s = re.sub(r'\|[a-zA-Z_0-9\-]*\s*=', ' |', s)
    # wiki links [[a|b]] -> b ; [[a]] -> a
    s = re.sub(r'\[\[[^\]\|]*\|([^\]]*)\]\]', r'\1', s)
    s = re.sub(r'\[\[([^\]]*)\]\]', r'\1', s)
    s = re.sub(r"\[https?://\S+\s+([^\]]*)\]", r'\1', s)
    s = re.sub(r'\'{2,}', '', s)
    s = re.sub(r'^[\*#:;]+\s*', '', s, flags=re.M)
    s = re.sub(r'<[^>]+>', '', s)
    return s


def sections(text):
    out = []
    cur = None
    for line in text.split('\n'):
        m = re.match(r'^(==+)\s*(.*?)\s*\1\s*$', line)
        if m:
            cur = (m.group(1), m.group(2))
            out.append([cur, []])
        elif cur is not None:
            out[-1][1].append(line)
    return out


def main():
    for name in sys.argv[1:]:
        t = load(name)
        print('#' * 70)
        print('### ' + name)
        if t is None:
            print('!!! MISSING CORPUS')
            continue
        secs = sections(t)
        if not secs:
            print(strip(t)[:4000])
            continue
        # intro = text before the first section
        head = t.split('\n==', 1)[0]
        intro = strip(head)
        intro = re.sub(r'\n{2,}', '\n', intro).strip()
        print('--- [LEAD] ---')
        print(intro[:2200])
        for pair in secs:
            lvl, title = pair[0]
            if lvl != '==':
                continue
            if any(w in title for w in WANT):
                body = strip('\n'.join(pair[1]))
                body = re.sub(r'\n{2,}', '\n', body).strip()
                if not body:
                    continue
                print(f'--- [== {title} ==] ---')
                print(body[:5000])


main()
