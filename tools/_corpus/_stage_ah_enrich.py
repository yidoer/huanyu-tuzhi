# -*- coding: utf-8 -*-
"""Anhui enrichment 的选择暂存：只落库我这轮的 people/foods/sources。

平行会话未提交的工作（images/updated/sights/heritage）留在工作区不动：
  - 36 个纯我的文件 → 整文件按工作区内容入库
  - 12 个混合文件 → 他们的字段还原为 HEAD 值后入库
  - 7 个纯他们的文件 → 跳过
  - CHANGELOG → HEAD 内容 + 本轮 bullet（插入 Unreleased/Changed 段首）
  - README → 整文件（HEAD 之后只有我改过）
运行前先跑一次分类核对，输出不一致即退出。
"""
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MY = {"people", "foods", "sources"}


def run(*args, data=None):
    return subprocess.run(args, capture_output=True, check=True,
                          input=data, cwd=ROOT).stdout


def head_json(path):
    return json.loads(run("git", "show", f"HEAD:{path}").decode("utf-8"))


def blob(text):
    return run("git", "hash-object", "-w", "--stdin",
               data=text.encode("utf-8")).decode().strip()


def main():
    status = run("git", "status", "--porcelain", "--", "data/places/34*.json",
                 ).decode("utf-8").split()
    files = sorted({s[3:] if False else p for p in status if p.endswith(".json")})

    mine, theirs, mixed = [], [], {}
    for f in files:
        head, work = head_json(f), json.loads((ROOT / f).read_text(encoding="utf-8"))
        diff = [k for k in set(head) | set(work)
                if json.dumps(head.get(k), ensure_ascii=False, sort_keys=True)
                != json.dumps(work.get(k), ensure_ascii=False, sort_keys=True)]
        m, o = sorted(set(diff) & MY), sorted(set(diff) - MY)
        if o and m:
            mixed[f] = o
        elif o:
            theirs.append(f)
        elif m:
            mine.append(f)
        else:
            print("异常：有 diff 却无字段差异", f)
            sys.exit(1)
    print(f"mine={len(mine)} mixed={len(mixed)} theirs={len(theirs)}")

    idx = []
    for f in mine:
        idx.append((blob((ROOT / f).read_text(encoding="utf-8")), f))
    for f, other in mixed.items():
        work = json.loads((ROOT / f).read_text(encoding="utf-8"))
        head = head_json(f)
        for k in other:                      # 他们的字段还原为 HEAD 值
            if k in head:
                work[k] = head[k]
            else:
                work.pop(k, None)
        idx.append((blob(json.dumps(work, ensure_ascii=False, indent=2) + "\n"), f))

    # CHANGELOG：HEAD 内容 + 我的 bullet 插入 Unreleased 的第一个 Changed 段首
    head_cl = run("git", "show", "HEAD:CHANGELOG.md").decode("utf-8")
    bullet = (HERE / "_changelog_ah_enrich.md").read_text(encoding="utf-8")
    i = head_cl.index("### Changed")
    cl = head_cl[:i] + "### Changed\n\n" + bullet + head_cl[i + len("### Changed\n"):]
    idx.append((blob(cl), "CHANGELOG.md"))

    idx.append((blob((ROOT / "README.md").read_text(encoding="utf-8")), "README.md"))

    # data/index.json：条目内容未变，仅 updated 字段属他们 → 不入库；但若 index
    # 记录了人数等统计则需重建核对——先检查差异
    di = run("git", "diff", "--", "data/index.json").decode("utf-8")
    print("data/index.json diff 行数:", len(di.splitlines()))

    for sha, f in idx:
        run("git", "update-index", "--cacheinfo", f"100644,{sha},{f}")
        print("staged", f)
    print("完成，工作区未触碰。")


if __name__ == "__main__":
    main()
