"""Localize any remaining remote 3416 image with retries (idempotent)."""
import json, pathlib, re, time, urllib.request
ROOT = pathlib.Path("../..")
IMG = ROOT / "assets" / "img"
UA = {"User-Agent": "huanyu-tuzhi/1.0 (https://github.com/yidoer; local gazetteer project) python-urllib/3"}
WIKI = re.compile(r"^https://upload\.wikimedia\.org/wikipedia/commons/(?:thumb/)?([0-9a-f])/([0-9a-f]{2})/([^/?]+)")

def thumb(u, w=960):
    if "/thumb/" in u:
        return u
    m = WIKI.match(u.split("?")[0])
    if not m:
        return u
    a, b, name = m.groups()
    return f"https://upload.wikimedia.org/wikipedia/commons/thumb/{a}/{b}/{name}/{w}px-{name}"

for f in sorted((ROOT / "data" / "places").glob("3416*.json")):
    o = json.loads(f.read_text(encoding="utf-8"))
    changed = False
    for i, im in enumerate(o.get("images") or [], 1):
        src = im.get("src", "")
        if not src.startswith("http"):
            continue
        dest = IMG / f"{o['adcode']}-{i}.jpg"
        for a in range(5):
            try:
                data = urllib.request.urlopen(
                    urllib.request.Request(thumb(src), headers=UA), timeout=60).read()
                dest.write_bytes(data)
                break
            except Exception as e:
                print("  retry", o["adcode"], i, type(e).__name__)
                time.sleep(4)
        else:
            print("  ✗ FAILED", o["adcode"], i, src)
            continue
        im["origin"] = src
        im["src"] = f"assets/img/{dest.name}"
        changed = True
        print("  ✓", o["adcode"], dest.name)
    if changed:
        f.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
