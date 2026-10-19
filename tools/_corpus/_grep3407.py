import re
import sys

path = sys.argv[1]
pat = sys.argv[2]
s = open(path, encoding="utf-8", errors="replace").read()
for m in re.finditer(pat, s):
    a = max(0, m.start() - int(sys.argv[3]) if len(sys.argv) > 3 else 250)
    print(repr(s[a:m.start() + 250]))
    print("----")
