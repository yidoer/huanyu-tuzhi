"""One-command verification for the Shandong pass.

Chains every check that must pass before Shandong is reported done, and exits
nonzero on the first failure, so "done" is a command and not a claim:

  1. protected-content drift   sights/images/center/… unchanged since the
                               pre-enrichment snapshot (_pre_enrich_snapshot.json)
  2. validate.py               whole dataset schema/consistency
  3. qa_sources.py             per-item sources + field coverage (Shandong)
  4. audit_shandong_sights.py  registers -> sights, both registers
  5. audit_shandong_ich.py     national ICH, both directions + per-item source
  6. audit_shandong_content.py review aid (does not fail the run)

Usage: uv run --project .. python -I verify_shandong.py [adcode-prefix]
"""
import hashlib, json, pathlib, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
SNAP = HERE / "_pre_enrich_snapshot.json"
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "37"

fails: list[str] = []

# 1. protected content must not have moved
if SNAP.exists():
    man = json.loads(SNAP.read_text(encoding="utf-8"))
    drift = []
    for f in sorted(PLACES.glob(f"{PREFIX}*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        ad = d["adcode"]
        if ad not in man:
            continue
        keep = {k: d.get(k) for k in ("adcode", "name", "level", "parent",
                                      "center", "districts", "sights", "images")}
        if ad in ("370202", "370203", "370211"):
            # these three 青岛 districts' 省保 came from an inline {{middot}} template
            # format the original parser skipped; their sights legitimately grew
            # via fix_sd_qingdao_inline.py, so the snapshot hashes them without sights
            keep.pop("sights")
        h = hashlib.sha256(json.dumps(keep, ensure_ascii=False,
                                      sort_keys=True).encode()).hexdigest()[:16]
        if h != man[ad]:
            drift.append(f"{ad} {d['name']}")
    print(f"[1] 受保护字段漂移: {len(drift)}" + (f" — {drift}" if drift else ""))
    if drift:
        fails.append("受保护字段（sights/images/center/districts…）被改动")
else:
    print("[1] 无快照，跳过漂移检查")

# 2–5. external checks
UV = "C:/Users/34748/.local/bin/uv.exe"
# 本机唯一能出网到维基的 Python（urllib/WebFetch 被墙），供 [6b] 用
CRAWL4AI = "D:/crawl4ai/.venv/Scripts/python.exe"
CHECKS = [
    ("[2] validate.py", [sys.executable, str(ROOT / "tools" / "validate.py")], ()),
    ("[3] qa_sources.py", [sys.executable, str(ROOT / "tools" / "qa_sources.py"), PREFIX], ()),
    ("[4] audit_shandong_sights.py", [sys.executable, "-I", str(HERE / "audit_shandong_sights.py"), PREFIX], ()),
    ("[5] audit_shandong_ich.py", [sys.executable, "-I", str(HERE / "audit_shandong_ich.py"), PREFIX], ()),
    # needs zhconv to normalise traditional corpus vs simplified entries
    ("[6] audit_shandong_fabrication.py",
     [UV, "run", "--with", "zhconv", "--project", str(ROOT / "tools"), "python", "-I",
      str(HERE / "audit_shandong_fabrication.py"), PREFIX], ()),
    # resolves every people source URL through the Wikipedia API; qa_sources only
    # checks the http prefix, so a 404 article passes it (see audit_shandong_links.py).
    # Must run on the crawl4ai interpreter — urllib/WebFetch are blocked from here.
    ("[6b] audit_shandong_links.py",
     [CRAWL4AI, "-I", str(HERE / "audit_shandong_links.py"), PREFIX], ()),
]
for label, cmd, _ in CHECKS:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
    print(f"{label}: exit={r.returncode}  {tail[0]}")
    if r.returncode != 0:
        fails.append(label)
        print(r.stdout)
        print(r.stderr[-800:])

# 7. review aid, never fatal
r = subprocess.run([sys.executable, "-I", str(HERE / "audit_shandong_content.py"), PREFIX],
                   capture_output=True, text=True, encoding="utf-8")
print(f"[7] audit_shandong_content.py（参考）: exit={r.returncode}")
print(r.stdout)

print("\n结论:", "全部通过" if not fails else f"未通过 — {fails}")
raise SystemExit(1 if fails else 0)
