import pathlib, re, sys, html
sys.stdout.reconfigure(encoding='utf-8')
SRC = pathlib.Path("_corpus/web_3416")
OUT = pathlib.Path("_corpus/txt_3416")
OUT.mkdir(exist_ok=True)

def totext(raw: bytes) -> str:
    for enc in ("utf-8","gb18030"):
        try:
            t = raw.decode(enc); break
        except UnicodeDecodeError: continue
    else:
        t = raw.decode("utf-8","replace")
    t = re.sub(r"<script.*?</script>", " ", t, flags=re.S|re.I)
    t = re.sub(r"<style.*?</style>", " ", t, flags=re.S|re.I)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = re.sub(r"</(p|div|li|tr|h[1-6]|td)>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"[ \t\xa0　]+", " ", t)
    t = re.sub(r"\n[ \t]*", "\n", t)
    t = re.sub(r"\n{2,}", "\n", t)
    return t.strip()

names = sys.argv[1:]
for p in sorted(SRC.glob("*.html")):
    if names and not any(n in p.name for n in names): continue
    t = totext(p.read_bytes())
    (OUT / (p.stem + ".txt")).write_text(t, encoding="utf-8")
    print(p.stem, len(t))
