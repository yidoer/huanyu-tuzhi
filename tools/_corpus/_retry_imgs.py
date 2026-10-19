import json, subprocess, sys, pathlib, time
ROOT = pathlib.Path(r"C:/Users/34748/Documents/寰宇图志")
UV = r"C:/Users/34748/.local/bin/uv.exe"
for round_ in range(12):
    pending = []
    for f in sorted((ROOT/"data/places").glob("4201*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        for i, im in enumerate(o.get("images") or [], 1):
            if im["src"].startswith("http"):
                pending.append((o["adcode"], i))
    if not pending:
        print("ALL LOCAL", flush=True); sys.exit(0)
    print("round", round_, "pending", pending, flush=True)
    for a, _ in sorted(set(pending)):
        subprocess.run([UV, "run", "python", "fetch_images.py", "--adcode", a],
                       cwd=ROOT/"tools", capture_output=True)
    time.sleep(5)
print("STILL PENDING", flush=True)
