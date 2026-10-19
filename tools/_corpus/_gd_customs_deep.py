from __future__ import annotations
import json, pathlib, re
HERE = pathlib.Path(__file__).resolve().parent
WIKI = HERE / "_corpus" / "wiki_cn"
MISS = "440106 440111 440112 440204 440304 440804 440811 440902 441200 441202 441203 441223 441284 441704 445302 445303".split()
def clean(t):
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"<ref[^>]*/>", "", t)
    return t
for ad in MISS:
    f = list(WIKI.glob(f"{ad}_*.txt"))[0]
    t = clean(f.read_text(encoding="utf-8"))
    # section headings
    heads = re.findall(r"^=+\s*([^=\n]+?)\s*=+$", t, flags=re.M)
    print(f"\n{'#'*66}\n{ad} {f.name[7:-4]}  标题: {' | '.join(heads)}")
