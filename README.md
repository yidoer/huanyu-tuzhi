# 寰宇图志

一部**可浏览的地理图志**：从中国河南省起步，逐级下钻到地级市与区县，
记录各地的**名胜、风土、城市布局、历史文化、气候变迁**，最终扩展为覆盖世界的「地图」。

> 在线访问：<https://huanyu-tuzhi-4z4.pages.dev/>（Cloudflare Pages）
> · GitHub Pages 镜像：<https://yidoer.github.io/huanyu-tuzhi/>
> · 源码：<https://github.com/yidoer/huanyu-tuzhi>

---

## 这是什么

打开网页 → 世界地图 → 点击中国 → 全国 **34 个省级行政区**（省 / 自治区 / 直辖市 / 特别行政区）
→ 点击河南省 → **17 个地级市 + 济源** → 下钻到 **156 个区县**
→ 点任一处即可看到其条目：概况、气候、历史变迁时间轴、城市布局、风土人情、
名胜（标注保护级别）、历史名人、非物质文化遗产、特色饮食、实物图、资料来源。

架构自始即按「**世界 → 国家 → 省 → 市 → 区县**」设计。当前：中国框架（34 省）已建，
**河南、安徽、山东三省已下钻到区县**；世界层为可点击的框架（点击中国进入，其余国家待补充）。

### 数据完备度（河南 174 个市/县条目）

| 字段 | 覆盖 | 字段 | 覆盖 |
|---|---|---|---|
| 名胜 | 100% | 历史文化 | 99% |
| 历史变迁 | 98% | 城市布局 | 97% |
| 气候 | 91% | 实物图 | 89% |
| 风土人情 | 85% | 历史名人 | 84% |
| 特色饮食 | 77% | 非物质文化遗产 | 72% |
| 别称 | 52% | | |

18 个地级市字段齐全；区县仍有空缺，且**空缺是刻意的**——查不到可靠来源就留空，
绝不编造（见 [AGENTS.md](AGENTS.md) 的铁律）。补全进度可用 `tools/qa_sources.py` 度量。

### 数据完备度（安徽 120 个市/县条目）

| 字段 | 覆盖 | 字段 | 覆盖 |
|---|---|---|---|
| 名胜 | 98% | 历史文化 | 96% |
| 历史变迁 | 95% | 城市布局 | 91% |
| 风土人情 | 72% | 特色饮食 | 61% |
| 气候 | 50% | 别称 | 48% |
| 非物质文化遗产 | 45% | 历史名人 | 57% |
| 实物图 | 35% | | |

安徽 16 个地级市 + 104 个区县均已建条目（`status: 草稿`）：架构与 `sights` /
`heritage` 取自安徽省文化和旅游厅的全国重点文物保护单位名录与国家级非遗名录（S1），
其余字段构建自中文维基百科（S2）。`sights` 合并两级名录 —— 全国重点文物保护单位
215 条与安徽省文物保护单位 733 条（省保总览页的列表节**明确排除**已升国保的项目，
两级正好互补）。`历史名人` 后来由 Category:安徽各地人物分类 补足 —— 58 个
Category:<地名>人 共 3226 篇人物条目，逐篇按首段自述籍贯准入（科举寄籍
「<本地>籍，<他处>人」只收落「人」于本地者，两类写法都识别），净增 209 人；
`特色饮食` 补入两张全国地理标志登记表的安徽节（剔除灵璧石、霍邱柳编两个
非饮食项）与 Category:安徽小吃/徽菜 的 9 道菜。比河南低的比例多为**确实无来源**
（皖北各县的维基条目常只有行政区划与人口），同样刻意留空；`sights`/`heritage` 已由
`tools/_corpus/audit_*.py` 双向核对（名录有则条目必有、条目有则名录必有），
名人/饮食另有失效链接审计（`converttitles=1` 修正繁简标题误判后 0 失效）与
编造审计，链条见 `tools/_corpus/verify_anhui.py`（8 项检查，全部通过）。
43 个条目附自由授权实物图，均本地化到 `assets/img/` 并经 Commons 复核授权。

### 数据完备度（山东 152 个市/县条目）

| 字段 | 覆盖 | 字段 | 覆盖 |
|---|---|---|---|
| 名胜 | 99% | 城市布局 | 97% |
| 气候 | 92% | 历史文化 | 92% |
| 历史变迁 | 89% | 别称 | 75% |
| 风土人情 | 67% | 历史名人 | 58% |
| 非物质文化遗产 | 54% | 特色饮食 | 50% |
| 实物图 | 25% | | |

山东 16 个地级市 + 136 个区县均已建条目（`status: 草稿`）。`sights` 合并两级名录 ——
全国重点文物保护单位 239 条（S1）与山东省文物保护单位 1745 条（S2，取自 16 个
`Template_<市>境内的山东省文物保护单位` 导航框）。与安徽的省保总览页不同，这些导航框
**大多不含**已升国保的项目，两级同样互补。`heritage` 取自中国非物质文化遗产网
（S1，ihchina.cn）的国家级项目名录，186 条落在 83 个条目上；申报地区代码停在公布时的
行政区划，故按省民政厅撤并记录逐条映射（莱芜市 371200 → 济南市、章丘市 → 章丘区、
蓬莱市 + 长岛县 → 蓬莱区 等）。其余字段构建自中文维基百科（S2）。

`people`/`foods` 曾因「各县维基条目的『名人』节常只是一句 `{{Category see also}}`」而
偏低。后补入四个信源，逐条留痕：**① `Category:<地名>人` 分类成员**（取该地条目所指分类，
只收「本人条目首段自述籍贯、且非近现代、非寄居/祖籍他处」者，如高密郑玄、临沂王羲之、
东平罗贯中）；**② 《中国地理标志产品保护列表》（国家知识产权局）与
《中国农产品地理标志登记列表》（农业部）** 两张产地登记表（龙口粉丝、莱阳梨、峄城石榴、
章丘大葱…）；**③ `Category:山东小吃`/`鲁菜`** 菜品条目（周村烧饼、滕州菜煎饼、潍坊朝天锅…）。
`山东省非遗名录` 无可达登记表（省文旅厅页 404），如实未用。`sights`/`heritage` 由
`tools/_corpus/audit_shandong_*.py` 双向核对；`people`/`foods` 另有一道回溯检查
（`audit_shandong_fabrication.py`），它对繁简（孫瑛/孙瑛）与 wiki 链接
（`泰山[[赤灵芝]]`）都做归一，避免把有据的内容误判为无源。

### 数据完备度（湖北 116 个市/县条目）

| 字段 | 覆盖 | 字段 | 覆盖 |
|---|---|---|---|
| 城市布局 | 100% | 历史变迁 | 99% |
| 历史 | 99% | 名胜 | 96% |
| 风土人情 | 76% | 历史名人 | 70% |
| 非物质文化遗产 | 62% | 别称 | 54% |
| 特色饮食 | 50% | 实物图 | 42% |
| 气候 | 37% | | |

湖北 1 个省 + 13 个地级市（含恩施州）+ 3 个省直管市 + 神农架林区 + 99 个区县均已建条目
（`status: 草稿`）。`heritage` 取自湖北省文化和旅游厅的国家级非遗名录（S1），`sights`
合并全国重点文物保护单位与湖北省文物保护单位两级名录，两者均由 `tools/_corpus/` 的
`audit_ich_coverage.py` / `audit_heritage.py` / `audit_shengbao.py` 双向核对。其余字段
构建自中文维基百科（S2）。

湖北语料比山东**薄得多**（中位 1132 字 vs 山东 3084 字），县级维基条目常只有行政区划、
人口与交通三节，连「名人」节都没有——故 `气候`（37%）与 `别称`（54%）多数确无来源，
如实留空。本轮按山东的四源方法补 `people`/`foods`（58%→70%、42%→50%）：
**① `Category:<地名>人` 分类成员**（如江夏熊廷弼、荆州岑参、洪湖陈友谅、鹤峰容美土司
田舜年）；**② 两张全国地理标志登记表**（房县黑木耳、秭归脐橙、罗田板栗、恩施玉露…）；
**③ `Category:湖北小吃`/`鄂菜`** 菜品条目（早堂面、顶顶糕、萝卜饺子…）。
准入比山东更严：科举**寄籍**者（籍在本地、本人却是外县/外省人，如「竹山縣籍，江西南昌縣
人」）一律不收，共剔 10 人。`people`/`foods` 由 `audit_hubei_fabrication.py` 回溯核对——
湖北语料常无名人节，故「语料未载但自带本人条目 source」记为参考而非硬性问题，
硬性问题只留「既无语料又无 source」；`audit_hubei_links.py` 另核 264 个 source 标题
是否真在维基上（0 个失效）。

## 快速开始

**最简单：双击 `启动.bat`** —— 自动开好服务器并打开浏览器。

或者手动：

```bash
# 起本地服务（file:// 下 fetch 会被 CORS 拦截，必须用 http）
cd C:/Users/34748/Documents/寰宇图志
python -m http.server 8777
# 浏览器打开 http://127.0.0.1:8777/
```

> 直接双击 `index.html`（`file://`）会看到一片空白——浏览器禁止网页读取本地 JSON。
> 这不是故障；用上面的方式即可。若误用 `file://` 打开，页面会给出提示。

## 目录结构

```
寰宇图志/
├── index.html            # 唯一入口页（SPA，hash 路由）
├── 启动.bat              # 一键启动本地服务器并打开浏览器
├── assets/
│   ├── css/style.css     # 全站样式（深色/浅色自适应）
│   ├── js/
│   │   ├── app.js        # hash 路由 + 页面装配
│   │   ├── map.js        # D3 地图渲染（GeoJSON/TopoJSON 通用）
│   │   ├── place.js      # 地点条目渲染
│   │   ├── search.js     # 站内检索浮层（Ctrl/Cmd+K）
│   │   └── store.js      # 数据加载与缓存
│   ├── vendor/           # d3 / topojson-client / three.js（随仓库分发，ISC / MIT）
│   └── img/              # 本地化的实物图
├── data/
│   ├── index.json        # 条目索引（build_index.py 生成）
│   ├── search.json       # 检索索引（build_search.py 生成，首次检索时懒加载）
│   └── places/{adcode}.json   # 每个地点一个 JSON
├── geo/                  # 缓存的行政边界（运行时不再依赖外网）
├── tools/                # 数据管线（Python，uv 管理）
│   └── provenance.json   # 逐条目的「生成器 + 语料」溯源清单（provenance.py 生成）
└── docs/
    ├── 数据规范.md        # 字段定义的唯一权威
    └── 溯源.md            # 哪些能重建、哪些只留清单
```

## 数据管线

```bash
cd tools
UV=C:/Users/34748/.local/bin/uv.exe

$UV run python fetch_world.py            # 世界边界 → geo/world-110m.json
$UV run python fetch_geo.py --china      # 中国 + 34 省 + 河南各市边界 → geo/
$UV run python new_place.py --all-provinces   # 34 个省级行政区骨架
$UV run python new_place.py --henan-counties  # 河南 156 个区县骨架
$UV run python new_place.py --adcode 410300   # 单个新条目骨架
$UV run python build_index.py            # 扫描 data/places/ → data/index.json
$UV run python build_search.py           # 生成检索索引 data/search.json
$UV run python provenance.py             # 生成溯源清单 tools/provenance.json
$UV run python validate.py               # 校验所有条目
$UV run python check_deployable.py       # 站点引用的文件是否都在、且都已入库
$UV run python fetch_images.py --all     # 下载实物图到 assets/img/
```

改了 `data/places/` 之后，`build_index.py`、`build_search.py`、`provenance.py`
三者都要重跑——CI 用它们的 `--check` 模式判定产物是否过期，漏跑会直接红。
能重建什么、哪些只留有清单，见 [`docs/溯源.md`](docs/溯源.md)。

## 数据来源与原则

- **来源必填**：任何事实性内容都必须能追溯到 `sources` 中的一条；没有来源的内容不得作为事实呈现。
- **宁缺毋滥**：不知道的字段留空，**绝不编造**。
- **诚实标注**：`status` 如实标记成熟度——`待补充` / `草稿` / `已核实`。
- 边界数据：中国各级来自 [DataV.GeoAtlas](https://geo.datav.aliyun.com/)（S0），世界来自 [world-atlas](https://www.npmjs.com/package/world-atlas)。
- 图片优先使用自由授权来源（Wikimedia Commons 等），每张登记 `credit` / `license` / `source`。
- 正文层是对中文维基百科等来源的**改编**（改写、压缩、结构化），逐条署名见条目的 `sources` 与「资料来源」段。

详见 [`docs/数据规范.md`](docs/数据规范.md)。

## 技术栈

纯静态 HTML/CSS/JS，**无框架、无构建**。
地图用 [D3.js v7](https://d3js.org/) + [topojson-client](https://github.com/topojson/topojson-client)，
城市立体视图用 [three.js](https://threejs.org/)。三者都随仓库分发在 `assets/vendor/`
（ISC / MIT），运行时**不向任何 CDN 取东西**——静态站点不该把可用性押在第三方网络上。

## 许可

本站的代码、文字与图片适用不同的许可：

- **代码**（HTML / CSS / JavaScript 与 `tools/` 脚本）：MIT，见 [LICENSE](LICENSE)。
- **正文与结构化内容**（`data/places/`、`data/*.json`、`docs/`）：CC BY-SA 4.0，见 [LICENSE-CONTENT](LICENSE-CONTENT)。
- **图片**：不适用上述内容许可，每张图沿用 Wikimedia Commons 上的原始许可；逐图记录在条目的 `images[]`（`credit` / `license` / `source`），未标注授权的图片不得复用。

本站正文是对中文维基百科等来源的**改编**（改写、压缩、结构化），不是原文照搬，因此按
CC BY-SA 4.0 相同方式共享；每条来源记录在条目页「资料来源」段与 `sources` 字段里。
行政边界、地势底图、OpenStreetMap 城市 3D 数据与 three.js 等第三方素材的署名与条款
见 [NOTICE](NOTICE)。其中 DataV 边界数据在来源页标注为「仅供学习交流使用」，图片与第三方素材
不因本站的许可而改变其原有条款。
