"""_c3233_apply.py — 把气候写入 content_{市4位}*.py 的 CONTENT 字典。

**为什么写字典而不是 JSON**：32/33 省的 data/places/*.json 是
build_province_city.py 的产物，直接改 JSON 会被下次重建覆盖（本仓库已有前车之鉴）。
引擎的 CONTENT 语义是**整字段替换**，所以这里只在某个 adcode 的块里插入/替换
`"climate": {...}` 这一个键，其余键（summary/stats/people…）原样不动。

实现要点（都是被坑出来的）：
  - 用 `ast` 定位 adcode 对应的值节点，再把 (行, UTF-8 列) 换算成**字符偏移**。
    手写花括号配对扫描在本仓库翻过车：字符串里的转义引号会让配对错位，
    结果把文件截断（content_320100.py 曾从 50491 字节被截到 20685）。
  - 以 **bytes** 读入、写出。这些文件是 LF 行尾，`write_text` 在 Windows 上会把
    整份文件转成 CRLF（一次误伤 446 行）。
  - 写完立即重新 parse，核对：adcode 集合没变、其他键集合没变。任何一条不符就
    抛错并保留原文件内容不改。宁可什么都不写，也不能悄悄丢内容。

用法：
    python -I _c3233_apply.py --dry-run
    python -I _c3233_apply.py            # 写入
"""
from __future__ import annotations

import ast
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def offsets(text: str, node: ast.AST) -> tuple[int, int]:
    """(行, UTF-8 列) -> 字符偏移。ast 的 col_offset 以 UTF-8 字节计。"""
    lines = text.splitlines(keepends=True)
    buf = text.encode("utf-8")
    pre = sum(len(l.encode("utf-8")) for l in lines[:node.lineno - 1])
    start = len(buf[:pre + node.col_offset].decode("utf-8"))
    pre_end = sum(len(l.encode("utf-8")) for l in lines[:node.end_lineno - 1])
    end = len(buf[:pre_end + node.end_col_offset].decode("utf-8"))
    return start, end


def content_dict(tree: ast.Module) -> ast.Dict:
    for n in ast.walk(tree):
        if (isinstance(n, ast.Assign) and n.targets
                and getattr(n.targets[0], "id", "") == "CONTENT"
                and isinstance(n.value, ast.Dict)):
            return n.value
    raise SystemExit("找不到 CONTENT 字典")


def keymap(d: ast.Dict) -> dict[str, ast.AST]:
    return {k.value: v for k, v in zip(d.keys, d.values)
            if isinstance(k, ast.Constant) and isinstance(k.value, str)}


def fmt(field: str, value, indent: str) -> str:
    """渲染成字典里的一段（不含尾逗号），缩进对齐该块的既有风格。"""
    if not isinstance(value, dict):
        raise ValueError("fmt 只处理 climate 这类字典值")
    body = json.dumps(value, ensure_ascii=False, indent=4)
    return f'"{field}": ' + body.replace("\n", "\n" + indent)


def apply_field(adcode: str, field: str, value, dry: bool,
                only_if_empty: bool = False) -> str:
    """把 CONTENT[adcode][field] 换成 value（整字段替换），保持文件其余部分逐字节不变。

    field 是 dict 值（climate）；列表字段（people）由 apply_list 处理。
    """
    files = sorted(HERE.glob(f"content_{adcode[:4]}*.py"))
    if len(files) != 1:
        return f"{adcode}: 找到 {len(files)} 个候选文件，跳过"
    path = files[0]
    text = path.read_bytes().decode("utf-8")
    tree = ast.parse(text)
    km = keymap(content_dict(tree))
    if adcode not in km or not isinstance(km[adcode], ast.Dict):
        return f"{adcode}: {path.name} 里没有该 adcode 的字典块，跳过"
    node = km[adcode]
    inner = " " * (node.col_offset + 4)
    keys = keymap(node)

    if field in keys:
        if only_if_empty:
            return f"{adcode}: 已有 {field}，跳过"
        s, e = offsets(text, keys[field])
        rendered = json.dumps(value, ensure_ascii=False, indent=4).replace("\n", "\n" + inner)
        out = text[:s] + rendered + text[e:]
    else:
        s, _ = offsets(text, node)
        nl = text.index("\n", s) + 1
        rendered = json.dumps(value, ensure_ascii=False, indent=4).replace("\n", "\n" + inner)
        out = text[:nl] + inner + f'"{field}": ' + rendered + ",\n" + text[nl:]

    ok, msg = verify(text, out, adcode, field, value)
    if not ok:
        return f"{adcode}: 自检失败，未写入（{msg}）"
    if dry:
        return f"{adcode}: 将写入 {path.name} {field}"
    path.write_bytes(out.encode("utf-8"))
    return f"{adcode}: 写入 {path.name} {field}"


def verify(before: str, after: str, adcode: str, field: str, value) -> tuple[bool, str]:
    """重新 parse 并逐键核对：adcode 集合、其他键集合、写入值，三者都不能变。"""
    try:
        km0 = keymap(content_dict(ast.parse(before)))
        km1 = keymap(content_dict(ast.parse(after)))
        assert set(km0) == set(km1), f"adcode 集合变了：{set(km0) ^ set(km1)}"
        for k, v in km0.items():
            if not isinstance(v, ast.Dict):
                continue
            a, b = set(keymap(v)), set(keymap(km1[k]))
            if k == adcode:
                if a - {field} != b - {field}:
                    raise AssertionError(f"{adcode} 键集合变了：{a ^ b}")
            elif a != b:
                raise AssertionError(f"{k} 键集合变了：{a ^ b}")
        got = ast.literal_eval(keymap(km1[adcode])[field])
        if got != value:
            raise AssertionError(f"{adcode}.{field} 写入值与预期不符")
    except Exception as exc:                       # noqa: BLE001
        return False, str(exc)
    return True, ""


def apply_one(adcode: str, climate: dict, dry: bool, only_if_empty: bool = False) -> str:
    return apply_field(adcode, "climate", climate, dry, only_if_empty)


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    dry = "--dry-run" in args
    # 两份提案：主提案（实测/模板/模型）优先，其后是市域值兜底。
    # 市域值那份用 only_if_empty=True —— 绝不覆盖已经写好的本地实测值。
    plans = []
    for prefix in ("32", "33"):
        plans.append((HERE / f"_climate_prop{prefix}.json", False))
        plans.append((HERE / f"_climate_prop{prefix}b.json", True))
    n = 0
    for path, only_if_empty in plans:
        if not path.exists():
            continue
        prop = json.loads(path.read_text(encoding="utf-8"))
        print(f"--- {path.name}（只为空的 climate 写：{only_if_empty}）")
        for ad, v in sorted(prop.items()):
            print(apply_one(ad, v["climate"], dry, only_if_empty))
            n += 1
    print(f"\n{'[dry-run] ' if dry else ''}{n} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
