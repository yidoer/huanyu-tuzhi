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
```

Note: DataV returns HTTP 404 for adcodes with no sub-divisions (e.g. 710000 台湾省);
`fetch_geo.py` treats that as normal and moves on. A leaf entry (a county or district)
therefore cites its **parent** city's `{parent}_full.json` as its S0 boundary source —
that is the file the pipeline actually reads to obtain the leaf's `name` and `center`,
and the leaf's own `{adcode}_full.json` does not exist. Citing the leaf's own `_full.json`
would be a dead link.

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
$UV run --project .. python verify_images.py      # 图片是否存在、授权是否确实自由
```

`audit_ich_coverage.py` 查**漏**（名录有、条目无），`audit_heritage.py` 查**错**
（条目有、名录无或年份不符）。两者方向相反，缺一不可——只查一个方向时，
漏掉的项目看起来和一个本来就没有项目的县一模一样。

`check_sun.cjs` 是 `assets/js/sun.js` 的回归检查（纯数学，不需要浏览器），
用公开的日出日落、二分二至与二十四节气时刻做基准：

```bash
node tools/check_sun.cjs    # 不符即退出码 1
```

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

## Changelog

Keep a Changelog format, English, no emoji, in `CHANGELOG.md`.
