"""Fetch clean Wikipedia plaintext for a list of titles (scratch helper).

Usage: python fetch_wiki.py <outdir> <title> [<title> ...]
Writes <outdir>/<title>.txt with the plaintext extract.
"""
import json
import pathlib
import sys
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "huanyu-tuzhi/1.0 (gazetteer data collection; local repo project)"}


def plain(title, tries=5):
    u = ("https://zh.wikipedia.org/w/api.php?action=query&prop=extracts"
         "&explaintext=1&format=json&redirects=1&titles=" + urllib.parse.quote(title))
    for i in range(tries):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
            d = json.loads(raw.decode("utf-8"))
            for _, pg in d["query"]["pages"].items():
                return pg.get("extract", "")
        except Exception as e:
            print(f"  retry {i} {type(e).__name__}", file=sys.stderr)
            time.sleep(2 * (i + 1))
    return ""


def main():
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    for t in sys.argv[2:]:
        f = out / (t.replace("/", "_") + ".txt")
        if f.exists() and f.stat().st_size > 200:
            print(f"skip {t}")
            continue
        x = plain(t)
        if x:
            f.write_text(x, encoding="utf-8")
            print(f"ok   {t}  {len(x)}")
        else:
            print(f"FAIL {t}")
        time.sleep(0.8)


if __name__ == "__main__":
    main()
