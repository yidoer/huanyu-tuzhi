"""provenance.py — 为 data/places/*.json 生成可复核的溯源清单。

data/places/*.json 本身不记录「哪个脚本生成的」。本脚本按仓库里**已有的约定**
反推，不另发明命名规则：

  - 生成器：build_province_city.py 的 load_content() 用
    `content_{city[:4]}*.py` 取字典，再按 CONTENT 的键取条目。因此对任一条目，
    候选文件是该条目 adcode 前 4 位命中的 content 文件；再解析 AST，只保留
    确实声明了该 adcode 且字典非空的文件（空字典是撤销政区的有意占位）。
  - 语料：只记录文件名里带 adcode 的原始语料（`{adcode}_...` / `{adcode}.*`），
    这类对应没有歧义；按地名命名的 wiki 语料可能重名，故不猜测。
    _replaced / _bak* / _tmp* 是被替换或临时的副本，不计入。
  - 指纹：对条目 JSON 的规范化文本求 sha256，用来发现「条目变了但清单没更新」。

原始语料（tools/_corpus/_corpus/）不入库。新克隆上目录不存在时，本脚本生成的
corpus 字段为空；`--check` 会相应跳过 corpus 字段的比对，只校验可根据仓库文件
复现的指纹与生成器。

输出是确定性的：条目按 adcode 排序、键按字典序、不含时间戳。

用法：
    uv run python tools/provenance.py            # 生成 tools/provenance.json
    uv run python tools/provenance.py --check    # 校验清单是否过期（CI 用）
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PLACES = ROOT / "data" / "places"
CORPUS = HERE / "_corpus"
RAW = CORPUS / "_corpus"
OUT = HERE / "provenance.json"

# 原始语料中属于历史副本的目录，不作为「生成时使用了哪份语料」的证据。
SKIP_RAW_DIRS = ("_replaced", "_bak", "_backup", "_tmp")


def canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def fingerprint(obj: object) -> str:
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def content_keys(path: Path) -> set[str] | None:
    """content_*.py 顶层 CONTENT 字典里非空的 adcode 键。

    返回 None 表示解析失败（调用方会报告并跳过该文件）。只看模块顶层：
    引擎用 getattr(module, "CONTENT") 取值，函数里嵌套的同名变量不会被读取。
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        print(f"  ! 语法错误 {path.name}:{e.lineno} {e.msg}", file=sys.stderr)
        return None
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "CONTENT"
                   for t in node.targets):
            continue
        if not isinstance(node.value, ast.Dict):
            continue
        keys = set()
        for k, v in zip(node.value.keys, node.value.values):
            if not isinstance(k, ast.Constant):
                continue
            # 空字典是已撤销政区的占位，没有内容可归因。
            if isinstance(v, ast.Dict) and not v.keys:
                continue
            keys.add(str(k.value))
        return keys
    return set()


def generator_map() -> dict[str, list[str]]:
    """{adcode: [content 文件名]}，只收根目录的 content_*.py。"""
    out: dict[str, list[str]] = {}
    for p in sorted(CORPUS.glob("content_*.py")):
        for ad in content_keys(p) or ():
            out.setdefault(ad, []).append(p.name)
    for v in out.values():
        v.sort()
    return out


def corpus_index() -> dict[str, list[dict]]:
    """{adcode: [{path, bytes, sha256}]}，一次遍历语料目录建好。

    文件名前缀（`_` 或 `.` 之前）就是 adcode：`{adcode}_{name}.txt`、
    `{adcode}.txt`。只认这种无歧义的前缀，不按地名猜。
    """
    out: dict[str, list[dict]] = {}
    if not RAW.is_dir():
        return out
    for p in sorted(RAW.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(RAW)
        if rel.parts and rel.parts[0].startswith(SKIP_RAW_DIRS):
            continue
        prefix = re.split(r"[_.]", p.name, maxsplit=1)[0]
        if not (prefix.isdigit() and 3 <= len(prefix) <= 6):
            continue
        out.setdefault(prefix, []).append({
            "path": p.relative_to(ROOT).as_posix(),
            "bytes": p.stat().st_size,
            "sha256": sha256_file(p),
        })
    for v in out.values():
        v.sort(key=lambda x: x["path"])
    return out


def build() -> tuple[dict, int, int]:
    """→ (清单, 未推断出生成器的条目数, 语料文件数)。"""
    gen = generator_map()
    corpus_by_ad = corpus_index()
    entries = []
    no_gen = 0
    n_corpus = 0

    for f in sorted(PLACES.glob("*.json")):
        o = json.loads(f.read_text(encoding="utf-8"))
        ad = str(o.get("adcode") or f.stem)
        # 引擎按前 4 位选文件；再按 CONTENT 键确认该文件确实包含这一条。
        generators = [name for name in gen.get(ad, [])
                      if name.startswith(f"content_{ad[:4]}")]
        corpus = corpus_by_ad.get(ad, [])
        if not generators:
            no_gen += 1
        n_corpus += len(corpus)
        entries.append({
            "adcode": ad,
            "name": o.get("name") or "",
            "fingerprint": fingerprint(o),
            "generators": generators,
            "corpus": corpus,
        })

    entries.sort(key=lambda e: e["adcode"])
    payload = {
        "version": 1,
        # 指纹口径写进产物，避免以后换算法时读者只能猜。
        "fingerprint_algorithm": "sha256(canonical_json)",
        "corpus_root": "tools/_corpus/_corpus",
        "places": entries,
    }
    return payload, no_gen, n_corpus


def dumps(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def strip_corpus(payload: dict) -> dict:
    """把 corpus 字段清空，用于原始语料缺席时的 --check。"""
    out = json.loads(json.dumps(payload))
    for e in out.get("places", []):
        e["corpus"] = []
    return out


def main() -> int:
    check = "--check" in sys.argv[1:]
    payload, no_gen, n_corpus = build()
    text = dumps(payload)
    n = len(payload["places"])
    pct = 100 * no_gen / n if n else 0

    if check:
        if not OUT.exists():
            print(f"✗ {OUT.relative_to(ROOT)} 不存在，请先运行 provenance.py",
                  file=sys.stderr)
            return 1
        try:
            stored = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"✗ {OUT.relative_to(ROOT)} 无法解析: {e}", file=sys.stderr)
            return 1
        if RAW.is_dir():
            if stored != payload:
                print(f"✗ {OUT.relative_to(ROOT)} 与 data/places/ 不一致，"
                      "请重新运行 provenance.py 并提交产物", file=sys.stderr)
                return 1
            print(f"✓ {OUT.relative_to(ROOT)} 已是最新（{n} 条目 / "
                  f"{n - no_gen} 可推断生成器 / {n_corpus} 语料文件）")
        else:
            # 新克隆 / CI 没有原始语料：corpus 无法复算，只校验其余字段。
            if strip_corpus(stored) != payload:
                print(f"✗ {OUT.relative_to(ROOT)} 的指纹或生成器已过期，"
                      "请重新运行 provenance.py 并提交产物", file=sys.stderr)
                return 1
            print(f"✓ {OUT.relative_to(ROOT)} 已是最新（{n} 条目 / "
                  f"{n - no_gen} 可推断生成器；原始语料目录不存在，"
                  "跳过 corpus 字段）")
        return 0

    if n_corpus == 0:
        print("  ! 原始语料目录不存在或没有可对应的文件，corpus 字段将为空",
              file=sys.stderr)

    OUT.write_text(text, encoding="utf-8")
    kb = len(text.encode("utf-8")) / 1024
    print(f"✓ {n} 条目 · {n - no_gen} 可推断生成器 · {n_corpus} 语料文件 → "
          f"{OUT.relative_to(ROOT)}（{kb:.0f} KB）")
    print(f"  未推断出生成器 {no_gen} 条（{pct:.1f}%）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
