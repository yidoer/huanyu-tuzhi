# _scan14.py — list, per in-scope adcode, which target fields are still empty
import ast, json, os, sys

ROOT = r"C:\Users\34748\Documents\寰宇图志\tools\_corpus"
SCOPE = ("1407", "1408", "1409", "1410", "1411")
FIELDS = ["summary", "stats", "climate", "admin", "history", "timeline",
          "layout", "customs", "people", "foods", "sights_extra", "alias"]

audit = json.load(open(os.path.join(ROOT, "_audit_14.json"), encoding="utf-8"))
by_ad = {}
for e in audit["entries"]:
    by_ad[e["adcode"]] = e

rows = []
for fn in sorted(os.listdir(ROOT)):
    if not (fn.startswith("content_14") and fn.endswith(".py")):
        continue
    path = os.path.join(ROOT, fn)
    try:
        mod = ast.parse(open(path, encoding="utf-8").read())
    except SyntaxError as ex:
        rows.append((fn, "SYNTAX ERROR", str(ex)))
        continue
    content = {}
    for node in mod.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "CONTENT" for t in node.targets):
            try:
                content = ast.literal_eval(node.value)
            except Exception as ex:
                content = {"__err__": str(ex)}
    for ad in sorted(content):
        if not ad.startswith(SCOPE):
            continue
        if ad not in by_ad:
            rows.append((fn, ad, "NOT IN AUDIT"))
            continue
        ent = by_ad[ad]
        if ent.get("action") not in ("fill", "crawl"):
            continue
        rec = content[ad] or {}
        empties = [f for f in ent.get("missing", [])
                   if f in FIELDS and not rec.get(f)]
        # also report fields in rec that are empty but not in missing list
        extra = [f for f in FIELDS if f in rec and not rec[f]]
        rows.append((fn, ad, ent["name"],
                     "action=" + ent["action"],
                     "missing_empty=" + ",".join(empties) if empties else "(all missing now filled)",
                     "extra_empty=" + ",".join(extra) if extra else ""))

for r in rows:
    print(" | ".join(str(x) for x in r))
print("TOTAL ROWS", len(rows))
