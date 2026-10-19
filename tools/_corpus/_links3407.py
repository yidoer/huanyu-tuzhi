import re
s = open(r"tools/_corpus/_tmp_tl_home.html", encoding="utf-8", errors="replace").read()
out = []
for m in re.finditer("""href=["']([^"']+)["']""", s):
    u = m.group(1)
    if u.startswith("http") and "tl.gov.cn" in u and u not in out and "#" not in u:
        out.append(u)
print("\n".join(sorted(out)))
