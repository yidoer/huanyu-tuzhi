import html
import re
import sys

s = open(sys.argv[1], encoding="utf-8", errors="replace").read()
s = re.sub(r"<script.*?</script>", "", s, flags=re.S)
s = re.sub(r"<style.*?</style>", "", s, flags=re.S)
s = re.sub(r"<[^>]+>", "\n", s)
s = html.unescape(s)
lines = [l.strip() for l in s.split("\n") if l.strip()]
print("\n".join(lines))
