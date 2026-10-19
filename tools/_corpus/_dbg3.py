import pathlib, sys
sys.path.insert(0, ".")
import importlib, build_index_nhi_cn as B
importlib.reload(B)
W = pathlib.Path("_corpus/wiki")
for name in ["河北省","重庆市","陕西省","海南省","四川省","宁夏回族自治区"]:
    s = (W / f"{name}境内的全国重点文物保护单位列表.wiki").read_text(encoding="utf-8", errors="replace")
    print(f"{name:<10}", B.header_index(s))
