import pathlib, sys, re
sys.path.insert(0, ".")
import build_index_nhi_cn as B
print("HEADER_MAP =", B.HEADER_MAP)
s = pathlib.Path("_corpus/wiki/河北省境内的全国重点文物保护单位列表.wiki").read_text(encoding="utf-8", errors="replace")
start = s.index("{|")
cells = []
for line in s[start:].split("\n")[1:]:
    st = line.strip()
    if not st: continue
    if not st.startswith("!"): break
    for c in re.split(r"!!", st.lstrip("!")):
        c = c.rsplit("|", 1)[-1] if "|" in c else c
        cleaned = re.sub(r"[\s'\"=]", "", B.clean(c))
        cells.append(cleaned)
        print("  cell:", repr(cleaned))
print("cells =", cells)
