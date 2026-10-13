# 寰宇图志

一部**可浏览的地理图志**：从中国河南省起步，逐级下钻到地级市与区县，
记录各地的**名胜、风土、城市布局、历史文化、气候变迁**，最终扩展为覆盖世界的「地图」。

> 项目位置：`C:\Users\34748\Documents\寰宇图志\`（独立项目，独立 git 仓库）

---

## 这是什么

打开网页 → 世界地图 → 点击中国 → 全国 **34 个省级行政区**（省 / 自治区 / 直辖市 / 特别行政区）
→ 点击河南省 → **17 个地级市 + 济源** → 下钻到 **156 个区县**
→ 点任一处即可看到其条目：概况、气候、历史变迁时间轴、城市布局、风土人情、
名胜（标注保护级别）、历史名人、非物质文化遗产、特色饮食、实物图、资料来源。

架构自始即按「**世界 → 国家 → 省 → 市 → 区县**」设计。当前：中国框架（34 省）已建，
**河南、安徽两省已下钻到区县**；世界层为可点击的框架（点击中国进入，其余国家待补充）。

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
| 风土人情 | 72% | 特色饮食 | 60% |
| 气候 | 50% | 别称 | 48% |
| 非物质文化遗产 | 45% | 历史名人 | 35% |
| 实物图 | 35% | | |

安徽 16 个地级市 + 104 个区县均已建条目（`status: 草稿`）：架构与 `sights` /
`heritage` 取自安徽省文化和旅游厅的全国重点文物保护单位名录与国家级非遗名录（S1），
其余字段构建自中文维基百科（S2）。`sights` 合并两级名录 —— 全国重点文物保护单位
215 条与安徽省文物保护单位 733 条（省保总览页的列表节**明确排除**已升国保的项目，
两级正好互补）。比河南低的比例多为**确实无来源**（皖北各县的
维基条目常只有行政区划与人口），同样刻意留空；`sights`/`heritage` 已由
`tools/_corpus/audit_*.py` 双向核对（名录有则条目必有、条目有则名录必有）。
43 个条目附自由授权实物图，均本地化到 `assets/img/` 并经 Commons 复核授权。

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
│   │   └── store.js      # 数据加载与缓存
│   └── img/              # 本地化的实物图
├── data/
│   ├── index.json        # 条目索引（build_index.py 生成）
│   └── places/{adcode}.json   # 每个地点一个 JSON
├── geo/                  # 缓存的行政边界（运行时不再依赖外网）
├── tools/                # 数据管线（Python，uv 管理）
└── docs/数据规范.md       # 字段定义的唯一权威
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
$UV run python validate.py               # 校验所有条目
$UV run python fetch_images.py --all     # 下载实物图到 assets/img/
```

## 数据来源与原则

- **来源必填**：任何事实性内容都必须能追溯到 `sources` 中的一条；没有来源的内容不得作为事实呈现。
- **宁缺毋滥**：不知道的字段留空，**绝不编造**。
- **诚实标注**：`status` 如实标记成熟度——`待补充` / `草稿` / `已核实`。
- 边界数据：中国各级来自 [DataV.GeoAtlas](https://geo.datav.aliyun.com/)（S0），世界来自 [world-atlas](https://www.npmjs.com/package/world-atlas)。
- 图片优先使用自由授权来源（Wikimedia Commons 等），每张登记 `credit` / `license` / `source`。

详见 [`docs/数据规范.md`](docs/数据规范.md)。

## 技术栈

纯静态 HTML/CSS/JS，**无框架、无构建**。
地图用 [D3.js v7](https://d3js.org/) + [topojson-client](https://github.com/topojson/topojson-client)，CDN 引入。

## 许可

内容仅供学习研究；引用第三方文字、图片均已标注出处与授权。
