import pathlib
s = pathlib.Path("_corpus/wiki/河北省境内的全国重点文物保护单位列表.wiki").read_text(encoding="utf-8", errors="replace")
print("first {| at", s.index("{|"))
print(repr(s[:180]))
print("---")
print("all {| positions:", [i for i in range(len(s)) if s.startswith("{|", i)][:8])
