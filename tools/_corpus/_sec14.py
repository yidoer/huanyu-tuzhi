# _sec14.py — dump named sections of a corpus article, wiki markup preserved
import os, re, sys

ROOT = r"C:\Users\34748\Documents\寰宇图志\tools\_corpus\_corpus"
DIRS = ["wiki_cn", "wiki", "wiki2"]


def find(name, adcode):
    stem = None
    for d in DIRS:
        p = os.path.join(ROOT, d)
        if not os.path.isdir(p):
            continue
        if adcode:
            for f in os.listdir(p):
                if f.startswith(adcode + "_"):
                    stem = os.path.join(p, f)
                    break
        if stem:
            return stem
    for d in DIRS:
        p = os.path.join(ROOT, d, name + ".txt")
        if os.path.exists(p):
            return p
    return None


def sections(txt):
    parts = re.split(r'^=+\s*([^=]+?)\s*=+\s*$', txt, flags=re.M)
    lead = parts[0]
    out = [("__LEAD__", lead.strip())]
    for i in range(1, len(parts), 2):
        out.append((parts[i].strip(), parts[i + 1].strip()))
    return out


if __name__ == "__main__":
    adcode, name = sys.argv[1], sys.argv[2]
    keys = sys.argv[3:]
    p = find(name, adcode)
    if not p:
        print("NOT FOUND", adcode, name)
        sys.exit(1)
    print("### FILE", p, os.path.getsize(p), "bytes")
    for title, body in sections(open(p, encoding="utf-8").read()):
        if keys and not any(k in title for k in keys):
            continue
        print("\n===== SECTION:", title, "=====")
        print(body)
