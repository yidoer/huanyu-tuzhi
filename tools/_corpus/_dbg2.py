import pathlib, re
W = pathlib.Path("_corpus/wiki")
s = (W / "河北省境内的全国重点文物保护单位列表.wiki").read_text(encoding="utf-8", errors="replace")
start = s.index("{|")
print("lines after {| :")
for line in s[start:].split("\n")[:12]:
    print(repr(line))
