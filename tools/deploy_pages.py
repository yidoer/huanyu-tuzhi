"""deploy_pages.py — 把站点打包成一份「只有站点该有的文件」再上传到 Cloudflare Pages。

为什么需要这个：`wrangler pages deploy .` 直接传仓库根目录在免费档上会失败。
2026-10-22 那次就是这样撞墙的：

    Error: Pages only supports up to 20,000 files in a deployment for your
    current plan. Ensure you have specified your build output directory correctly.

根目录下的 .git 有 930 MB，加上 node_modules 与 tools/ 的语料缓存，文件数远超上限。
而更糟的一种失败是**静默的**：传上去 6332 个文件全对，但 LICENSE / NOTICE /
docs/ 三份合规文档与 _headers 不在里面——页面底部的许可链接、隐私与服务条款
链接于是全指向不存在的路径。部署会「成功」，只看部署状态永远发现不了。

所以这里做三件事：
  1. 按「站点引用得到的东西」列白名单（git 跟踪 + 排除清单），而不是列黑名单；
  2. 打包后自检：必需文件齐备，且 index/about 里每个站内相对链接都能在打包里
     找到目标——这一条直接对应上面那次静默失败；
  3. 打包用硬链接，6342 个文件不复制 526 MB；上传交给 wrangler。

上传完成后核对实际部署清单是另一件事，`--stage-only` 不涉及。需要时用
Pages API 的 `.../deployments/{id}/files` 拉清单，哈希算法是
blake3(base64(内容) + 扩展名) 的前 32 位（与 wrangler 的 hashFile 相同）。

用法：
    uv run python deploy_pages.py --stage-only     # 只打包到临时目录并自检
    uv run python deploy_pages.py                  # 打包 + 自检 + 上传
    uv run python deploy_pages.py --dry-run        # 打印计划，不写文件
"""
from __future__ import annotations

import argparse
import base64
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = "huanyu-tuzhi"
BRANCH = "master"

# 不上传的东西，逐项都有理由：
#   tools/      数据管线与语料，站点运行时完全用不到（1420 个文件、18 MB 脚本）
#   .github/    CI 配置
#   memory/     本机笔记
#   下面几个根文件是仓库自身的工程文件，不是站点资源：README/CHANGELOG/AGENTS/
#   CLAUDE 讲的是怎么改代码，package*.json 是浏览器回归的依赖，启动.bat 是本机
#   的批处理。它们留在版本库里，但不该出现在读者能打开的 URL 上。
EXCLUDE_PREFIXES = (".github/", "memory/", "tools/")
EXCLUDE_FILES = {
    "AGENTS.md",
    "CLAUDE.md",
    "CHANGELOG.md",
    "README.md",
    ".gitignore",
    "package.json",
    "package-lock.json",
    "启动.bat",
    # 部署手册讲的是本机路径、账号与 wrangler 的坑，给维护者看，不是站点内容。
    # 站内没有任何页面链接它（about.html 只链 docs/数据规范.md），排除不会产生死链。
    "docs/部署-Cloudflare.md",
}

# 站点按相对路径直取、缺了就是静默 404 的关键文件。与 pages.yml 里的
# 「确认运行时依赖没被排除掉」同一份清单，外加合规页面。
REQUIRED = (
    "index.html",
    "about.html",
    "_headers",
    ".nojekyll",
    "LICENSE",
    "LICENSE-CONTENT",
    "NOTICE",
    "docs/隐私政策.md",
    "docs/服务条款.md",
    "docs/联系我们.md",
    "assets/vendor/d3.min.js",
    "assets/vendor/topojson-client.min.js",
    "data/index.json",
    "data/search.json",
    "geo/world-110m.json",
)

# Pages 免费档上限 20,000 个文件；留一点余量，超了就在本地直接报错，
# 而不是上传半小时之后收到一句含糊的远端错误。
FILE_LIMIT = 19_000


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "-c", "core.quotepath=off", "ls-files", "-z"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout
    return sorted(p for p in out.decode("utf-8").split("\0") if p)


def site_files() -> list[str]:
    return [
        p for p in tracked_files()
        if not p.startswith(EXCLUDE_PREFIXES) and p not in EXCLUDE_FILES
    ]


def stage(dest: Path) -> list[str]:
    files = site_files()
    if len(files) > FILE_LIMIT:
        print(f"✗ 待部署 {len(files)} 个文件，超过 Pages 上限 {FILE_LIMIT}；"
              f"先检查是不是把 node_modules 或缓存目录误列进了白名单", file=sys.stderr)
        raise SystemExit(1)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    missing = []
    for rel in files:
        src = ROOT / rel
        if not src.is_file():
            missing.append(rel)
            continue
        dst = dest / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.link(src, dst)   # 硬链接：6344 个文件不复制 526 MB
        except OSError:
            shutil.copy2(src, dst)
    if missing:
        print(f"✗ {len(missing)} 个被 git 跟踪的文件在磁盘上不存在（工作区不完整）：",
              file=sys.stderr)
        for p in missing[:20]:
            print("    " + p, file=sys.stderr)
        raise SystemExit(1)
    return files


def verify_stage(dest: Path) -> None:
    """查「上传后仍会 404」的两类问题，都在本地就能查出来。"""
    problems = []
    for rel in REQUIRED:
        if not (dest / rel).is_file():
            problems.append(f"必需文件不在打包里：{rel}")

    # 页面里所有站内相对链接都必须落在这个目录里。这正是 2026-10-22 那次
    # 「6332 个文件全对、但许可链接全 404」的检查点。
    import re
    for page in ("index.html", "about.html"):
        html = (dest / page).read_text(encoding="utf-8")
        for m in re.finditer(r'(?:href|src)="([^"]+)"', html):
            url = m.group(1)
            if url.startswith(("http://", "https://", "data:", "#", "mailto:")):
                continue
            target = url.split("?")[0].split("#")[0]
            if target and not (dest / target).exists():
                problems.append(f"{page} 引用了不存在的 {target}")

    if problems:
        print(f"✗ 打包自检失败（{len(problems)} 项）：", file=sys.stderr)
        for p in dict.fromkeys(problems):
            print("    " + p, file=sys.stderr)
        raise SystemExit(1)
    print(f"✓ 打包自检通过：{len(REQUIRED)} 个必需文件齐备，"
          f"index/about 的站内链接全部落盘")


def deploy(dest: Path) -> None:
    # 环境里若有 CLOUDFLARE_API_TOKEN，wrangler 会用它覆盖 OAuth 登录态；
    # 本机那个 token 没有 pages:write，会得到一个看不出原因的 403。
    env = {k: v for k, v in os.environ.items() if k != "CLOUDFLARE_API_TOKEN"}
    # Windows 上 npx 是 npx.cmd，subprocess 直接按名字找不到它（WinError 2）。
    # shutil.which 会按 PATHEXT 解析，Linux/macOS 上也一样正确。
    npx = shutil.which("npx")
    if not npx:
        print("✗ 找不到 npx；需要 Node.js（wrangler 通过 npx 运行）", file=sys.stderr)
        raise SystemExit(1)
    cmd = [
        npx, "--yes", "wrangler@4.151.3", "pages", "deploy", str(dest),
        f"--project-name={PROJECT}", f"--branch={BRANCH}",
        # 工作区里常有未提交的改动（本仓库大量产物是生成后直接落盘的）。
        # 不加这个 flag，wrangler 只警告；加上它，部署记录里的 commit 才准确。
        "--commit-dirty=true",
    ]
    print("$ " + " ".join(cmd))
    result = subprocess.run(cmd, cwd=ROOT, env=env)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stage-only", action="store_true",
                    help="只打包并自检，不上传")
    ap.add_argument("--dry-run", action="store_true",
                    help="只列出待部署文件数与体积")
    ap.add_argument("--keep", action="store_true",
                    help="保留临时目录（默认上传后删除）")
    args = ap.parse_args()

    files = site_files()
    total = sum((ROOT / f).stat().st_size for f in files if (ROOT / f).is_file())
    print(f"待部署 {len(files)} 个文件，共 {total / 1e6:.1f} MB")
    if args.dry_run:
        return 0

    dest = Path(tempfile.mkdtemp(prefix="hy_deploy_"))
    try:
        stage(dest)
        verify_stage(dest)
        print(f"暂存目录：{dest}")
        if args.stage_only:
            print("（--stage-only：未上传。本地验证：")
            print(f"  cd {dest} && python -m http.server 8777）")
            return 0
        deploy(dest)
    finally:
        if not args.keep and not args.stage_only and dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
