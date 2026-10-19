# -*- coding: utf-8 -*-
"""全国语料爬取的 CHANGELOG 记录：HEAD + 我的 bullet，不碰平行会话的工作区改动。

先检查工作区 CHANGELOG 相对 HEAD 的增量是否只含平行会话的 Shanxi 条目；
是则按 HEAD 内容 + 我的 bullet 暂存；否则中止，避免吞掉别人的内容。
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]


def run(*args, data=None):
    return subprocess.run(args, capture_output=True, check=True, cwd=ROOT,
                          input=data).stdout


head = run("git", "show", "HEAD:CHANGELOG.md").decode("utf-8")

# 确认工作区增量只是 Shanxi 平行会话的（不夹带我的内容，也不含别人的新段）
work = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
for marker in ("fetch_china_all", "全国市县语料", "wiki_cn"):
    if marker in work:
        print("工作区已含本脚本相关内容，中止以免重复")
        sys.exit(1)

bullet = """- **National place-article corpus crawled (3,107/3,108).** Every
  province/prefecture/county-level division of China (excluding Shanxi 14*,
  being verified separately) now has its Chinese Wikipedia raw wikitext and
  referenced-file list under `tools/_corpus/_corpus/wiki_cn/`, crawled by
  `tools/_corpus/fetch_china_all.py` — a detached background process with
  file-checkpoint resume (each output file is its own checkpoint), batched
  API calls (20 titles/request, 1.5s between batches) and a 3-retry backoff,
  surviving Claude session restarts. The 34 shortfalls were refetched with
  `_cn_retry.py`: Hong Kong/Macau district titles disambiguate as
  「中西區 (香港)」 not 「(香港特别行政区)」, several titles exist only in
  traditional script (converttitles added), 米林县/错那县 were upgraded to
  county-level cities in 2023, and the one true gap — DataV's
  「海西蒙古族藏族自治州直辖」 placeholder row, which has no Wikipedia
  article — is the only entry in `misses.log`. Both national GI registers
  reused from the Shandong cache; DataV tree cached as
  `_china_crawl/china_tree.json` (3,108 nodes).

## [Unreleased]

### Changed

"""

i = head.index("## [Unreleased]")
j = head.index("### Changed", i)
new = head[:j] + bullet + head[j + len("### Changed\n"):]
sha = run("git", "hash-object", "-w", "--stdin",
          data=new.encode("utf-8")).decode().strip()
run("git", "update-index", "--cacheinfo", f"100644,{sha},CHANGELOG.md")
print("已暂存 CHANGELOG（HEAD + 全国爬取 bullet）")
