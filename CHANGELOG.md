# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `tools/qa_sources.py`: a stricter complement to `validate.py`. It requires a
  per-item `source` URL on every `sights` / `people` / `timeline` entry and
  prints field-by-field coverage across the Henan city/county entries, so
  enrichment progress is measurable rather than anecdotal.

- **National place-article corpus crawled (3,107/3,108).** Every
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


- **Anhui (34) enriched from three further sources.** The corpus-only passes left
  `people` 35% and `foods` 60%; the same category/register method used for Hubei
  and Shandong was applied to Anhui, each item keeping its own provenance.
  - **`Category:<地名>人` (Wikipedia category API).** 58
    `Category:<地名>人` categories resolved through the category API to 3,226
    person articles; each is admitted only when their *own* article's lead names
    that place, they are pre-1912, and they are not a 寄居/祖籍-elsewhere case.
    The 科举寄籍 test keys on the `<本地>籍，<他处>人` contrast (both word orders)
    rather than a "place immediately before 人" rule, which would drop local
    officeholders whose leads give a military registration elsewhere (張一霽,
    曹元, 王道增 — natives kept). 209 people were added across 46 entries
    (包拯/刘铭传 at 合肥市, 曹操 at 亳州市, 胡雪岩 at 绩溪县 …).
    Register: `_index/anhui_people_by_category.json`.
  - **《中国地理标志产品保护列表》(国家知识产权局) and 《中国农产品地理标志
    登记列表》(农业部)** — the two national registers' Anhui sections, parsed by
    the same section() that handles both register layouts; 5 products were
    anchored to their county (黄山贡菊 → 黄山市, 滁菊 → 滁州市, 涡阳苔干 → 涡阳县,
    秋浦花鳜 → 池州市 …). 灵璧石 and 霍邱柳编 stay out of `foods` as non-food
   地理标志; 天柱山瓜篓籽 is left unanchored — the registers and the corpus
    never name a county, and 天柱山 → 潜山 is only an inference.
  - **`Category:安徽小吃` / `徽菜`** — 9 dish articles whose leads state their
    origin (臭鳜鱼/祁门红茶/蟹壳黄 → 黄山市, 神仙豆腐 → 岳西县, 萧县面皮 →
    萧县/宿州市, 池州小粑 → 池州市 …). 徽菜 itself is a cuisine concept, not a
    dish, and is excluded.
  Coverage now stands at `people` 57% (from 35%), `foods` 61%. Two reader-facing
  audits were added to the gate: `audit_anhui_links.py` resolves every people
  source through the Wikipedia API — its first run falsely killed three live
  articles that exist only under their traditional-script titles, fixed by
  passing `converttitles=1` and mapping converted titles back (0 dead) — and
  `audit_anhui_ich.py` checks Anhui's heritage claims against the ihchina
  register. A read-only person-by-person audit of all 236 candidates caught
  nine errors before they reached users — three era mislabels from the
  substring fallback in `era_of` (刘宋→宋, 后唐→唐, and a 南宋 martyr labelled
  元 via 元朝處決者), a lead's 「江苏宿松人」 (the source article's own error),
  two notes whose 120-char cut fell inside an unclosed quotation, a
  「濉溪市」 that never existed, and an unbalanced bracket — all fixed, with
  范增/甘茂's 战国-era labels corrected too. `verify_anhui.py` now runs eight
  checks; all pass, as does `tools/check_anhui_render.cjs` in a real browser
  (24 assertions, including the negative cases: 蟹壳黄 appears at 黄山市/屯溪区
  and nowhere else).

- **Hubei (42) enriched from three further sources.** Hubei's entries were built in
  one pass and never enriched, leaving `people` 58% and `foods` 42%. The same
  four-source method used for Shandong was applied, minus one: Hubei's corpus is
  **far thinner** than Shandong's (median article 1132 chars vs 3084), so a county
  article is usually just 行政区划 / 人口 / 交通 and often has no 名人 section at all.
  - **`Category:<地名>人` (Wikipedia category API).** The category each entry's own
    article points at, resolved to its members; a person is admitted only when their
    *own* article's lead names that place and they are pre-1912, not a
    寄居/祖籍-elsewhere case. This yields 熊廷弼 (江夏), 岑参 (荆州), 陈友谅 (洪湖),
    戴凯之 (鄂州) and — because Hubei has 土司 — the 容美 chieftains of 鹤峰
    (田舜年, 田玄 …) and the 忠建/散毛 chieftains of 宣恩/来凤. Register:
    `_index/hubei_people_by_category.json`.
  - **Admission was tightened past Shandong's.** A 科举 *寄籍* is a person whose
    registration is local but whose native place is another county or province, and
    the category API happily returns them: 「竹山縣籍，江西南昌府南昌縣塘東人」,
    「四川夔州府萬縣人（建始縣籍）」. Ten such people were excluded (辜用琥, 陶仁明,
    江公葉, 洪日旦, 劉大受, 王諍, 王凝, 鄭元, 萬一奇, 王應期). A first attempt at
    the rule — "the place must appear immediately before 人" — was *too* strict and
    dropped the 容美 土司, whose leads say 「湖廣容美（今湖北省鹤峰县容美镇）土司」,
    i.e. the place is followed by 土司, not 人; the rule now keys on the
    `<A>籍，<B>人` contrast instead.
  - **《中国地理标志产品保护列表》(国家知识产权局) and 《中国农产品地理标志登记列表》
    (农业部)** — the two national registers, each naming its place of origin; 30
    Hubei products were anchored to their county (房县黑木耳, 房县香菇, 秭归脐橙,
    罗田板栗, 恩施玉露, 利川黄连 …). The 农业部 register is nested (`*[[省]]` /
    `**[[产品]]`), unlike the 知识产权局 one, so the section parser handles both.
    绿松石 (turquoise) and 漆筷 (lacquer chopsticks) were excluded as non-food.
  - **`Category:湖北小吃` / `鄂菜`** — dish articles whose lead states their origin
    (早堂面 沙市, 顶顶糕 荆州, 萝卜饺子 宜昌, 土家酱香饼 恩施 …).
  Coverage now `people` 70%, `foods` 50%. A dish is attributed only when the place is
  its **origin**, not merely mentioned: 热干面's article says 「荊州沙市的熱乾麵芝麻醬
  會和甜麵醬…」 — a *variant* — so 热干面 stays on 武汉 and is not hung on 荆州/沙市;
  面窝's 「武汉人称它为面窝，而沙市则称"油香"」 is likewise a naming note, not an
  origin; and 掉渣饼's 「祖籍…恩施的…姑娘于武汉发明」 is a 祖籍 + elsewhere-invention
  case that goes to neither. `audit_hubei_fabrication.py` gained the corresponding
  traceability paths, and — unlike Shandong's — treats "not in the local corpus but
  carries its own http source" as *reference* rather than a hard failure, because
  Hubei's thin corpus makes that the normal case; hard failures are only people with
  neither corpus nor source. `audit_hubei_links.py` resolves all 264 distinct
  `people` source titles through the Wikipedia API: 0 dead. 洪山区's GI 洪山菜薹 was
  dropped as a duplicate of the existing 洪山菜苔 (same vegetable, 薹/苔).
  `tools/check_hubei_render.cjs` asserts the user-visible result in a real browser,
  including the negative cases (沙市 must not show 热干面, 竹山 must not show 辜用琥).
- **Shandong (37) enriched from four further sources.** The corpus-only pass left
  `people` 30%, `foods` 35%, `alias` 36%, `customs` 50%, because a Shandong county
  article's 名人 section is usually a bare `{{Category see also}}` stub. Four
  additional sources were brought in, each item keeping its own provenance:
  - **`Category:<地名>人` (Wikipedia category API).** The category a place's own
    article points at, resolved to its members; each person is admitted only when
    their *own* article's lead names that place and they are pre-1912, not a
    寄居/祖籍-elsewhere case. This is what makes 郑玄 (高密), 王羲之 (临沂),
    晏婴 (高密), 罗贯中 (东平), 程咬金 (东平), 鲍照 (郯城), 鲁仲连 (茌平) and
    ~270 others defensible where the city article lists nobody. Records are kept
    in `_index/shandong_people_by_category.json`.
  - **《中国地理标志产品保护列表》(国家知识产权局) and 《中国农产品地理标志登记列表》
    (农业部)** — the two official registers of protected regional products, each
    naming its place of origin; 20 and 16 Shandong products respectively were
    anchored to their county (龙口粉丝, 莱阳梨, 烟台苹果, 峄城石榴, 章丘大葱, 苍山辣椒 …).
  - **`Category:山东小吃` / `Category:鲁菜`** — dish articles whose lead states
    their origin (周村烧饼, 滕州菜煎饼, 潍坊朝天锅, 济南把子肉, 单县 …).
  Coverage now stands at `alias` 75%, `customs` 67%, `people` 58%, `foods` 50%
  (from 36 / 50 / 30 / 35). `audit_shandong_fabrication.py` gained the corresponding
  traceability paths (category register, both GI registers, dish register) and a
  wikitext-link normaliser — the corpus writes 泰山[[赤灵芝]], so a substring test on
  「泰山赤灵芝」 missed a genuinely-sourced item. A new `audit_shandong_links.py`
  resolves every `people` source URL through the Wikipedia API (13 pointed at
  non-existent titles — several articles exist only under their traditional-script
  name, which zh.wikipedia does not redirect from simplified), and it is now check
  [6b] of `verify_shandong.py`. 房玄龄 was restored to 临淄区 — his own article
  records 齐州临淄县, while 章丘区's corpus article mislists him; where a place's
  article contradicts the person's own, the person's own wins. Every person and
  food still carries a source, and `verify_shandong.py` stays green.
- **Shandong (37) built out and enriched.** All 153 entries — the province, its
  16 prefecture-level cities and 136 districts/counties — moved from `待补充` to
  `草稿`. `sights` merges the two protected-site registers: 239 placements from
  the 全国重点文物保护单位 list (S1) and 1745 from the 16
  `Template_<市>境内的山东省文物保护单位` Navboxes (S2, the provincial register's
  transcription) — unlike Anhui's list page these templates mostly *exclude*
  national sites, so the two are complementary rather than overlapping.
  `heritage` comes from the 国家级非遗名录 (S1, ihchina.cn): 186 placements across
  83 entries, with the 2014–2020 撤县设区/撤市 adcode aliases resolved (莱芜市
  371200 → 济南市, 章丘市 → 章丘区, 蓬莱市 + 长岛县 → 蓬莱区, …). The remaining
  fields were written from the local 中文维基百科 corpus (S2). Coverage: `sights`
  98%, `layout` 96%, `climate` 91%, `history` 91%, `timeline` 88%, `customs` 50%,
  `alias` 36%, `foods` 35%, `people` 30% (`summary`/`stats` 100%); gaps are
  deliberate — the corpus's 名人 sections are usually bare
  `{{Category see also}}` stubs, and those were left empty rather than filled
  from memory. Three fabrications were caught by `audit_shandong_fabrication.py`
  and removed — a person attributed to 章丘区 who belongs to 临淄, and two
  inedible/mis-attributed specialities (即墨葡萄, 商河老粗布) — and the same audit
  found 青岛's 市南区/市北区/黄岛区 had 0 `sights` because their provincial list is
  written inline (`{{middot}}`) rather than as bullets; that parser gap was fixed
  and the 26 missing sites recovered. Freely licensed Commons photographs were
  added and localized into `assets/img/`.
- **Anhui (34) completed.** All 121 city/county entries across the 16
  prefecture-level cities moved from `待补充` to `草稿`, built from 中文维基百科
  (S2) plus the 全国重点文物保护单位 register (S1, 安徽省文化和旅游厅) and the
  国家级非遗名录 (S1, ihchina.cn); `sights` and `heritage` come from those
  registers, every item carrying its own source URL. Seventeen entries carry
  freely licensed Wikimedia Commons photographs, localized into `assets/img/`.
  Fields with no verifiable source were left empty.
- **Anhui (34) enrichment pass — images and weak fields.** A conservative
  Commons pass (`anhui_images.py`, which attaches a file only when its title
  contains the full sight name) raised Anhui photographs from 17 entries to 43
  (33 to 72 files); every file was downloaded into `assets/img/` and re-verified
  against Commons for a free licence matching the one declared. Per-file review
  caught and dropped three title/caption mismatches: 安庆's 天柱山 had matched
  天柱山机场, 蜀山区's 大蜀山 had matched a metro-station mural, and 巢湖市's
  冯玉祥旧居 had matched the Chongqing namesake. 铜陵 and 淮北 carry no image:
  their sights are register full names that no free file title matches.
  Content: `alias`, `climate`, `customs`, `foods` and `people` were filled from
  the Chinese Wikipedia corpus for 六安市 (3415), 宿州市 (3413), 阜阳市 (3412)
  — 18 entries — and 黄山市 (3410), 滁州市 (3411) — 8 entries. Where a district's
  own article records no figures, the parent city's published values are reused
  and labelled 「（X阳市域值）」 rather than presented as the district's own, and
  inedible local products (灵璧石, 霍邱柳编) were kept out of `foods`. Coverage
  now stands at climate 50%, alias 48%, customs 72%, foods 60%, people 35%,
  images 35%; fields with no source stay empty.
- **Hubei 宜昌市 (4205) and 襄阳市 (4206) enriched.** All 24 city/county
  entries — 宜昌市, 西陵区, 伍家岗区, 点军区, 猇亭区, 夷陵区, 远安县, 兴山县,
  秭归县, 长阳土家族自治县, 五峰土家族自治县, 宜都市, 当阳市, 枝江市;
  襄阳市, 襄城区, 樊城区, 襄州区, 南漳县, 谷城县, 保康县, 老河口市, 枣阳市,
  宜城市 — moved from `待补充` to `草稿`, built by
  `tools/_corpus/build_4205_4206.py` from the corpus and the tiered indexes.
  `sights` comes from the 湖北省 1—8 批次全国重点文物保护单位名录 (S1);
  `heritage` from the 国家级非遗名录 (S1), which the county index was missing
  for several places (宜昌丝竹, 下堡坪民间故事, 都镇湾故事, 越调 at 谷城县,
  老河口锣鼓架子, and the fourth-batch 撒叶儿嗬 extension at 五峰) — those
  are now recorded. Three freely licensed Commons photographs (三峡大坝船闸
  at 宜昌市, 点军区, 三峡人家 at 夷陵区) were added and localized. Fields
  with no verifiable source were left empty.
- **Hubei 黄石市 (4202) and 十堰市 (4203) enriched.** All 16 city/county
  entries — 黄石市, 黄石港区, 西塞山区, 下陆区, 铁山区, 阳新县, 大冶市;
  十堰市, 茅箭区, 张湾区, 郧阳区, 郧西县, 竹山县, 竹溪县, 房县, 丹江口市 —
  moved from `待补充` to `草稿`, built by `tools/_corpus/build_4202_4203.py`
  from the corpus and the tiered indexes. `sights` comes from the 湖北省
  1—8 批次全国重点文物保护单位名录 (S1) plus provincial lists; `heritage`
  from the 国家级非遗名录 (S1). 武当山古建筑群 (UNESCO, ref. 705, 1994) is
  recorded at both 十堰市 and 丹江口市. Eight freely licensed Commons images
  were added and localized. Fields with no verifiable source were left empty.
- **Henan city and county entries enriched from tiered sources.** The
  city/county layer was filled in from official and secondary sources, every
  substantive item carrying its own source URL. Coverage across the 174
  Henan city/county entries now stands at: sights 100%, layout 99%, history
  99%, climate 98%, timeline 98%, customs 95%, people 90%, images 90%, foods
  87%, heritage 85%, alias 62%. Gaps are deliberate — a field with no
  verifiable source is left empty rather than guessed.

### Fixed

- **平舆县 cited an image file that was never downloaded.** `411723.json`
  declared `assets/img/411723-1.jpg` while the file did not exist, so
  `validate.py` failed on it. The entry had already been rewritten to the
  in-site path, which made `fetch_images.py` skip it as "already local"; the
  file has now been fetched from the `origin` the entry recorded.
- **安阳县 double-counted two grottoes that are 龙安区's.** Both the 安阳县
  and 龙安区 entries listed 灵泉寺石窟 and 小南海石窟. 善应镇 and 马家乡 were
  transferred 整建制 from 安阳县 to 龙安区 in November 2017 (豫民行批〔2017〕
  16 号, confirmed by 安政文〔2018〕11 号), so both sites are 龙安区's; the
  安阳县 entry no longer claims them.
- **Leaf entries cited a DataV boundary URL that does not exist.** All 128
  county-level entries listed `{adcode}_full.json` as their S0 boundary
  source, but DataV only serves `_full.json` for adcodes that have children,
  so every one of those citations was a 404. They now point at the parent
  city's `{parent}_full.json`, which is the file `fetch_geo.py` and
  `new_place.py` actually read to obtain the leaf's `name` and `center`.
- **陈家沟 was recorded as a national protected site.** The 焦作市 entry
  listed it under 全国重点文物保护单位; Wen County has only two national
  units (慈胜寺 and 温县遇仙观), and the village's traditional dwellings are
  a Henan provincial unit. Corrected, with the source changed to the county's
  protected-sites list.
- **411002 越调's national listing was mis-described** as a first-batch
  (2006) entry declared by 许昌市. The project code is Ⅳ-27, the original
  2006 listing was 周口市, and 许昌 entered through the extension list.
- **Three heritage items were marked 国家级 without a national listing.**
  A repo-wide audit of every 国家级 heritage item found: 安阳市's「安阳殷商
  文化」, which is not a project in the national register (removed rather than
  given a fabricated designation); 濮阳市's「濮阳杂技」, where the real national
  item is 东北庄杂技 (华龙区, second batch 2008); and 商丘市's 豫东调, which is
  a provincial, not national, item — 豫剧 itself is national (2006), the
  豫东调 school is not.
- **411625 郸城坠剧 was recorded as a fourth-batch national item**; it is a
  Henan provincial item.
- **411602's 高志航 citation pointed at a dead Zhoukou Daily URL.** Replaced
  with the Wikipedia article on him.
- **410422's 霸王鞭 carried an unverified「花鞭舞」alternate name.** The
  provincial listing is a third-batch (2011) item named 霸王鞭; the
  parenthetical was dropped.

## [1.6.2] - 2026-10-11

### Changed

- **Entry details are a centered modal with a blurred backdrop.** The floating
  card is now centred (max 720px, symmetric), and opening it dims and blurs the
  map behind a scrim (click the scrim, the close control, or press Esc to
  dismiss). It scrolls internally when the entry is long.
- **Claude light palette across the whole page.** Replaced the blue-grey theme
  with Claude's warm cream background (`#FAF9F5`), ink text, and Claude orange
  (`#D97757`) accents, with warm-tinted shadows and a warm tan map fill. The
  dark-mode variant was removed in favour of a single light theme.

## [1.6.1] - 2026-10-11

### Changed

- **Entry details are now a floating window, not a docked sidebar.** The map
  fills the whole stage; a "条目" button beside the map opens the detail panel
  as a glass card floating over the right edge, and it closes by the button, a
  close control, or Esc. The panel stays closed by default so the map is never
  squeezed; selecting a leaf region opens it with that region's entry.
- Removed the header's panel toggle (the button now lives on the map) and the
  two-column layout, so the map uses the full width.

## [1.6.0] - 2026-10-11

### Fixed

- **Drilling from a country to its provinces did not work.** On the world map
  `idOf` already maps China's ISO code 156 → adcode 100000, but `onRegionClick`
  mapped it a second time (`worldIdToAdcode("100000")` → null), so China was
  never treated as drillable and the province view never opened. Region ids are
  now passed through unchanged; drillability is decided from the index `level`
  field plus a terminal set, with no per-click network probe.
- **Taiwan (ISO 158) now maps to China's 710000** (台湾省), so selecting it on the
  world map opens the province entry inside China rather than doing nothing.

### Changed

- **World map is a flat rectangular map.** Replaced the Natural Earth oval with
  an equirectangular (plate carrée) projection fitted to a fixed frame, matching
  the flat look of the China/province views; Antarctica is dropped (no entry, and
  it stretched into a bar along the bottom edge).
- Thinner region borders (0.45px, soft edge colour) and no white outline on
  hover, which read as too heavy at world scale.

## [1.5.2] - 2026-10-11

### Fixed

- **Map was not interactive (zoom / hover / click dead).** `.map-status` uses
  `display: grid`, which overrides the `[hidden]` attribute's UA `display: none`,
  so an invisible full-screen status layer sat on top of the map and swallowed
  every pointer event. Restore `[hidden] { display: none }` for the status and
  tooltip, and make the status `pointer-events: none` even while shown.
- Selecting a leaf county no longer probes for a missing boundary file
  (`geo/{adcode}.json`), removing a console 404; the index `level` field marks
  counties as terminals, and direct county URLs skip the lookup too.

## [1.5.1] - 2026-10-11

### Added

- `启动.bat`: one-click launcher that starts a local HTTP server and opens the
  browser. Double-clicking `index.html` (`file://`) leaves the page blank because
  the browser blocks `fetch()` of local JSON, which looked like a broken site.

### Changed

- `index.html`: when opened over `file://`, show an explanatory page (how to
  start the server / run `启动.bat`) instead of a blank screen.

## [1.5.0] - 2026-10-11

### Added

- **Map motion and liquid-glass UI.** Each map region is now an independent
  "plate" that enters with a staggered left-to-right rise (a page-turning feel,
  not a literal page flip), and hover lifts the plate slightly. Clicking a plate
  flies the map in so the region enlarges to fill the viewport, then either
  drills into its children or pins it highlighted and opens its detail panel.
- **Glass surfaces.** Header, panel, tooltip and hint are frosted translucent
  glass (`backdrop-filter`) over a soft two-tone background wash, with a
  light/dark pair of semantic token sets. Panel is now a floating rounded card
  with a blurred backdrop and a refined scrollbar.

### Changed

- `assets/js/map.js`: rewrote the renderer around staggered plate entrances and
  a `flyToRegion()` camera move; animation uses transform/opacity only, honours
  `prefers-reduced-motion`, and hands hover transforms back to CSS when done.
- `assets/js/app.js`: region clicks now fly in first, then navigate; the
  redundant child-chip grid was replaced by a single click path from the map.
- `assets/js/store.js`: cache negative `childGeo()` lookups so selecting a leaf
  county no longer re-requests a missing boundary file (removes a console 404).
- `assets/css/style.css`: full rewrite to the glass system (semantic tokens,
  light + dark), no emoji, 150–380ms transitions.

## [1.4.1] - 2026-10-11

### Added

- **Province and country 实物图.** Two representative, freely-licensed photographs
  for each of the 34 province-level divisions and for China (iconic landmarks —
  mostly World Heritage sites and famous scenic areas), so every top-level page
  is illustrated. Combined with the county images, the gazetteer now holds 272
  image entries across 166 places, all localized under `assets/img/`.

## [1.4.0] - 2026-10-11

### Added

- **County 实物图.** Freely-licensed photographs (Wikimedia Commons, CC0 / public
  domain / CC BY / CC BY-SA) added to 95+ of Henan's 156 county-level entries,
  204 image entries in total, each recording `caption` / `credit` / `license` /
  `source`. Images are chosen for county relevance and verified against Commons
  geodata; where no relevant free-licensed photo exists the array is left empty
  rather than padded with an unrelated image.
- `tools/commons_candidates.py`: helper that geosearches Wikimedia Commons around
  an entry's coordinates and text-searches its sights, filtering to free-licensed,
  ≥800px, non-document candidates. It only proposes candidates; a human/agent
  picks the final image.

### Changed

- `tools/fetch_images.py`: download 960px thumbnails of Wikimedia Commons files
  instead of full-resolution originals (keeps the repository lean), and pace
  requests at 4s.

## [1.3.0] - 2026-10-11

### Added

- **China framework.** Boundaries cached for all 34 province-level divisions
  under `geo/` (`fetch_geo.py --provinces/--china`; 台湾省 returns HTTP 404 from
  DataV and has no sub-boundaries, which the script treats as normal). Skeleton
  entries for all 34 provinces (`new_place.py --all-provinces`), so every
  province is clickable on the China map.
- **Henan county layer.** Skeleton entries for all 156 county-level divisions of
  Henan's 17 prefecture cities (`new_place.py --henan-counties`), completing the
  Henan drill-down to the county level.
- **Sourced content.** Fully sourced draft entries (`status: 草稿`) for all 34
  province-level divisions and for all 156 county-level divisions of Henan's 17
  prefecture cities, joining the 18 Henan prefecture cities, the province and
  China already in place. Content is drawn from zh.wikipedia (S2) plus the
  authoritative DataV boundary data (S0); fields the sources do not support are
  left empty rather than guessed.
- Fully sourced draft entries for all 18 Henan prefecture cities plus the
  province and China: summary, key statistics, climate, history, historical
  timeline, urban layout, local customs, scenic sites (with protection levels),
  historical figures, intangible cultural heritage, local foods, sub-district
  lists and sources. Every Henan prefecture city carries at least one
  locally-hosted image with credit/license/source.

### Changed

- `assets/js/app.js`: a region with no child boundaries and no entry now shows a
  calm "暂无边界数据 / 条目未建立" notice instead of a red load error.
- Replaced all skeleton entries with fully sourced drafts (`status: 草稿`).
- Enriched the China entry (`100000.json`) from a minimal summary to a full
  draft: key statistics, climate zones, provincial administrative divisions,
  history, historical timeline, national layout, culture and customs, World
  Heritage sites and UNESCO intangible cultural heritage, with tiered sources.
- `tools/fetch_images.py`: comply with Wikimedia robot policy (descriptive
  User-Agent), pace requests and retry on HTTP 429.

### Fixed

- Removed scratch JSON that research subagents had written into `tools/`; the
  pattern is now ignored by `.gitignore`.

## [1.0.0] - 2026-10-11

### Added

- Initial project scaffold: `index.html` single-page app with hash routing,
  `assets/css/style.css` (dark/light adaptive theme), and `assets/js/`
  (`app.js` routing, `map.js` D3 map layer, `place.js` entry renderer,
  `store.js` data loader).
- D3 v7 + topojson-client map layer that renders both GeoJSON (DataV, China/Henan)
  and TopoJSON (world-atlas) through a single normalized path.
- Three navigable map levels: world (countries clickable), China (provinces
  clickable), Henan (18 prefecture cities clickable, drill-down to counties).
- Cached boundary data under `geo/`: world 110m, China (100000), Henan (410000),
  and all 17 Henan prefecture cities plus 济源.
- Data pipeline under `tools/` (Python, uv): `fetch_world.py`, `fetch_geo.py`,
  `new_place.py`, `build_index.py`, `validate.py`, `fetch_images.py`.
- Authoritative field definitions in `docs/数据规范.md` (schema 1).
- Skeleton entries for Henan province, all 18 prefecture cities, and China
  (`status: 待补充`), so the whole map is clickable without fabricating content.
