# 寰宇图志 · Cloudflare 部署与公开访问

> 最后更新：2026-12-22

本站是纯静态站点，当前**公开托管**在 Cloudflare Pages 上，任何拿到 URL 的人都能
访问。历史上曾用 Cloudflare Access（Zero Trust）给整站加过登录验证；2026-12-22
已删除全部 Access 应用，根域名与预览域名都不再要求登录。下文保留 Access 的配置
步骤，供需要时重新启用。

## 前置

- 一个 Cloudflare 账号（免费即可）。
- `node` 与 `npx`（本仓库的浏览器回归已用到）。
- Cloudflare 认证：`npx wrangler login`（交互式，打开浏览器授权）。

## 一、公开部署到 Pages

站点无构建步骤，但要先打包再传，**不能** `wrangler pages deploy .`：

```bash
cd C:/Users/34748/Documents/寰宇图志/tools
$UV run python deploy_pages.py             # 打包 + 自检 + 上传
$UV run python deploy_pages.py --dry-run   # 只看会传多少个文件
$UV run python deploy_pages.py --stage-only  # 打包到临时目录，不上传
```

`deploy_pages.py` 从 `git ls-files` 出发，排除 `tools/`、`.github/`、`memory/`
与几个仓库工程文件（`README`、`CHANGELOG`、`AGENTS`、`CLAUDE`、`package*.json`、
`启动.bat`，以及本页自己），把剩下 6342 个文件硬链接到一个临时目录再交给
wrangler。打包后它断言两件事：15 个必需文件（站点运行时会取的和合规页）
都在，且 `index.html` / `about.html` 里的每个站内相对链接都能在打包里找到目标。

直接传仓库根目录在免费档上行不通，而且失败方式有两种：

- **响亮的失败**：2026-10-22 实测报
  `Pages only supports up to 20,000 files in a deployment for your current plan`
  ——根目录的 `.git` 有 930 MB，加上 `node_modules/` 与语料缓存，文件数远超上限。
- **静默的失败**：更早一次上传的 6332 个文件全部正确，但 `LICENSE`、
  `LICENSE-CONTENT`、`NOTICE`、`_headers` 与 `docs/` 三份合规页不在里面。
  部署状态是 success，页面底部的许可链接与隐私/条款链接却全指向 404，
  读者点开才发现。`deploy_pages.py` 的自检就是为这一类问题写的。

项目名是 `huanyu-tuzhi`，但线上域名带随机后缀：**`https://huanyu-tuzhi-4z4.pages.dev/`**。
`huanyu-tuzhi.pages.dev` 是另一个无关站点，不要拿它做验收。
每次部署还会得到一个 `https://<hash>.huanyu-tuzhi-4z4.pages.dev` 的预览地址。

站点用 hash 路由 + 相对路径，在根路径与子路径下都能工作
（`tools/check_subpath.cjs` 已覆盖子路径形态）。

GitHub 仓库 <https://github.com/yidoer/huanyu-tuzhi> 每次 push 到 `master`
也会通过 `.github/workflows/pages.yml` 发布一份 GitHub Pages 镜像：
**<https://yidoer.github.io/huanyu-tuzhi/>**（子路径形态）。

上传前建议先在暂存目录上跑一遍浏览器回归，本地通过再传：

```bash
cd <暂存目录> && python -m http.server 8777 &
cd C:/Users/34748/Documents/寰宇图志
node tools/check_25p_render.cjs && node tools/check_lane_images.cjs
```

## 二、登录验证：Cloudflare Access（可选，当前已关闭）

Access 是「谁有资格打开」，不是「内容加密」——授权用户登录后，浏览器仍能
`fetch` 到 `data/places/*.json`。它适合限制「谁能看」，不适合阻止「被授权用户
拿走底层数据」。

**当前状态（2026-12-22 实测）**：不再启用。原先有两个 Self-hosted 应用：
`huanyu-tuzhi`（`huanyu-tuzhi-4z4.pages.dev`）与 `huanyu-tuzhi-wildcard`
（`*.huanyu-tuzhi-4z4.pages.dev`，覆盖每次部署的预览域名），两者均已删除。
账号的 Access 应用列表（`/accounts/{id}/access/apps`）为空；根路径与
`/data/index.json` 直接返回 200，不再 302 到 `cloudflareaccess.com`。
此前（2026-10-22 起）整站曾一律 302 到 `summer-frog-bcd4.cloudflareaccess.com`
的登录页。

如以后要重新加验证，步骤（Dashboard → Zero Trust → Access → Applications → Add）：

1. 选 **Self-hosted**，应用名随意（如 `huanyu-tuzhi`）。
2. 域名填 Pages 的域名 `huanyu-tuzhi-4z4.pages.dev`（或你绑定的自定义域名）。
   **带随机后缀**——填 `huanyu-tuzhi.pages.dev` 保护的是别人的站点。
   预览域名是 `*.huanyu-tuzhi-4z4.pages.dev`，要另外建一个通配应用。
3. 路径填 `/`（整站）。
4. Policy：允许规则用 **Emails** 指定你自己的邮箱，或一个允许的邮箱域名。
5. 验证方式选 **One-time PIN**（发到邮箱的一次性验证码）或已有的 IdP。

配好后，未登录访问会看到 Cloudflare 拦截页；授权邮箱收到验证码即可进入。
Access 按主机名匹配：只建根域名应用时，`<hash>.huanyu-tuzhi-4z4.pages.dev`
这类每次部署新产生的预览域名不会被拦截，需要通配应用覆盖。

## 三、安全基线

`_headers` 已声明 `X-Frame-Options`、`X-Content-Type-Options`、`Referrer-Policy`，
并对 `assets/vendor/` 与 `geo/` 设了缓存。它只作用于静态资产，与 Access 无关。

## 四、常见问题

- **`wrangler` 报 `Failed to automatically retrieve account IDs` /
  `invalid access token`**：环境变量里有个旧的 `CLOUDFLARE_API_TOKEN`，它会
  覆盖 OAuth 登录态，而它本身没有 `pages:write`。本机实测这个 token 能读
  `zones`（所以看起来「有权限」），但对 `/accounts` 与 `/pages/projects`
  一律 403，`wrangler whoami` 于是报成「权限不对或登录过期」，很容易误判成
  要去重新 `wrangler login`——**重新登录也没用**，因为问题出在那个环境变量。
  `deploy_pages.py` 会替子进程剔除它；手工跑 wrangler 时先
  `Remove-Item Env:CLOUDFLARE_API_TOKEN`（bash 用 `env -u CLOUDFLARE_API_TOKEN`）。
- **OAuth token 过期且无法非交互刷新**：`config/default.toml` 里的
  `expiration_time` 过期后，`oauth_token` 直接拿去调 API 会返回
  `Invalid API Token`，但 wrangler 自己会走 refresh token 续期——所以
  「直接 curl 失败」不等于 wrangler 不能用，先跑 `wrangler whoami` 看真实状态。
  真要重新登录，只在交互终端 `npx wrangler login`。
- **要保护「数据」而不只是「谁能看」**：把专有数据拆到带鉴权的 Workers API
  （见仓库 `tools/api.py` 与商业化路线），而不是靠整站 Access。
