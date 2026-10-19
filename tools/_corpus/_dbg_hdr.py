import pathlib, re, sys
sys.path.insert(0, ".")
from build_index_nhi_cn import header_index, clean
W = pathlib.Path("_corpus/wiki")
s = (W / "河北省境内的全国重点文物保护单位列表.wiki").read_text(encoding="utf-8", errors="replace")
i0 = s.index("{|"); i1 = s.index("|-")
print("slice from", i0, "to", i1)
print(repr(s[i0:i1])[:500])
print("---- header_index ->", header_index(s))
