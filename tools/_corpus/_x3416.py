"""Extract just the article body from a scraped 3416 page (scratch helper)."""
import pathlib, re, sys
sys.stdout.reconfigure(encoding="utf-8")
D = pathlib.Path("_corpus/txt_3416")
for name in sys.argv[1:]:
    t = (D / (name + ".txt")).read_text(encoding="utf-8")
    m = re.search(r"您现在位置.*?\n(.*?)(扫一扫在手机打开当前页|相关新闻|网站导航)", t, re.S)
    body = m.group(1) if m else t
    body = re.sub(r"\n{2,}", "\n", body).strip()
    print(f"===== {name} =====")
    print(body)
