"""One-command verification for the Anhui pass.

Chains every check that must pass before Anhui is reported done, and exits
nonzero on the first failure, so "done" is a command and not a claim:

  1. protected-content drift   sights/heritage/center/… unchanged since the
                               pre-enrichment snapshot (_pre_anhui_snapshot.json)
  2. validate.py               whole dataset schema/consistency
  3. qa_sources.py             per-item sources + field coverage (Anhui)
  4. audit_shengbao.py         省保 register -> sights (the parser is generic,
                               keyed by the 安徽省文物保护单位 wiki page)
  5a. audit_ich_coverage.py    national ICH, register -> entries (omissions)
  5b. audit_heritage.py        national ICH, entries -> register (fabrications)
  5c. audit_anhui_ich.py       Anhui's own ihchina S1 register, both directions
  6. audit_anhui_fabrication.py  people/foods traceable to corpus or register
  6b. audit_anhui_links.py     every people source URL resolves on Wikipedia

Usage: uv run --project .. python -I verify_anhui.py [adcode-prefix]
"""
import hashlib, json, pathlib, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PLACES = ROOT / "data" / "places"
SNAP = HERE / "_pre_anhui_snapshot.json"
PREFIX = sys.argv[1] if len(sys.argv) > 1 else "34"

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
                                      "center", "districts", "sights", "heritage")}
        h = hashlib.sha256(json.dumps(keep, ensure_ascii=False,
                                      sort_keys=True).encode()).hexdigest()[:16]
        if h != man[ad]:
            drift.append(f"{ad} {d['name']}")
    print(f"[1] 受保护字段漂移: {len(drift)}" + (f" — {drift}" if drift else ""))
    if drift:
        fails.append("受保护字段（sights/heritage/center/districts…）被改动")
else:
    print("[1] 无快照，跳过漂移检查")

# 2–6b. external checks
UV = "C:/Users/34748/.local/bin/uv.exe"
# 本机唯一能出网到维基的 Python（urllib/WebFetch 被墙），供 [6b] 用
CRAWL4AI = "D:/crawl4ai/.venv/Scripts/python.exe"
CHECKS = [
    ("[2] validate.py", [sys.executable, str(ROOT / "tools" / "validate.py")], ()),
    ("[3] qa_sources.py", [sys.executable, str(ROOT / "tools" / "qa_sources.py"), PREFIX], ()),
    # 安徽的省保名录审计：解析 _corpus/wiki/安徽省文物保护单位.wiki 的 ==列表== 节
    # （注意该脚本虽名为 shengbao，实为通用；此处按 adcode 前缀过滤）
    ("[4] audit_shengbao.py",
     [sys.executable, str(HERE / "audit_shengbao.py"), PREFIX], ()),
    # 国家级非遗双向核对。audit_ich_coverage.py 要 `import build_index`（同目录兄弟
    # 模块），故**不能**加 -I —— 隔离模式会把脚本目录移出 sys.path。
    # 注意 [5a]/[5b] 的名录页是湖北的（ihchina 之前，湖北用文旅厅 HTML，硬编码），
    # 无前缀时它们审的是 42*；安徽自己的 ihchina S1 名录由 [5c] 双向核对。
    ("[5a] audit_ich_coverage.py",
     [sys.executable, str(HERE / "audit_ich_coverage.py")], ()),
    ("[5b] audit_heritage.py",
     [sys.executable, "-I", str(HERE / "audit_heritage.py")], ()),
    ("[5c] audit_anhui_ich.py",
     [sys.executable, "-I", str(HERE / "audit_anhui_ich.py"), PREFIX], ()),
    # needs zhconv to normalise traditional corpus vs simplified entries
    ("[6] audit_anhui_fabrication.py",
     [UV, "run", "--with", "zhconv", "--project", str(ROOT / "tools"), "python", "-I",
      str(HERE / "audit_anhui_fabrication.py"), PREFIX], ()),
    # resolves every people source URL through the Wikipedia API; qa_sources only
    # checks the http prefix, so a 404 article passes it (see audit_anhui_links.py).
    # Must run on the crawl4ai interpreter — urllib/WebFetch are blocked from here.
    ("[6b] audit_anhui_links.py",
     [CRAWL4AI, "-I", str(HERE / "audit_anhui_links.py"), PREFIX], ()),
]

for label, cmd, _ in CHECKS:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    tail = (r.stdout or "").strip().splitlines()[-1:] or [""]
    print(f"{label}: exit={r.returncode}  {tail[0]}")
    if r.returncode != 0:
        fails.append(label)
        print(r.stdout)
        print(r.stderr[-800:])

print("\n结论:", "全部通过" if not fails else f"未通过 — {fails}")
raise SystemExit(1 if fails else 0)
