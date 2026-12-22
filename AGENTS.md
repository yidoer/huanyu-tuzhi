# AGENTS.md — Working contract for 寰宇图志

This file is the contract for any agent (human or AI) working in this repository.
It is written in English to match the repository conventions; user-facing content is Chinese.

## Project

`寰宇图志` is a browsable geographic gazetteer. It starts from Henan Province (河南省),
China, and drills down to prefecture cities and counties, recording each place's
scenic sites, local customs, urban layout, history/culture and climate. The long-term goal
is a world "map" gazetteer. Architecture is `world → country → province → city → county`
from the start; Henan is only the first filled content layer.

## Hard rules

1. **Never fabricate.** If a fact is not verifiable, leave the field empty. A wrong fact is
   worse than a missing one. This mirrors the sibling project `日知录`'s principle.
2. **Sources are mandatory.** Any entry with substantive content MUST have a non-empty
   `sources` array. Every `sight`, `timeline` event, `people` item and `image` carries its
   own `source`. `status: 已核实` requires `sources` and only S1+ sources.
3. **Source tiers.** S0 = authoritative machine data (DataV boundaries, GB adcodes);
   S1 = official/academic (government sites, gazetteers, UNESCO); S2 = reliable secondary
   (official media, museum sites, well-known encyclopedias); S3 = unverified.
   Mark content with S2/S3 sources as `草稿`, never `已核实`.
4. **Images must be freely licensed.** Prefer Wikimedia Commons (CC / public domain).
   Every image records `credit`, `license` and `source` (the file page). If the license is
   unclear, do not include the image.
5. **Do not touch files outside this repository.** This is a standalone project under
   `Documents/`. The sibling projects (`个人网站源码`, `防诈课堂`, `日知录`) must not be
   modified.
6. **The schema is authoritative in `docs/数据规范.md`.** Change the doc first, then the
   template, then record it in `CHANGELOG.md`.
7. **Licensing and attribution.** Every new piece of content MUST carry `sources`, and
   prose adapted from Wikipedia MUST be attributable on the entry page (the 「资料来源」
   section and the `sources` field). Do not add third-party assets or code to the
   repository without updating `NOTICE`. Code is MIT (`LICENSE`); prose and structured
   content are CC BY-SA 4.0 (`LICENSE-CONTENT`); images keep their own licences and are
   never relicensed by the site.

## Structure

```
index.html              single entry, SPA with hash routing
assets/css/style.css    all styles
assets/js/app.js        hash routing + view assembly
assets/js/map.js        D3 map rendering (GeoJSON and TopoJSON)
assets/js/place.js      place entry rendering
assets/js/store.js      data loading and caching
data/index.json         generated index
data/places/{adcode}.json   one JSON per place
geo/                    cached boundary data
tools/                  Python data pipeline (uv)
docs/数据规范.md         authoritative field definitions
```

## Data pipeline

```bash
cd tools
UV=C:/Users/34748/.local/bin/uv.exe
$UV run python fetch_world.py            # world-atlas → geo/world-110m.json
$UV run python fetch_geo.py --henan      # Henan city boundaries → geo/
$UV run python fetch_geo.py --provinces  # all 34 province boundaries → geo/
$UV run python fetch_geo.py --china      # China + provinces + Henan cities
$UV run python new_place.py --adcode X   # skeleton for a new entry
$UV run python new_place.py --all-provinces   # skeletons for all 34 provinces
$UV run python new_place.py --henan-counties  # skeletons for all Henan counties
$UV run python build_index.py            # data/places/ → data/index.json
$UV run python validate.py               # validate all entries (exit 1 on error)
$UV run python fetch_images.py --all     # download images to assets/img/
$UV run python commons_candidates.py --adcode X   # propose free-licensed Commons images for an entry
$UV run python deploy_pages.py           # stage + self-check + upload to Cloudflare Pages
```

`deploy_pages.py` 是唯一该用的部署入口，原因见 `docs/部署-Cloudflare.md`：
`wrangler pages deploy .` 会撞上免费档 20,000 文件上限，而更麻烦的失败是
**静默的**——2026-10-22 那次上传成功、6332 个文件全对，但 11 个合规文件
（`LICENSE`、`NOTICE`、`_headers`、`docs/` 三页）不在里面，页面底部的许可与
隐私链接全是 404。脚本从 `git ls-files` 列白名单，打包后断言必需文件齐备、
`index.html`/`about.html` 的每个站内相对链接都落盘，再上传。

线上域名是 **`https://tuzhi.yidoer.dpdns.org/`**。Pages 默认的
`huanyu-tuzhi-4z4.pages.dev` 与 `*.huanyu-tuzhi-4z4.pages.dev` 预览域名已由
Cloudflare Access 的 deny 策略关闭，不再公开可访问；`huanyu-tuzhi.pages.dev`
不是本项目，不要拿它验收。GitHub Pages 镜像已停用。

Note: DataV returns HTTP 404 for adcodes with no sub-divisions (e.g. 710000 台湾省);
`fetch_geo.py` treats that as normal and moves on. A leaf entry (a county or district)
therefore cites its **parent** city's `{parent}_full.json` as its S0 boundary source —
that is the file the pipeline actually reads to obtain the leaf's `name` and `center`,
and the leaf's own `{adcode}_full.json` does not exist. Citing the leaf's own `_full.json`
would be a dead link.

Taiwan is the one exception: DataV has no 710000 boundary at all, so `geo/710000.json`
(22 county-level units) is generated by `build_taiwan.py` from the Ministry of the
Interior's 直轄市、縣（市）界線 (data.gov.tw dataset 7442, via taiwan-atlas, MIT).
Its adcodes `710001`–`710022` are site-local, ordered by the official 5-digit
COUNTYCODE; the official code is kept in each feature's `countyCode`. See
`docs/数据规范.md`.

Python is managed with `uv` and requires Python >= 3.12 (system Python 3.14 has no
pandas wheels; Anaconda 3.6 is too old).

## Verification

Always run before committing:

```bash
cd tools && $UV run python validate.py && $UV run python build_index.py
$UV run python qa_sources.py          # 补全质量：逐条 source + 字段覆盖率
$UV run python qa_sources.py 4106     # 只看某市（adcode 前缀）
```

`qa_sources.py` 比 `validate.py` 更严：它要求每条 `sights` / `people` /
`timeline` 都带自己的 `source` URL，并打印各字段覆盖率，便于衡量补全进度。

The `tools/_corpus/` audits check the province data against the S1 registers. They need the
cached source pages under `tools/_corpus/_corpus/` (gitignored); without them they cannot run.

```bash
cd tools/_corpus
$UV run --project .. python build_index.py        # 从 S1 名录重建共享索引
$UV run --project .. python audit_ich_coverage.py # 名录里的国家级非遗是否都落到了条目上
$UV run --project .. python audit_heritage.py     # 条目里的国家级非遗是否都真在名录里
$UV run --project .. python audit_new_provinces.py  # 25 个新省的**双向**名录审计
$UV run --project .. python verify_images.py      # 图片是否存在、授权是否确实自由
```

`audit_ich_coverage.py` 查**漏**（名录有、条目无），`audit_heritage.py` 查**错**
（条目有、名录无或年份不符）。两者方向相反，缺一不可——只查一个方向时，
漏掉的项目看起来和一个本来就没有项目的县一模一样。
`audit_new_provinces.py` 对 25 个新省把这两个方向一起做，数据源换成各省的
`_index/{prefix}_nhi_by_county.json` 与 `{prefix}_ich_by_county.json`（引擎落库时
读的同一份），可传省份前缀只查一省：`... audit_new_provinces.py 36 43`。

`tools/check_25p_render.cjs` 是这 25 个新省的浏览器冒烟测试，断言的是用户看得见的
结果（名录名称真的在 DOM 里、分档标注与资料来源段渲染、下钻链路不断、无
pageerror/console.error/失败请求），需要先起 `python -m http.server 8777`：

```bash
node tools/check_25p_render.cjs    # 不符即退出码 1
```

`check_sun.cjs` 是 `assets/js/sun.js` 的回归检查（纯数学，不需要浏览器），
用公开的日出日落、二分二至与二十四节气时刻做基准：

```bash
node tools/check_sun.cjs    # 不符即退出码 1
```

`check_lane_images.cjs` 断言**图片真的渲染出来了**：条目图区确实有 `<img>`，
且每张都解码成功（`naturalWidth > 0`）。只查文件存在是不够的——本仓库两次被
这件事咬到：一次字段名写成 `file` 而 `place.js` 读 `src`（9 张图全是空 `<img>`），
一次 `src` 写成远程 URL 而缩略图取不到（太和县 3 张全 0 宽）。文件都在、字节数
正常、文件头也对，只有渲染结果是错的。

```bash
node tools/check_lane_images.cjs              # 默认抽查 18 个代表条目
node tools/check_lane_images.cjs 510100 46    # 指定 adcode 或省前缀
```

它只加载 `store.js` + `place.js`（取图路径与真实页面一致），因为 `index.html`
从 CDN 引 d3——**本机无外网时 `d3 is not defined`，地图不画、app.js 渲染链中断，
页面上一张图都不会出现**。那是环境的限制，不是项目缺陷；但因此
`check_25p_render.cjs` 与任何「看截图」的验证都会退化成在检查一个没渲染的页面，
故视觉验证以本脚本为准。

Then serve locally and check the drill-down:

```bash
python -m http.server 8777   # from repo root
# http://127.0.0.1:8777/ → world → China → Henan → any city
```

`file://` will not work: `fetch()` of local JSON is blocked by CORS. For humans,
`启动.bat` starts the server and opens the browser in one step; opening
`index.html` directly shows an explanatory message instead of a blank page.

## Verification discipline

Finishing a task is not the same as verifying it. After every change, before reporting it done,
run a **divergent** check: look for what else the change touches, and try to *falsify* your own
claim instead of confirming it. Think one or several steps past the immediate result.

Required steps:

1. **Verify the user-visible outcome, not the internal flag.** A property can be correct while
   the screen is wrong. This repository has been bitten twice by the same trap: a panel with
   `element.hidden = true` still rendered, because a later `.foo { display: flex }` rule
   out-specifies the UA's `[hidden] { display: none }` — and the check that read `.hidden`
   passed while the panel stayed on screen. Assert on `getComputedStyle(el).display`, or on a
   screenshot, never on the attribute alone.
2. **Check the inverse and the boundary.** If it shows when X, check it hides when not X.
   If a drag rotates one way, check the other way. If a layer draws on the globe, check it is
   gone on the flat map and on province/city views. If a value is right for one input, check
   the extreme (pole, solstice, empty, single element).
3. **Ask what else depends on it.** Grep every consumer of a value, class or state you changed.
   A new `hidden` state or a renamed class may leave other readers disagreeing with it.
4. **Prefer a real browser for anything visual.** `python -m http.server 8777` plus Playwright
   (write the script as `.cjs` — ESM `https:` imports fail under Node) for DOM assertions and
   screenshots. Node's `new Function(src)` only proves a file *parses*; it proves nothing about
   behaviour. Also check the browser console and `pageerror` — a silent exception can leave a
   half-drawn screen that still looks plausible.
5. **State what you did not verify.** If a check was skipped, or a case untested, say so plainly
   rather than implying full coverage.

Anything assertable belongs in `tools/` as a repeatable check (`validate.py`, `qa_sources.py`,
and the `tools/_corpus/` audits); a one-off manual look is the fallback, not the goal. When a
manual check finds a defect, that is the signal to add the automated one.

## 并行分工与进度（多 agent 同时在本工作区）

曾经有两个 agent 同时改这个仓库。`tools/_corpus/` 在 `.gitignore` 里，所以给彼此看的
便条写在那个目录中**不会被提交**；跨 agent 的约定与进度摘要放这里，才在版本库里。

当前进度摘要（2026-11-26 复验；上一版为 2026-10-16，详细版见
`tools/_corpus/SYNC_FROM_DEEPS.md`；中国区验收结论见 `docs/验收-中国区.md`）：

- **欧洲区已下钻到市县**（2026-11-26 新增）：44 国 / 1086 个一级政区 /
  5253 个二级政区，461 个 `geo/` 边界文件由 `tools/build_europe.py` 从
  geoBoundaries gbOpen 生成，条目全部落在 `data/places/`。编码方案见
  `docs/数据规范.md` 的「外国政区编码」：一级用 ISO 3166-2（`DE-BY`），
  二级用 `{一级码}-序号`（`DE-BY-014`），序号冻结在
  `tools/_europe_manifest.json`。全站条目数因此变成
  66 国 / 1132 省 / 5772 市 / 2728 县 = 9698 条。
  **不要用 `git clean` 或重跑 `build_europe.py --build` 来「修复」欧洲区**：
  重建会重写 `geo/`（同名单位靠清单序号区分），而内容层（25 国正文）只存在
  条目文件里，`write_place` 只保护「有正文」的条目、纯骨架会被刷新。
  欧洲内容层的分片写在 `tools/_europe_content/`（gitignore），合并入口是
  `tools/merge_europe_content.py`。
- 欧洲区的浏览器验收是 `tools/check_europe_render.cjs`（起 8777 端口后跑）：
  期望值全部从 `data/index.json` 现算，断言板块数 == 下辖条目数、点击改 hash、
  末端浮窗标题 == 索引名、地图不清空、无 pageerror。已知缺口写在脚本的
  `SAMPLE` 注释里（克罗地亚县名、若干一级政区只有官方原名）。
- 欧洲区的**结构+溯源验收**是 `tools/qa_europe.py`（不需要浏览器，跑得快）：
  查层级链、条目与 `geo/` 要素是否一一对应、有正文是否有 sources、逐条
  source、以及按国统计一级政区中文名覆盖率。当前 0 问题。
- **欧洲正文层进度（2026-11-29 第四次补写后，目标是与中国区对齐）**：
  国家 44/44 有正文（summary 100%）；**一级政区 1017/1085（93%）有 summary**、
  93% 有 stats；二级政区 1982/5266（37%）有 summary、21% 有 stats。
  对照中国区：summary 98% / stats 98% / history 84% / layout 98% / sights 81%。
  **政区层面的正文质量已经对齐**——巴伐利亚州条目 4469 字、12 个段落，河南省
  4484 字、11 个段落，同一套渲染（概况／气候／历史文化／历史变迁／城市布局／
  风土人情／名胜／历史名人／行政区划／资料来源）。差距只剩**覆盖率**：
  一级差 5 个百分点，二级差 61 个百分点。
  二级覆盖率低的两个原因，数字是量过的：
  1. **语料缺失**：1580 个二级、67 个一级条目至今仍是拉丁名，因为中文维基
     没有对应条目，而本仓库不音译、不用常识补；合计 1741 条**有中文名但还没写**
     的单位已存进 `tools/_europe_pending.json`，网络恢复后可直接复用清单重跑
     `build_europe_summary.py`（脚本本身幂等，只处理 `has_content` 为假的条目）。
  2. **抓取受限**：本机代理（`127.0.0.1:7897`）多次中断，2026-11-29 晚间
     直接拒绝连接（`WinError 10061`），直连亦超时。补写期间约 550 次抓取失败
     就是这个原因，不是数据取不到。
- **欧洲的「生成层」是这套覆盖率的主要来源，别再重复劳动**：
  `tools/build_europe_summary.py` 抓中文维基条目、取导语、清洗后写入 `summary`
  （并把该条 URL 记进 sources，S2）；`tools/build_europe_stats.py` 再从 summary
  里用正则抽「面积／人口」写进 `stats`。两者都只处理「还没有内容」的条目，
  幂等，可反复跑。**生成层的归属校验不能省**：见下面那条事故记录。
- **生成层最危险的一类错误是「抽到同名异地」**，实测撞过：
  马耳他两个「拉巴特」（马耳他岛与戈佐岛各一个）都被写成**摩洛哥首都拉巴特**，
  因为导语里「首都／城市」这类通名白名单一路放行。同类还有「蒙大拿州」抽到
  美国蒙大拿、「策勒县」抽到新疆策勒、「克莱沃县」抽到卢森堡的州、「罗马人」
  抽到族群条目。现在的闸门是：**国家名或父级政区名必须出现在导语里**，
  通名只能作为「名字出现在前 20 字」时的辅助条件。
  复核工具是 `tools/qa_europe_summary.py`（查未提及所属国、查跨洲错配，
  `--clear` 可清空可疑条目并保留 S0 边界来源）。**它宁可少报也不能误伤**：
  「巴西利卡塔」含「巴西」、「多加纳」含「加纳」、「与美国隔白令海峡相望」是
  正确位置描述、「源自土耳其语」是语源——这些都必须排除，否则会删掉真内容。
- **并行补写的三条纪律**（都是踩出来的，别省）：
  1. 子代理**每写完一个单位就整份落盘一次**，且落盘内容必须包含此前所有条目——
     不落盘就全丢（content-d/content-b/p-esp/q-at/q-gr/q-vienna 都整批丢过）。
  2. 同一单位只能由一条 lane 写。重复派发会让两个片段写同一个 adcode，
     按文件名排序后者**静默覆盖**前者。`tools/dedupe_fragments.py` 按信息量
     保留较优版本并去重；`merge_europe_content.py` 现在也会告警重叠。
  3. 片段是派生字段的**唯一真相**：子代理删掉某条内容后，条目里那条还在
     （合并只做并集）。`tools/resync_europe.py` 按片段整体重算列表字段，
     并保留骨架的 S0 边界来源。
- **欧洲名字的三道闸门**：`build_europe.py` 的 `NAME_FIX`（每条覆盖名都用
  zh.wikipedia API 验过标题真实存在）、`tools/apply_name_fix.py`（把 `NAME_FIX`
  应用到**已有正文**的条目——`write_place` 只刷新纯骨架，名字改了也落不下去）、
  以及 `qa_europe.py` 里查乱码（`Ã`/`Â`）与同国重名。
- 行政区划骨架**完备**：34 省 / 475 市 / 2728 县 / 1 国 = 3238 条，adcode 与 geo/ 齐全。
- 名录层**完备**：含全国重点文物保护单位（`sights`）2196 条、含国家级非遗（`heritage`）
  1583 条；22 省双向审计**漏落 0 项**。注意这两个数字容易记反：
  2196 是国保，1583 是非遗。
- **双向审计的「可疑」不再是 0，而是 13 项**（2026-11-26 实测）。这 13 项
  **全部不是编造**，逐条查过：合并写法（一条塞 5 处国保）、别名、层级归属
  （条目把国保写在区县、名录挂在市桶）。审计**故意不放宽到全省比对**——
  放宽会把「万凤塔错挂富县」那类真错误藏起来，而验收正是靠严格比对抓到的。
  验收同时改正了 4 条真错误（安国寺降级、富县并条含万凤塔、子长市重复登记、
  河北詹天佑），详见 `docs/验收-中国区.md` §4。
- **正文层 3238/3238 全覆盖**（summary 简繁港澳台全部就位；河南 175/175、
  山东 153/153、广东 144/144、山西 129/129、湖北 117/117、江苏 109/109、
  浙江 102/102、福建 94/94、陕西 118/118……34 省无一省缺正文；港澳 SAR 19+9
  条按市辖区/堂区各就各位）。layout 达河南基准的 98–100%（除个别语料缺章节），
  climate 除 4 省 87–93% 外全 100%。全部内容逐条溯源该条目自己的中文维基
  语料（`tools/_corpus/_corpus/wiki_cn/`），生成层 + 人工层双层结构。
- 图片 974/3238（30%）。
- 台湾 22/22（`710001`–`710022`，6 直辖市、3 市、13 县）——边界由
  `build_taiwan.py` 从内政部 1:10000 界线生成，可下钻；条目目前是骨架
  （status 待补充，admin 列出了各乡镇市区，来源 S0）。

分工遗留的边界：原「25 省 lane」的前缀是
`11 12 13 15 21 22 23 31 36 43 45 46 50 51 52 53 54 61 62 63 64 65 71 81 82`；
其余（`14 32 33 34 35 37 41 42 44`）由另一方负责。规矩来自两次真实事故：
不整体重写 `content_*.py` / `data/places/*.json`（先 Read 再 Edit）、
一个字典文件只由一个 agent 写（按 adcode 前 4 位切分）、改字典必须重跑引擎。

## Changelog

Keep a Changelog format, English, no emoji, in `CHANGELOG.md`.
