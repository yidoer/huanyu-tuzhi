import pathlib
t=pathlib.Path('_corpus/wiki/安徽省境内的全国重点文物保护单位列表.wiki').read_text(encoding='utf-8')
i=t.find('花戏楼')
pathlib.Path('_out.txt').write_text(t[max(0,i-700):i+1800], encoding='utf-8')
