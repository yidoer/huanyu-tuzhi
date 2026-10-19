import pathlib, sys
sys.path.insert(0, ".")
import build_index_nhi_cn as B
p = pathlib.Path("_corpus/wiki/江西省境内的全国重点文物保护单位列表.wiki")
s = p.read_text(encoding="utf-8", errors="replace")
print("len =", len(s))
print("first 400:", repr(s[:400]))
print("header_index =", B.header_index(s))
print("{| at", s.find("{|"), "|} at", s.find("|}"))
