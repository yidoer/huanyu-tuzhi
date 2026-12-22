# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed (custom domain, other public entry points closed)

- **The site now lives at <https://tuzhi.yidoer.dpdns.org/>.** The Cloudflare
  Pages project `huanyu-tuzhi` has the custom domain attached, with a proxied
  CNAME in the `yidoer.dpdns.org` zone. The updated deployment is public there
  without Cloudflare Access login.
- **All other public entry points were closed.** The GitHub Pages mirror was
  disabled and `.github/workflows/pages.yml` was removed. The default
  `huanyu-tuzhi-4z4.pages.dev` host and `*.huanyu-tuzhi-4z4.pages.dev` preview
  hosts are covered by two Access applications with a deny-everyone policy
  (`huanyu-tuzhi-pages-dev-off`, `huanyu-tuzhi-pages-dev-preview-off`), so they
  redirect to the Access login instead of serving the site.

### Changed (World map hides the Taiwan Province label, keeps the region)

- **The world map no longer draws the 「台湾省」 label.** Taiwan's land remains
  on the globe and flat world maps, keeps its hover title and drill-down
  (`#/710000`), and the China map still labels it; only the text label on the
  world map is suppressed. This restores the original `WORLD_HIDE_LABEL`
  behaviour after an over-broad filtering change was reverted.
  `tools/check_world_label.cjs` covers both the hidden label and the still
  clickable region, and is now part of CI.

### Added (Europe content brought up to the China-region standard)

Europe's entries now carry the same prose structure as the China region — the
Bavaria entry renders 4,469 characters across 12 sections against Henan's 4,484
across 11 — and the coverage gap has been narrowed from "province level only" to
"both levels, partially".

- **A generated layer for Europe, mirroring the architecture the China region
  already uses.** `tools/build_europe_summary.py` fetches each unit's Chinese
  Wikipedia article, takes the lead paragraph, cleans it and writes it to
  `summary` with that article's URL recorded as an S2 source;
  `tools/build_europe_stats.py` then lifts 面积/人口 out of that summary into
  `stats`. Both are idempotent and only touch entries that have no content, so
  they can be re-run as the backlog shrinks. First-level coverage went from 75%
  to 93% for `summary` and 93% for `stats`; second-level from 0% to 37%/21%.
- **`tools/qa_europe_summary.py`**, an audit of the generated layer's
  *attribution*: it flags summaries that never name their own country or parent,
  and summaries that mention a distant country the unit does not belong to.
  `--clear` empties a suspect entry back to `待补充` while keeping its S0 boundary
  source.
- **`tools/fix_foreign_names.py`**, which resolves Chinese names from the
  zh.wikipedia summary articles for countries where per-unit lookups fail
  (`斯洛文尼亚市镇` carries all 212 municipality names with their Slovene
  originals, `马耳他行政区划` all 68 local councils). It normalises the official
  name — dropping `Občina `/`Muniċipalità `/`Општина ` prefixes, diacritics and
  disambiguation suffixes — then matches, with a fuzzy prefix pass and an
  en.wikipedia/Wikidata fallback using title variants such as
  `X Municipality, Skopje`. 98 names recovered that per-unit lookup had missed.
- **`tools/dedupe_fragments.py`**, **`tools/resync_europe.py`** and
  **`tools/apply_name_fix.py`** — see the parallel-authoring fixes below.
- **`tools/_europe_pending.json`**: 1,741 units that already have a Chinese name
  but no prose, recorded so the backfill can resume from a list instead of being
  recomputed.

### Fixed (generated summaries were attributing places to the wrong country)

Taken together these are the most dangerous class of defect this repository has
hit: not a missing fact but a *plausible* wrong one, rendered exactly like a
correct entry.

- **Both Maltese Rabats were given Morocco's capital.** Malta has two localities
  named Rabat, on Malta and on Gozo; both matched the article for Rabat,
  Morocco, because the lead says "首都" and the place-word whitelist accepted
  that as proof. The gate now **requires** the country or parent name to appear;
  place-words only help when the name itself opens the lead.
- **Same failure in five more places**, caught by the new audit and cleared:
  「蒙大拿州」→ US Montana, 「策勒县」→ Xinjiang's Qira County, 「克莱沃县」→ a
  Luxembourg canton, 「罗马人」→ the Roman *people*, 「拉基火山」→ an Icelandic
  volcano, plus a dozen Swiss entries that resolved to German towns of the same
  name.
- **The audit itself had to be taught the difference between "wrong" and
  "mentions it"**: Basilicata contains 「巴西」 (Brazil), Dogana contains 「加纳」
  (Ghana), Chukotka genuinely faces the United States across the Bering Strait,
  and "名称源自土耳其语" is etymology, not misattribution. Clearing on any of
  these would delete true content, so neighbour context, etymology, nationality
  adjectives and a false-friend list are all excluded.
- **Infobox comments leaked into prose.** `{{Infobox settlement}}` contains
  unbalanced `}}`, so brace-pairing terminated early and stranded half a comment
  in the lead — a dozen Macedonian leads began
  "Default is list if up to 5 items, coll if more than 5-->". Infoboxes are now
  dropped by scanning lines from `{{` to `}}`, not by counting braces.
- **`stats`人口 was capturing population density.** Austrian leads read
  "总人口39601，人口密度87人/平方公里"; the loose pattern returned 87, which would
  have labelled a 39,601-person district as 87 people. The pattern now requires
  the number to be followed by 「人」 but not 「人/平方公里」, or by a comma
  directly after 「总人口」.
- **Two Maltese Rabats still collided after renaming**, because both were called
  「拉巴特」. They are disambiguated by latitude — Gozo sits north of Malta — into
  「拉巴特（戈佐）」 and 「拉巴特（马耳他）」.
- **2298 generated summaries were traditional Chinese** straight from the wiki
  lead; all converted to simplified, and the generator now converts before
  writing.

### Fixed (parallel authoring corrupted merged content in three ways)

- **Two lanes wrote the same unit.** Fragments merge in filename order, so the
  later file silently overwrote the earlier one — Russia's `RU-SPE`…`RU-UD` and
  Croatia's `HR-13`…`HR-21` were each written twice. `dedupe_fragments.py` keeps
  the richer fragment and moves it into the alphabetically-later file, making the
  outcome independent of which lane finished first; `merge_europe_content.py`
  now warns when one adcode appears in several fragments.
- **Deletions never propagated.** The merger only unions, so when a subagent
  removed a line it had decided was wrong, the line stayed in the entry forever —
  which is how a self-invented "Pühtitsa Convent" survived in `EE-44` after its
  author deleted it. `resync_europe.py` recomputes list fields wholesale from the
  fragment while still merging `sources` by URL, so S0 boundary provenance is
  never lost.
- **`NAME_FIX` could not reach finished entries.** `write_place` deliberately
  refuses to overwrite entries that have prose, so a correction added later never
  landed — 13 Moldovan districts kept their Romanian names for exactly this
  reason. `apply_name_fix.py` applies the table directly and syncs the `geo/`
  feature names the map labels read.
- **The fragment glob was too broad.** `SRC.glob("*.json")` also picked up other
  lanes' scratch files whose top-level value was a list, crashing the merger with
  `AttributeError: 'list' object has no attribute 'get'`. Narrowed to
  `batch-*.json`.

### Added (Europe drilled down to city/county level)

Europe now behaves like China: `world → country → province → city`, with real
boundaries and clickable maps at every level, not just country outlines.

- **44 European countries carried to their second administrative level**, built
  by `tools/build_europe.py`: 1,086 first-level units (Länder, régions,
  regioni, comunidades, counties, cantons, län …) and 5,253 second-level units
  (Kreise, départements, province, municipalities …). 461 new `geo/*.json`
  files hold the simplified boundaries and every unit gets an entry under
  `data/places/`. Vatican City has no geoBoundaries dataset, so it ships as an
  entry without a boundary rather than a fabricated outline.
- **A per-country level mapping, because geoBoundaries ADM numbering is not
  comparable across countries.** In Germany the Kreise sit at ADM3 (ADM2 is the
  38 Regierungsbezirke that only four Länder have); in Italy ADM1 is five
  statistical macro-regions and the real regioni are ADM2; in Greece ADM1 is
  eight decentralised administrations. The table in `build_europe.py` names,
  per country, which ADM level is the province and which is the city, and why.
  Countries whose next level is stale or abolished (Estonia's pre-2017
  municipalities, Albania's 2000-abolished rrethe, Ukraine's 2006 raions) stop
  at the level that is still real instead of publishing a superseded map.
- **Site-local adcode scheme for foreign subdivisions**, documented in
  `docs/数据规范.md`: country = ISO 3166-1 numeric; first level = ISO 3166-2
  where the source provides it (`DE-BY`, `FR-IDF`), otherwise `{ISO2}-{nn}`;
  second level = `{first-level code}-{nnn}`. Sequence numbers follow the
  official names and are frozen in `tools/_europe_manifest.json`, so a rebuild
  never moves a published URL.
- **Chinese names resolved from Wikidata cross-language links**, batched 50
  titles per request and cached per country: 3,223 of 6,416 units resolved.
  Where no Chinese name could be verified the entry keeps the official name
  (`Plovdiv`, `Osijek-Baranja`) instead of inventing a transliteration — the
  never-fabricate rule applies to toponyms too.
- **Content layer for 25 new European countries** (Austria, Belgium, Bulgaria,
  Croatia, Cyprus, Denmark, Finland, Greece, Iceland, Ireland, Luxembourg,
  Malta, Monaco, Montenegro, the Netherlands, Portugal, Romania, San Marino,
  Serbia, Slovenia, North Macedonia, Bosnia and Herzegovina, Andorra,
  Liechtenstein, Vatican City): summary, statistics, climate, history,
  timeline, layout, customs, sights, people and foods, each adapted from the
  Chinese Wikipedia article with per-item URLs. Merged by
  `tools/merge_europe_content.py`, which refuses a fragment whose content has no
  `sources` and never lowers an entry's maturity.
- **`tools/qa_europe.py`**, a structural acceptance check that reads the
  built index rather than individual files: the level chain must be consistent,
  every province/city entry must have exactly one feature in its parent's
  `geo/` file (and vice versa), content must carry sources with per-item URLs
  for sights/people/timeline, and `已核实` must not rest on S2/S3 sources. It
  also prints the Chinese-name coverage per country, so the known gaps in
  official-name fallbacks stay visible instead of silently passing.
- **`tools/check_europe_render.cjs`**, a browser regression that derives every
  expectation from `data/index.json` instead of hardcoded codes: region count
  must equal the number of child entries, labels must be Chinese, clicking must
  change the hash, drilling to a leaf must show that place's name and must not
  clear the map, and a country with no subdivisions must not request a boundary
  that cannot exist (Vatican City).
- **geoBoundaries attribution and per-country licensing** in `NOTICE`. gbOpen
  has no single licence: some countries are public domain or CC0, others
  CC BY 4.0, Etalab, DL-DE-BY, OGL or ODbL. Each entry's `sources` records the
  licence, publisher and data year for its own boundary, and the ODbL-derived
  `geo/` files are offered under ODbL rather than the site's content licence.

### Fixed (three defects the Europe pipeline surfaced)

- **Wikidata batch lookups were silently returning nothing.** `normalize=1` is
  rejected when several titles are passed together with `sites=`; the API
  answers `params-illegal` and the response has no `entities` key, so all 50
  titles in that batch were cached as "no Chinese name" — the first German run
  resolved 1 unit out of 444. Removed `normalize`, added `sitefilter`, and made
  an API `error` raise instead of being recorded as a miss.
- **Same-named units collided in the code manifest.** Slovenia's ADM2 contains
  two features named `Maribor`; keyed by name alone the second overwrote the
  first, leaving `SI-104` as an entry with no geometry — the map drew 213
  regions for 214 child entries. Manifest keys now carry an occurrence suffix,
  and `prune_orphans` deletes content-free entries whose boundary no longer
  exists (an entry with prose is kept and reported instead).
- **`BA-BRC*` broke the build.** The ISO 3166-2 code for Brčko District
  contains an asterisk, which is a wildcard in Windows filenames, so writing
  `data/places/BA-BRC*.json` raised `OSError Errno 22`. Codes are now filtered
  to ASCII alphanumerics and hyphens — after the manifest lookup too, since a
  bad code already stored in the manifest would otherwise pass straight through.
- **Small units were simplified out of existence.** A fixed Douglas-Peucker
  tolerance of 0.006° (about 660 m) is fine for a German Land and fatal for
  Monaco's nine quarters or Hamburg's boroughs: the polygon collapsed below four
  points, the feature was dropped, and the entry stayed in the child list while
  the map could not draw it. The tolerance now scales with each shape's own
  bounding-box diagonal (2%, floor 0.0002°), so small units survive.
- **Duplicated source features produced duplicated entries.** geoBoundaries
  splits some units into several polygons: Bremen and Bremerhaven each appear
  twice in the German ADM3 set, and Norway, Portugal, Bulgaria, Switzerland,
  Finland and Greece have the same pattern. Keyed by name they became two
  entries per unit sharing one adcode, with the geometry drawn twice. Same-named
  features are now merged into one MultiPolygon — an exclave is part of the
  unit, so dropping it would lose area.
- **Dense views had no labels at all.** `map.js` refused to label any flat map
  with more than 40 regions (a rule written for the 177-country globe). With
  European second-level units that meant Bavaria's 96 Kreise and Slovenia's 213
  municipalities rendered completely unlabelled. Labels are now capped at the 30
  largest regions that clear a minimum pixel area, so the major units are named
  while small ones stay discoverable by hover and click.

### Added (province-level content for Europe, and three tools the parallel work proved necessary)

- **817 of 1,085 European first-level units now carry prose** (summary, statistics,
  history, timeline, sights, people, food), up from 44 country entries only.
  **Forty countries are complete at that level.** The three that are not —
  North Macedonia 5/84, Malta 0/68, Slovenia 91/212 — are blocked by corpus, not
  effort: 64 of North Macedonia's 84 municipalities, 33 of Malta's 68 local
  councils and 121 of Slovenia's 212 municipalities have no Chinese Wikipedia
  article, and this repository does not transliterate place names.
- **`tools/qa_europe.py`** reads the built index rather than single entries, so it
  sees what `validate.py` cannot: level-chain consistency, one `geo/` feature per
  entry and vice versa, per-item sources, `已核实` never resting on S2/S3, plus
  Chinese-name coverage per country, mojibake (`Ã`/`Â`) and duplicate names within
  a country. The duplicate-name check found two "Sofia" provinces, two "Minsk"
  entries and two "Maribor" entries.
- **`tools/dedupe_fragments.py`** resolves the case where two parallel lanes wrote
  the same unit: it keeps the richer fragment and writes it to the
  alphabetically-later file, so the merge result is deterministic instead of
  depending on which lane happened to finish last.
- **`tools/resync_europe.py`** treats a fragment as the authority for derived
  fields. `merge_europe_content.py` only unions, so a line a subagent *removed*
  from its fragment survived in the entry forever — that is how a self-invented
  "Pühtitsa Convent" stayed in `EE-44` after its author deleted it. Resync
  recomputes list fields wholesale while preserving the skeleton's S0 boundary
  source.
- **`tools/apply_name_fix.py`** applies `NAME_FIX` to entries that already have
  prose. `build_europe.py`'s `write_place` deliberately refuses to overwrite
  content-bearing entries, so a name added to `NAME_FIX` afterwards never reached
  them — 13 Moldovan districts kept their Romanian names for exactly this reason.
  Every name in `NAME_FIX` was verified to exist as a zh.wikipedia title first.

### Fixed (China-region acceptance: fabricated source URLs, wrong heritage claims, leaked HTML)

A full acceptance pass over the China-region layer (3,299 entries) ran with a real
browser, the local HTTP server and the local proxy, and turned up four classes of
defect that no existing check caught. All are fixed here; each fix ships with the
check that would have caught it.

- **328 entries carried a fabricated `sources[].url`.** The climate generator
  registered the Wikipedia article's transcluded `{{Weather box}}` as if it were a
  page of its own, and built the URL by string concatenation:
  `https://zh.wikipedia.org/wiki/{place}条目内_{Weather_box}（…）`. That page has
  never existed — every one of the 328 returns 404 (probed through the proxy). A
  citation that cannot be opened is worse than no citation: it claims verification
  that did not happen. `tools/fix_climate_source_urls.py` replaces each with the
  real article URL when that article is unambiguous and unique, points parent-city
  citations at the parent city's article, and **deletes** the record when the bare
  name is ambiguous across provinces (e.g. 朝阳区 in both 北京 and 吉林, where the
  bare title is a disambiguation page — inventing a URL there would just create a
  second wrong citation). All 242 replacement targets were probed and return 200
  before the rewrite was applied. The 2,014 entries citing `Template:xxx气候数据`
  are unaffected: those pages are real (probed 200) and stay.
- **`220104` 长春市朝阳区 carried 北京市朝阳区's climate verbatim** (January mean
  −3 °C, annual mean 12.9 °C, 582 mm) while its own cached article contains no
  climate section at all — a name-collision in the climate fill step. Changchun's
  January mean is near −15 °C, so this was a wrong fact, not just a wrong citation.
  The field is now empty per the "leave it blank rather than invent it" rule. A
  scan of all 1,817 distinct climate blocks found exactly one cross-province
  identical pair, which was this one.
- **`370781` 青州市 had a sight named `驼山石窟，含<small>`** — a half-open HTML tag
  from the wikitext table, rendered straight onto the page. Root cause was in
  `tools/_corpus/build_index_shandong.py`: `row_cells()` kept only lines starting
  with `|`, so the cell's continuation line was dropped and `<small>` was left
  unterminated; `clean()` then stripped `[[…]]` but not tags. Fixed in both places
  (tags are removed, and a dangling `，含` left by the dropped continuation is
  trimmed). The register index was rebuilt; the only two lines that changed are the
  name. The sight now reads 驼山石窟, matching the official 第三批 list entry
  (3-0046-4-005), with 含云门山石窟及石刻 moved into `desc`.
  **`tools/validate.py` now rejects any HTML tag in any string field**, so this
  class cannot come back silently. Falsified: re-inserting the defect makes
  validate exit 1; reverting makes it exit 0.
- **Three wrong national-heritage claims and one wrong person, found by the
  content audit and corrected against the S1 registers:**
  - `610400` 咸阳市 安国寺 was listed as 全国重点文物保护单位. The 咸阳市 wiki page
    says so, but the Shaanxi register has no such entry and 渭城区 government pages
    list it as a **渭城区文物保护单位 (1990-01)**. Downgraded, with the source moved
    to the dedicated 安國寺 (咸陽) article.
  - `610628` 富县 had one sight bundling 「开元寺塔、柏山寺塔、福严院塔、万凤塔」.
    Three of those already exist as their own rows in the same entry, and 万凤塔
    belongs to **洛川县**, not 富县 (it is correctly listed under `610629`). The
    bundle is removed; 富县 now matches the register's five rows exactly.
  - `610681` 子长市 listed 瓦窑堡会议旧址 and 北钟山石窟（钟山石窟） as separate
    国保 alongside 瓦窑堡革命旧址 and 钟山石窟 — the same two units under variant
    names. The variants are removed; `tools/dedupe_sights.py` now catches
    name+level duplicates (deliberately not name-only: 140200 大同市 keeps both its
    国保 and its 世界文化遗产 云冈石窟 rows, which differ in level and complement
    each other).
  - `130000` 河北省 listed 詹天佑 under `people`. The cited page mentions him only
    as the engineer of the 京张铁路; he was born in 广东南海 with ancestral home in
    江西婺源. The record is removed.
- **`tools/check_sources_links.py`** (new) probes every `sources[].url` and
  `images[].origin` through the proxy, with per-host grouping, dead-link detail and
  a non-zero exit when the dead-link rate exceeds a threshold. `tools/region_scope.py`
  (new) reports entry/source counts split by region, because the existing counters
  (`xianyu_check.py`, `qa_sources.py`) are whole-repository and now include the
  overseas lane.

### Added (product shell, image pipeline, and a read-only API)

- **A read-only HTTP API** (`tools/api.py`) layers addressable JSON over the
  existing static data: `GET /places/{adcode}`, `/search`, `/sights`,
  `/heritage`, `/meta` and `/health`. It changes no source files and has a
  regression check (`tools/check_api.py`) asserting the externally-visible
  contract (adcode echo, type filtering, 404 on a missing entry, license
  declaration in `/meta`).
- **Image optimization pipeline** (`tools/optimize_images.py`) with four
  sub-commands (`--report`, `--convert`, `--prune`, `--check`). It re-encodes
  local JPG/PNG entry images to WebP only when the result is smaller, rewrites
  `images[].src` accordingly, and prunes the orphaned originals. The
  `images[].origin` field is intentionally left untouched: it already holds the
  external source URL per `fetch_images.py`, and recording a local path there
  would become a dead link after pruning.
- **Product-compliance pages** (`docs/隐私政策.md`, `docs/服务条款.md`,
  `docs/联系我们.md`) and footer links to them from `index.html` and
  `about.html`. The pages state plainly that the site collects no personal
  data, that content is CC BY-SA 4.0, and that the maps are simplified,
  non-audited geometry.
- **Cloudflare deployment guide** (`docs/部署-Cloudflare.md`) and a `_headers`
  security baseline for a Pages deployment, plus notes on gating the site
  behind Cloudflare Access for private access. No credentials or deployment
  state were committed.

### Fixed (the Pages deployment was incomplete)

The project deployed on 2026-10-22 was missing every file the site links to for
licensing: `LICENSE`, `LICENSE-CONTENT`, `NOTICE`, `_headers` and the three
`docs/` compliance pages. The deployment itself reported success and all 6,332
files it did contain were byte-identical to the working tree — only the 11
files that no data path reads were absent, so nothing in the browser broke and
nothing in the repository noticed. The footer's "CC BY-SA 4.0" / "MIT" links
and the privacy/terms/contact links were 404 to any logged-in reader.

- **`tools/deploy_pages.py`** stages the site from `git ls-files` into a temp
  directory (6343 files, 525 MB), asserts the 15 required runtime and legal
  files are present, asserts every relative `href`/`src` in `index.html` and
  `about.html` resolves inside the staged tree, and only then uploads. Its
  self-check was falsified against an empty directory: it reports 36 problems
  and exits 1. It also strips `CLOUDFLARE_API_TOKEN` from the child environment
  — a stale token there overrides the OAuth session and makes wrangler report
  a permission error that `wrangler login` cannot fix.
- **`docs/部署-Cloudflare.md`** had two statements that misdirect anyone
  following it: the live host is `huanyu-tuzhi-4z4.pages.dev`, not
  `huanyu-tuzhi.pages.dev` (a different, unrelated site), and
  `wrangler pages deploy .` fails on the free plan because `.git` plus
  `node_modules/` exceeds the 20,000-file limit. Both are corrected, with the
  silent-failure mode recorded next to them.

### Added (site-wide search)

A command palette reachable from the header, `Ctrl/Cmd+K`, or `/`.

- **Two-tier index.** `data/index.json` already sits in memory after boot, so
  place-name results appear the instant the palette opens. `data/search.json`
  (≈5 MB, ≈1.7 MB gzipped, built by `tools/build_search.py`) is fetched lazily
  on first open and adds aliases, pinyin, 29,744 entities (sights, people,
  heritage, foods) and the opening of each entry's prose. It is loaded with
  `cache: "default"` and negative results are never cached, matching the
  discipline in `store.js`.
- **Pinyin is a supplement, not a replacement.** Full pinyin and initials are
  indexed with `pypinyin` at build time; polyphonic characters take the default
  reading, so Chinese-name hits always outrank pinyin hits. Whitespace and
  common punctuation are stripped from both sides, so `zheng zhou` and
  `郑州 商城` match.
- **Results navigate, they do not replace the map.** Choosing a result sets
  `#/{adcode}` and reuses the existing leaf path (`renderParentMap` +
  `MapView.markActive`), so the chosen place is pinned on its parent map.
  `#/search?q=…` is a real deep link; Esc from one returns to the world map
  via `replaceState`, leaving no stale search URL behind.
- **Graceful degradation is asserted, not assumed.** If `search.json` 404s the
  palette keeps matching place names from memory and says so in the footer.
  `tools/check_search.cjs` covers open/close, Chinese and pinyin hits, the
  click and Enter paths, map highlighting, the deep link, the Esc return, and
  the degraded mode — and, now that d3 is local, **zero external requests**.

### Changed (no runtime dependency on a CDN)

- **d3 v7.9.0 and topojson-client v3.0.2 are vendored** in `assets/vendor/`
  with their ISC licences (`d3.LICENSE`, `topojson.LICENSE`), next to the
  existing three.js files. `index.html` no longer references jsDelivr.
  This machine resets connections to that CDN, and a live probe reproduced a
  blank map with `d3 is not defined`; a static site should not put its core
  rendering behind a third party. `NOTICE` lists all vendored libraries.
- **The offline excuses are gone from the checks.** `check_ui_focus.cjs` and
  `check_ui_interaction.cjs` used to swallow resource-load errors, and
  `tools/route_cdn.cjs` used to serve the CDN requests from a local cache.
  That shim is now `tools/check_external.cjs`: it **aborts** any off-site
  request, so the existing "no failed requests" assertions turn into a real
  guard against re-introducing a CDN.
- **`boot()` refuses to run when the platform is broken.** Both the `file://`
  guard and the new missing-dependency guard set `window.__bootBlocked`
  synchronously; without it `boot()` threw an uncaught `TypeError` while
  writing `#footer-stat` into a body that had already been replaced.

### Added (CI, deployment, and build-time checks)

- `.github/workflows/ci.yml` — three parallel lanes: data pipeline
  (`validate.py`, `build_index.py` + `git diff --exit-code`,
  `build_search.py --check`, `check_deployable.py`, plus a non-blocking
  `qa_sources.py` report), pure Node (`check_sun.cjs`), and browser
  regression (five Playwright checks plus the sub-path rehearsal).
- `.github/workflows/pages.yml` — deploys to GitHub Pages. It stages `_site/`
  with `rsync` instead of uploading the repository root: `.git` alone is
  930 MB, and the published-site limit is 1 GB. Site size is checked against
  that limit and the required runtime files are asserted present before upload.
- `tools/check_deployable.py` — every resource the site names must exist on
  disk **and be tracked by git**. This is the check that catches "it works
  locally, 404 in production": at the time of writing it found 428 referenced
  files (terrain WebP, entry JSON, `data/search.json`) sitting untracked.
- `tools/check_subpath.cjs` — serves the parent directory so the site is
  reachable at `/<repo>/`, exactly like a Pages project site, then exercises
  the world map, an entry, the terrain backdrop, search, and the resulting map
  highlight. This is a rehearsal, not an assumption.
- `package.json` / `package-lock.json` pin the Playwright version the
  `tools/check_*.cjs` scripts require; previously they only ran because a copy
  happened to exist in the parent directory.
- `.nojekyll` — without it, Jekyll ignores paths beginning with an underscore.

### Changed (tooling dependencies are now declared)

- `tools/pyproject.toml` declares `pypinyin` and `zhconv` as core
  dependencies. `zhconv` was already imported by `build_taiwan.py` and 38
  corpus scripts but had never been declared; `uv sync` had been silently
  removing it. `crawl4ai` and `pillow` moved into the `fetch` and `images`
  extras so CI does not install a bundled Chromium.
- `tools/check_external.cjs` and the updated comments in `check_25p_render`,
  `check_city3d`, `check_terrain` and `check_lane_images` document the new
  arrangement.

### Added (licensing and attribution)

- **The repository now states its real licences.** `LICENSE` (MIT, code),
  `LICENSE-CONTENT` (CC BY-SA 4.0, prose and structured data under
  `data/places/`, `data/*.json` and `docs/`) and `NOTICE` (third-party assets)
  replace the "仅供学习研究" placeholder. `README.md`, `about.html` and
  `AGENTS.md` now describe what each licence covers and link to the three files
  by relative path, so the links also work under a `/repo-name/` deployment.
  The prose layer is documented as an adaptation of Chinese Wikipedia with
  per-entry attribution in `sources` and the 资料来源 section; images keep their
  own Commons licences (`images[].license` / `credit`), and administrative
  boundaries, terrain tiles, OSM city geometry and vendored libraries are
  itemised in `NOTICE`. `about.html` now fills the entry count and content
  coverage from `data/index.json` at runtime — the old hard-coded 3,260 was
  stale (the index holds 3,299).

### Added (city 3D, three.js vendored)

A `#/{adcode}/3d` sub-view renders a mini-tokyo-3d-style city: tilted orbit
camera, terrain ground mesh, extruded building massing, and — for cities
whose OSM data supports it — traffic animated along real route geometry.
Reached by a `立体` header toggle, which appears only where an artifact
exists.

- **three.js is vendored, not CDN-loaded.** `assets/vendor/` carries
  `three.module.min.js` + `three.core.min.js` + `OrbitControls.js` +
  `three.LICENSE` (MIT, r180, ~758 KB total), resolved through an
  `importmap` in `index.html`. This machine cannot reach jsDelivr, and 3D is
  the only feature on the site that needs WebGL — it should not be gated on
  a CDN that may be unreachable. The library is **dynamically imported on
  the first `立体` click**, so the first paint is no heavier than before.
  Note the current three.js has no UMD build (`build/three.min.js` is gone)
  and its module build re-exports from a separate `three.core.min.js`, so
  both files are required.
- **Building and road geometry comes from OpenStreetMap via the Overpass
  API**, which on this machine is reachable **only over GET** (POST returns
  406/500). `api.openstreetmap.org` and `download.geofabrik.de` are both
  unreachable, so Overpass GET is the sole OSM path.
- **Roads and rail lines are their own layers**, each optional and each
  fetched separately: `{ad}.roads.bin` (7,416 polylines for Zhengzhou,
  classed `motorway`…`footway` for width and colour) and `{ad}.transit.bin`
  (20 lines). A city without a layer declares `file: null` and simply draws
  without it; a layer whose file is declared but fails to load is reported
  in the credit strip rather than silently omitted.
- **The artifact format is schema 2 — building outlines plus a height, not
  pre-triangulated geometry.** v1 baked each building into ~74 vertices of
  triangles; Zhengzhou came to 7.9 MB, which blew the 8 MB per-city budget
  and silently dropped **more than half the city** (6,655 of 14,740
  buildings). v2 stores the outer ring and one height per building and lets
  the renderer extrude it (walls plus a `ShapeUtils.triangulateShape` roof
  cap), which is ~1/6 the size for buildings alone and needs no truncation.
  The renderer refuses a v1 header instead of misreading its bytes. Format
  frozen in `docs/城市3D产物规范.md`.
- **Estimated building heights are labelled, never passed off as measured.**
  Only buildings tagged `height` / `building:levels` use a real value; the
  rest take one documented default. The artifact header records the count of
  each, and the on-canvas credit strip states it — the site's standing rule
  is that a gap in the data is not silently rendered as fact.
- **A city with no OSM coverage gets no 3D entry point at all**, rather than
  synthetic geometry invented to fill the view.
- **Availability is read from one index** (`assets/city3d/index.json`), not
  by probing `{adcode}.meta.json` per place. With a handful of cities having
  artifacts out of 3299 entries, per-place probing logged a console 404 on
  nearly every page view — which would have broken the existing
  "no console.error" browser assertions.
- **3D and the SVG map are mutually exclusive renderers** over the same
  `#map`, and the view lives in the hash so it deep-links and survives
  back/forward. Drill-down, breadcrumb, and the entry panel are untouched:
  3D is another way of looking at the same place, not a new navigation
  surface. A place with no artifact silently corrects `#/{adcode}/3d` back
  to `#/{adcode}` instead of stranding the reader on an empty canvas, and a
  WebGL failure falls back to the flat map with a visible explanation.
- **Known gap, stated rather than papered over:** keyboard region navigation
  (`wireRegionKeyboard`) is driven by `path.region` elements, which do not
  exist in 3D. In the 3D sub-view there is no equivalent keyboard traversal
  of regions; the toggle button itself remains focusable.

### Fixed (interaction)

- **Render races are fenced by a token.** Each `render()` increments a
  monotonic token; every `await` in the function re-checks it and bails out
  if a newer render has started. Hash mashing and double-clicking across
  regions can no longer leave the map half-cleared or the panel showing a
  stale place.
- **Esc closes the daylight bar before the place panel.** The daylight bar
  is the shallower layer; previously Esc bubbled straight to the panel and
  closed it from underneath the bar.
- **`flyToRegion` failure can no longer wedge `navigating`.** Both click
  paths wrap the await in `try/finally`, so a thrown projection error
  releases the click lock instead of disabling the map for the rest of the
  session.
- **Clicking an unrecorded country no longer zooms into an empty panel.**
  A transient status line names the place and says it is not yet covered.
- **The daylight "now" / solstice / terminator presets stop playback
  first.** While playing, the animation would otherwise re-advance the
  clock on the very next frame and the preset looked dead.
- **`dlPreset` uses the Beijing-time year (`dl.y`)**, not
  `dl.date.getUTCFullYear()` — the latter reads the UTC year of Beijing
  midnight and rolls back to the previous year between 00:00 and 08:00
  Beijing time on 1 January, picking the wrong year's solar-term table.
- **The solar-term dropdown clears when the date or time is changed
  manually**, so the label no longer claims the view is at a term it has
  drifted away from.
- **Returning to the world view resets it to the globe.** Only when the
  previous view was not the world — re-triggering `#/` while already on
  the world map keeps the user's flat-map choice. The flat projection is
  an alternative view of the world, not a state that should stick across
  drill-downs and back-navigations; daylight and the idle spin only exist
  on the globe.
- **The map hint survives on narrow screens** with shorter copy
  ("拖动旋转 · 点击下钻" / "点击下钻 · 双指缩放") instead of being
  hidden on the globe view — "drag to rotate" is the single hint a
  first-time reader most needs there.
- **The time slider steps by 5 minutes on narrow screens.** 1440
  one-minute stops over ~250 px of track were too fine to aim; desktop
  keeps the 1-minute resolution.
- **The daylight clock's day-rollover comment now says what it does:**
  the loop body runs at most once because `dt` is clamped to 0.25 s, and
  the `while` is for clarity, not multi-day support.

- **The hover tooltip is clamped inside the map canvas.** It is placed with
  `translate(-50%, -140%)`, so a region touching the canvas top pushed the
  whole bubble above `.site-main`, whose `overflow: hidden` clipped it:
  hovering 安阳市 (410500) on the Henan view showed only a 15 px sliver, and
  anchors closer to the edge showed nothing at all. The rendered box is now
  clamped to the canvas with a 4 px margin on all four sides; mid-canvas
  placement is unchanged.
- **A selected region no longer gets a black box drawn around it.** The focus
  ring on an SVG `path` is the UA's *bounding-box* rectangle, so focusing an
  irregular region framed the neighbouring ones too; browsers that apply the
  UA ring on mouse focus (Safari) showed it after a plain click. Map regions
  now suppress `outline`/`box-shadow` on both `:focus` and `:focus-visible`
  and keep the shape-following theme stroke plus a soft glow, so the
  indicator hugs the actual boundary.
- **The globe resumes its idle rotation after a drill-down.** `state.spun`
  was a one-way latch: any visit to a province stopped the spin permanently.
  It is now set only when the reader drags or zooms the globe, and a new map
  view clears it — returning to the world starts the slow rotation again,
  while re-rendering the *same* view (terrain toggle, resize) leaves a
  manually stopped globe stopped.
- **A transient 5xx no longer reads as "this place was never created".**
  `Store.place()` still resolves to `null` when it cannot load an entry, but
  now records *why* (404 vs 5xx/network). The status line says "条目暂时加载
  失败（服务端 503）" for the latter and keeps the "条目亦未建立" wording only
  for a real 404, which is the only case where it is true.
- **The map hint stays readable without hover.** The 8-second fade dropped
  it to 28% opacity, which a touch device can never undo (no hover) and which
  was marginal on a busy terrain anyway; it now fades to 45%, and devices
  with `hover: none` keep it at 82%. The map status line switched from the
  dim ink token to full-strength ink with a paper-coloured halo, because it
  sits directly on the terrain, where a ratio computed against paper does
  not hold.

### Fixed (terrain)

- **The coastal plain no longer renders as sea.** terrarium is a *surface*
  model whose zero datum sits above parts of the Jiangsu coast: at z9 the
  Yancheng plain reads 0 to −1 m, and the flood-fill sea test (`e <= 0`,
  4-connected from the image borders) walked inland and painted the plain
  blue — most visible in Yancheng, and the reason the coastline looked wrong
  there. Elevation alone cannot separate plain from shallow sea (both read
  −1..−3 m), so the fix cross-checks each sea pixel against the view's own
  vector polygons and a bathymetry reference taken from the deepest level
  that still carries water depth (terrarium fills the ocean with exactly
  0.00 from z11 up). Inside the vector union, a sea pixel is reclaimed as
  land only when that reference is shallow (> −2 m); genuine water at
  −2 m and deeper — Taihu at −30 m, the Yangtze estuary, Hangzhou Bay, the
  Zhoushan channels — is left alone. A blanket "clip everything inside the
  union" was tried first and wrongly filled Shanghai's estuary and Hangzhou
  Bay; the depth gate keeps them.
- **The rendered coastline now sits on the drawn plate edge.** After the fix,
  the image's land/sea edge and the vector boundary agree within 0–1 px at
  every sampled latitude in both Jiangsu (z9) and Yancheng (z11), where the
  plain used to be flooded tens of kilometres inland.
- **The depth gate now also reclaims shallow platforms below −2 m.** After
  the first fix, two large sea-coloured patches still sat 20–30 km inland in
  Yancheng: the coastal plain is quantized into −2/−3/−4 m steps, so patches
  of farmland read deeper than the −2 m threshold and escaped the per-pixel
  reclaim. What separates them from genuine water is not depth but
  connectivity: a real river channel or estuary is always continuous with
  water at ≤ −8 m (the Yangtze mouth reads −10..−30 m, the open Yellow Sea
  −13 m), while a flooded platform is shallow on all sides. The reclaim now
  floods from every ≤ −8 m reference pixel through the in-union sea and
  reclaims any component it cannot reach — 137k px of plain in Yancheng z11
  alone. Verified against the negative cases: Shanghai's estuary channels
  (59.7k px), Nantong's Yangtze channel and the coastal tidal sloughs all
  connect to deep water and are kept.
- **The national map reclaims its fake sea too, at a threshold that fits its
  grid.** `100000` had been left out of the reclaim above, on the reasoning
  that a national union invites deleting water outside China. It does not —
  the union is the China polygon — and the fake sea inside it was the most
  visible instance of all: a white notch reaching some 60 km inland at
  Yancheng, the one the province views had already lost. Enabling the gate
  was not enough on its own, because z6's 4 km cells quantize that same
  coastal plain to −1..−7 m, the band where genuine shallow sea also sits, so
  the −2 m threshold stopped separating them and a 159 px block stayed.
  Measured in the Jiangsu window: −2 reclaims 352 px, −4 reclaims 529 px,
  −6 only 24 px more — and those last pixels are the Guan River mouth and
  Haizhou Bay, which are water. The national view therefore reclaims at
  −4 m, giving 1,441 px in all (1,153 px at the old threshold).
- **A third criterion reclaims the blocks that are sealed inside the land.**
  z6 also defeats the deep-water rule: the plain's DEM noise dips below
  −8 m here and there, which seeds the flood and rescues a whole fake block.
  What still separates real from fake at this scale is topology — a real
  bay, estuary or lake always reaches open sea through the union's own
  coastline, while fake sea is sealed inside it. Components that never touch
  a pixel outside the union are now reclaimed (65 px at the −4 m gate).
  Checked both ways: Bohai, Laizhou Bay, Haizhou Bay, Hangzhou Bay, the
  Yangtze estuary and the South China Sea water inside Hainan's polygon all
  reach outside the union and are kept.
- **Verified on the rendered image, not on the counters.** The new mask
  differs from the previous one in 288 px, all inside the union and all
  sea→land; no sea is introduced anywhere on the map. (The WebP files
  differ in a further ~2.5k isolated 1–2 px colour crossings scattered over
  the whole map — Australia included, where the mask is provably identical;
  those are lossy-encoder quantisation, not terrain.) Every disputed point —
  Yancheng 120.16E 33.72N, the Guan River mouth, the shallow north shore of
  Hangzhou Bay, the water off the Yellow River delta, Hainan's west coast —
  reads as *land* in the corresponding province view (z9), which is what the
  national map now agrees with.

### Fixed (data & tooling)

- **Taiwan's 13 counties stop being labelled 市.** The 22 county-level units
  all occupy the `city` layer on purpose (see the header of
  `tools/build_taiwan.py`: there is no 地级市 tier, the same treatment as
  Hong Kong's 18 districts), but the panel printed the layer name, so
  「宜兰县」 read as 市. The label now prefers the name's 通名 when a `city`-layer
  entry ends in 县; 台北市 still reads 市.
- **`has_content` has one definition instead of two.** `build_index.py` kept
  its own copy (summary/history/layout/customs/sights) that disagreed with
  `validate.py`'s (which also counts stats, climate and the list fields), so
  632825 was "no content" in the index and "has content" in the validator.
  The builder now imports the validator's function, and the regenerated index
  changes exactly that one entry.
- **Climate data that sat in `stats` is now in `climate`** (230900 七台河市,
  654003 奎屯市, 654004 霍尔果斯市, 654022 察布查尔锡伯自治县) — the panel has
  a 气候 section, and these four rendered none while their 气候类型/年平均气温
  values sat among the general stats. No text was altered, only relocated.
- **Two heritage rows gained levels from primary sources, two are documented as
  unsourced.** 汉剧 (420000) is 国家级（第一批，2006）, 项目编号 Ⅳ-30,
  申报地区湖北省武汉市 (《国家级非物质文化遗产代表性项目名录》); 沔阳皮影戏
  (420000) is 省级 — the 仙桃市文化和旅游局 list carries it as 「渔鼓皮影」,
  and that list is now a source on the entry. 张公艺百忍治家故事 (410927) and
  长阳巴山舞 (420000) stay level-less because no official list could be found
  that registers either as an ICH project: searches reach only social media and
  family-culture articles for the former, and the latter's government pages
  describe a 1980s 全民健身 dance and a 2025 中华体育文化 award, not an ICH
  listing. Guessing a level would have been worse than the empty field.

### Changed (interface polish)

- **Touch targets on narrow screens are 36–40 px minimum.** Close buttons,
  chips, ghost buttons, the panel FAB and the daylight toggle all grow
  inside the `max-width: 900px` query; the two range thumbs go from 13 px
  to 22 px so a finger can actually grab them. Date/select inputs in the
  daylight bar switch to 16 px so iOS Safari stops auto-zooming on focus.
- **Faint caption text reaches AA contrast.** `.cnt`, `.sight-src` and
  `.acc` move from `--ink-faint` (≈2.4:1) to `--ink-dim` (≈4.9:1) on the
  paper background; `.acc` also drops its `opacity: .6` double-dimming.
- **The breadcrumb fades out on its right edge** (a `mask-image` gradient)
  so the horizontal scroll affordance is visible on narrow screens, and
  hides its scrollbar in Firefox as well as WebKit
  (`scrollbar-width: none`).
- **The place panel traps initial focus on the dialog itself**
  (`tabindex="-1"` on the `<aside>`), so screen readers announce the
  dialog label before the user reaches the close button. Closing the
  panel returns focus to the FAB that opened it.
- **`geo/*.json` and `assets/terrain/*.meta.json` now ride the browser's
  HTTP cache** (`cache: "default"`) instead of `no-cache` — they are
  large and stable; `data/index.json` and `data/places/*.json` stay
  `no-cache` so content edits show up on refresh during authoring.

- **The map now uses the paper palette.** The sea is `--map-sea` (`#E7E6DC`)
  on the flat map and `--globe-sea` (`#E1DFD1`) on the globe — the globe is
  darker so its edge still reads without a terrain image behind it. The
  pre-rendered terrain tiles are warmed at display time with
  `saturate(.7) sepia(.25) hue-rotate(10deg) brightness(.94) contrast(1.02)`
  instead of being re-encoded: the 366 tiles stay byte-identical, and the
  unfilled area around the tiles matches the sea inside them (the filter takes
  the tiles' `221,231,243` to about `231,230,220`). Terrain opacity is
  `--terrain-strength` (`.66`), multiplied by `.42` when the view has no sharp
  image of its own.
- **Floating surfaces are liquid glass on rice paper.** The header, footer,
  place panel, map tooltip, map hint and daylight bar share `--glass`
  (`rgba(251,248,240,.70)`) over `backdrop-filter: blur(18px) saturate(1.45)`,
  with `blur(26px) saturate(1.55)` for the two large panels. The paper body
  itself stays opaque; the glass is only the layer that floats over the map.
- **The header is 52 px and mostly transparent.** Down from 58 px. Ghost
  buttons lost their borders until hover, so the bar reads as one strip of
  paper over the map. `z-index` is 20 rather than 30 so that on narrow screens
  the place panel (`25`) and its scrim (`24`) still cover the header.
- **The footer no longer carries the attribution list.** Three long source
  links moved to `about.html`; the footer is a single glass strip, 38 px, with
  one link (「关于本志与数据来源」) and the entry count.
- **On the globe, only a drag that starts on the sphere rotates it.** With the
  sphere pinned to the centre of the viewport there is no pan to perform on
  blank space, and the old behaviour — every drag rotating, because
  `geoOrthographic.invert()` returns a finite coordinate outside the disc —
  felt like grabbing air. `dragStart()` now tests the pointer against the
  projected radius and does nothing outside it; the cursor is `default` off
  the sphere, `pointer` over regions, and `grabbing` only during a real drag.
  The tooltip is hidden at drag start instead of hanging over ground that has
  moved away. Touch events, which carry no `clientX/Y`, fall back to d3's
  element coordinates rather than throwing.
- **The daylight panel withdraws after 12 s of inactivity.** Activity means
  pointer, wheel, keyboard or control input *on the panel*; rotating the globe
  next to it does not keep it open. Movement is throttled to one timer rebuild
  per 0.9 s. Playback suspends the timer (collapsing mid-animation would cut
  the animation), and stopping playback restarts it.
- **The map hint fades to 28% after eight seconds**, and returns on hover or
  after a view switch. Its globe wording now matches the interaction:
  「拖动球面旋转 · 滚轮缩放 · 点击下钻」.
- **Header state is set in every render branch.** Deep links to a leaf county
  and entries without boundaries used to keep the world view's button state —
  the globe toggle stayed visible after leaving the world, and 「世界」 stayed
  hidden. Both branches now call `updateViewBtn(false)` and `dlShowBar(false)`,
  and 「世界」 is hidden on the world view itself, where it is a no-op.

### Added (interface polish)

- **`about.html`, a standalone project page.** The attribution that used to
  sit in the footer now has room: what the project is, the source for each
  data layer (S0 boundaries from DataV and Natural Earth, Taiwan from the
  Ministry of the Interior via `taiwan-atlas`, terrain from Mapzen's AWS open
  data over SRTM/GMTED2010/ETOPO1, S1 registers from ihchina.cn, S2 prose from
  Chinese Wikipedia, images from Wikimedia Commons, D3 and topojson-client),
  the three status levels and the fact that no entry has reached 已核实 yet,
  current progress, and a full licence and acknowledgement list with links. It
  shares `style.css` and is reachable from the header and the footer.
- **Narrow-screen header rules.** Under 640 px the logo text and the header's
  「关于」 link are hidden, and the ghost buttons tighten their padding, so the
  breadcrumb keeps about 195–225 px instead of overflowing.

### Added

- **Taiwan drill-down: 22 county-level units, generated from the Ministry of the
  Interior's boundaries.** DataV has no `710000` file, so Taiwan used to dead-end
  at the province. `tools/build_taiwan.py` decodes taiwan-atlas's TopoJSON
  (`counties-10t.json`, derived from data.gov.tw dataset 7442 at 1:10000), rewinds
  the quantized arcs into GeoJSON, derives each unit's center from its largest
  polygon, and writes `geo/710000.json` plus 22 `data/places/7100xx.json` entries.
  The units occupy the `city` level (Taiwan has no prefecture tier), matching the
  Hong Kong/Macau precedent. Adcodes `710001`–`710022` are site-local — GB/T 2260
  has no codes for Taiwan's counties — ordered by the official 5-digit COUNTYCODE,
  which is preserved in each feature's `countyCode`. `store.js` no longer lists
  710000 as terminal.
- **City-level terrain images.** `fetch_terrain.py --cities` renders 331 city
  images at a 900px target width (z9×6, z10×29, z11×106, z12×32, z13×2; median
  140 KB). Province images are no longer stretched 4–5× when drilling into a city,
  which is what made county views look like mosaic tiles.
- **WebP terrain (Pillow `method=5`, quality 88).** PNG's RGBA rate of ~1 B/px put
  province images at 139 MB and would have put 331 city images at a further
  380 MB. WebP drops the province/national set to 16 MB and the whole
  `assets/terrain/` directory to about 100 MB, with a lossless alpha channel and
  1–2 RGB mean error. `meta.file` records the extension, and `map.js` reads it
  instead of concatenating `.png`.
- **Claude rice-paper theme.** A paper-coloured base (`--bg` #F4EFE4 and
  `--paper` #FBF8F0), an SVG `feTurbulence` grain at 4%, serif headings, ink
  `#2A251F`, terracotta `#C2603C` and olive `#77805F`, and 10/6 px radii. The
  terrain layer's opacity is a single variable (`--terrain-strength`),
  multiplied by 0.42 when the view has no sharp image of its own
  (`has-sharp-terrain`).

- **Progress snapshot for whoever picks this up next (in-repo, not in a note).**
  Measured 2026-10-15, because the honest answer to "is China complete?" is no, and
  the shape of what is missing matters more than the headline number:
  - The administrative skeleton **is** complete — 34 provinces, 475 cities,
    2,728 counties, 1 country; adcodes and `geo/` boundaries all present.
  - The register layer **is** complete — 2,196 entries carry national protected
    sites (`sights`) and 1,583 carry national-level ICH (`heritage`); ICH audited
    bidirectionally across 22 provinces with 0 discrepancies. Getting these two
    the right way round matters — an earlier draft of this same note swapped them.
  - **The prose layer is 35% done** — 1,146 of 3,238 entries have any of
    `customs` / `climate` / `layout` / `history` / `timeline` / `foods` / `people`.
    Ten provinces are at or near 100% (河南 175/175, 山东 153/153, 广东 144/144,
    山西 129/129, 安徽 119/121, 湖北 117/117, 江苏 109/109, 浙江 102/102,
    福建 94/94); **the other 22 are at exactly 0%** and show "待补充" when opened.
    香港 (1/19) and 澳门 (1/9) are nominally non-zero only because their province
    entries carry prose; their districts do not. 台湾 is 1/1 by definition — see below.
  - Images 974/3,238 (30%). 台湾 has only its province entry — DataV returns 404
    for 710000, so it cannot be drilled into; that is a source limit, not a bug,
    and it is why 台湾 counts as "complete" at n=1.
  - ~1,600 of those 24 provinces' entries already have ≥3KB of corpus available,
    so the prose layer needs running the pipeline, not more collection.
  This is recorded here and in `AGENTS.md` rather than in `tools/_corpus/`
  because that directory is gitignored (`.gitignore:14`) — a handoff note written
  there is invisible to a fresh checkout, which is how an earlier coordination
  file came to claim a lane was writing content dictionaries that no lane was
  actually writing.

- **The remaining 25 provinces built out: 2,066 entries carrying the national
  register layer** — 1,105 with 全国重点文物保护单位 `sights` and 883 with
  国家级非物质文化遗产 `heritage`. `data/places/` went from 1,170 to **3,238
  entries** (Beijing, Tianjin, Hebei, Inner Mongolia, Liaoning, Jilin,
  Heilongjiang, Shanghai, Jiangxi, Hunan, Guangxi, Hainan, Chongqing, Sichuan,
  Guizhou, Yunnan, Tibet, Shaanxi, Gansu, Qinghai, Ningxia, Xinjiang, Hong Kong,
  Macau, Taiwan). No content dictionaries were written for these provinces, so
  the entries carry skeleton fields plus the two S1 register layers; every entry
  cites its S0 boundary and an S2 article, and `validate.py` reports 0 problems.
  - **2,733 national protected-sites placements, 0 unmatched**, parsed from the
    22 《XX省境内的全国重点文物保护单位列表》 articles. Two structural faults in
    the parser had to be fixed first, both of which silently produced *empty*
    results rather than errors: the columns are header-driven per province
    (河北 orders 时代 before 所在地, so fixed positional indices read the wrong
    cell — 河北 went 0→290 placements, 重庆 0→64, 四川 0→261, 云南 0→170,
    贵州 0→80, 西藏 0→70, 宁夏 0→37), and the row styles differ (Jiangxi mixes
    one-cell-per-line with `||`-joined cells on the same page). Plus ~68
    reorganisation-era county aliases.
  - **2,199 ICH records fetched and indexed** across the 22 provinces, from the
    ihchina.cn register (`fetch_ih.py`, per-province paginated JSON), built into
    `{prefix}_ich_by_county.json` for the same engine the built provinces use.
  - **Province-direct county-level units now resolve.** 469001-469030 (Hainan)
    and 659001-659010 (Xinjiang) are city-level but DataV publishes no
    `{adcode}_full.json` for them, so they only exist as features *inside* the
    province boundary. Resolving children by `parent` rather than by adcode
    prefix was required: Hainan's 17 register rows had all been unmatched.
    Municipality districts (Beijing/Shanghai/Tianjin/Chongqing) have the same
    shape — 110101 东城区's parent is 110000, not any 1101xx city.
  - Notes on two boundaries: **710000 台湾省 genuinely returns HTTP 404** from
    DataV for its sub-divisions, so it has no city layer and only its own entry
    exists — the flagged special case, not a fetch failure. Hong Kong and Macau
    are outside both national registers, so their register layer is legitimately
    empty.

### Added (Shandong to the Henan standard, 37)

- **Shandong's `customs` went 66% → 100% and `layout` 96% → 99%** (63 entries
  touched). Shandong is a direct-JSON province — `"37"` is absent from
  `build_province_city.py`'s `PROV`, and the ten existing `content_37*.py`
  dictionaries hold only ten keys between them, which that engine's
  whole-field-replacement merge would turn into wipes — so the patch writes
  `data/places/37*.json` directly (`_sd_customs_layout.py`), the same lane as
  Henan (41). Every sentence was traced to one of four evidence classes before
  being written, and re-verified afterwards by re-reading the written text:
  - own-article prose (dialect, 名称由来, 特产, 非遗, 古镇, 历史沿革);
  - the **parent city's** article where it names the division — always labelled
    「（X市域）」/「（X市域值）」, the convention 89 Shandong entries already use;
  - the **national ICH register** (`_ih_shandong.json`, S1) for 13 entries whose
    `申报地区` is the division itself (莱芜梆子/锡雕/孟姜女传说, 徐福传说/茂腔,
    鲁派内画/淄博花灯会, 蓝关戏/莱州草辫/掖县滑石雕刻, 黄金溜槽堆石砌灶冶炼技艺,
    孙膑拳/景芝酒, 陶朱公传说/定陶皮影/二夹弦, 商羊舞/鄄城砖塑/鲁锦织造技艺,
    庄子传说/大平调/佛汉拳, 一勾勾, 沾化渔鼓戏/徐氏中医正骨, 阳信鼓子秧歌,
    临沭柳编);
  - the article infobox (`dialect`, `nameorigin`, `usedname`).
  Everything the corpus did not carry was left empty — 370685 招远市 has no
  geography section in either its own or its parent's article, so its `layout`
  stays blank rather than being padded from outside knowledge. Facts that were
  *checked and found absent*, and therefore not written, include 王羲之/洗砚池
  (371302 兰山区), 荀子/兰陵酒 (371324 兰陵县), 东昌湖/光岳楼 (371502 东昌府区),
  and the 峄县治所 claim for 370404 峄城区 — that one was written, then removed
  on re-check when the corpus turned out not to support it.
- **The 13 genuinely missing `climate` dicts were filled**, 91% → 100%. These
  divisions have no climate section and no `Template:<地名>气候数据` transclusion
  in their crawls (verified per file, not inferred), so the parent city's
  `climate` is copied with 「（X市域值）」 appended to every value
  (`_sd_climate_gap.py`) — the parent's numbers labelled as the parent's, never
  passed off as the division's own measurement. 环翠区 ← 威海市, 东港区/岚山区/
  五莲县/莒县 ← 日照市, and eight Linyi divisions ← 临沂市. Each parent value
  was confirmed present in the parent's own corpus first.

### Fixed

- **The terrain basemap no longer leaves white space, and no longer turns the
  sea into noise.** Thirteen separate user-visible defects, each found by
  looking at a screenshot rather than at a flag:
  - **Narrow screens left most of the viewport blank.** `.site-main` was
    `height: calc(100vh - 58px - 44px)` and, under 900px, `.map-container` was
    collapsed to `aspect-ratio: var(--map-aspect)`. On a 420x900 viewport the
    map ended at ~390px and the rest of the page was bare background. The page
    is now a flex column (header / map / footer) and the map takes whatever
    height remains — measured at 420x900: 0px above, 0px below, map 758px tall.
    `tools/check_terrain.cjs` asserts those two gaps.
  - **The national view still showed beige bands left and right.** The backdrop
    covered only China's own tile bounding box, and `fitExtent` fits that box to
    the viewport, so fitting by aspect left the page background showing on both
    sides (~20% at 1400x900) — the original complaint, unaddressed for the
    national view. The backdrop now covers East Asia and the western Pacific
    (`NATIONAL_EXTENT`, 11.25°E–180°E, 20°S–70°N) at z6 (3840x2816) instead of
    China at z7: z6 covers four times the area for 9.6 MB rather than 30, and
    still oversamples a 1400–1920px viewport about 1.8x. The western edge is a
    z6 tile boundary chosen so the backdrop still covers a 3440x1440 (21:9)
    viewport. Past 180°E the image simply stops (Web Mercator tiles cannot
    cross the antimeridian), so on ultra-wide screens the remaining sliver is
    covered by the `.map-ocean` rect, now shown under every flat view (it used
    to be world-map only).
  - **A missing source tile rendered as a solid sea-coloured rectangle.** The
    grid's initial value is 0.0, which reads as sea, so one 404 among the z6
    tiles put a 256px grey-blue box in the corner. Missing tiles are now filled
    from the z−1 parent, upscaled 2x: half the resolution, but the right place
    and the right tone. (In the event AWS was only failing intermittently — a
    re-run with the tiles then cached built all 660/660 — but the fill stays as
    the safety net.)
  - **The flat world map left bands of page background top and bottom.** The
    world frame is 2.65:1 and a widescreen container is ~1.75:1, so fitting by
    aspect necessarily leaves bands. They are now painted with `.map-ocean`
    (`#DDE7F3`) instead of the page background. The frame is **not** stretched
    to fill — that would squash every landmass by 12%.
  - **Bathymetry rendered as hillshade.** terrarium encodes the sea floor as
    negative elevation (ETOPO1), and the generator shaded it like terrain; at
    z9 the result was a grey-green speckle that dominated coastal provinces
    (Hainan's whole frame was speckle). The sea is now flat `SEA`, matching
    `.map-ocean` so the seam is invisible.
  - **Coastlines were a dashed line of sea-coloured holes.** The sea test was
    plain `e <= 0`, but terrarium quantises 0–1 m land to exactly 0 (Hong Kong's
    New Territories and the Pearl River Delta reclamation are full of it) and
    its near-shore plains carry ±1 m pixel noise with spurious −3/−9 blips
    (Jiangsu). A sea pixel is now one that is `e <= 0` **and** 4-connected to
    the image border: flood from the four edges, so inland depressions
    (Turpan, −154 m) stay land. Hong Kong alone had 1,827 sea-coloured holes
    before this; the remaining single-pixel fringe is removed by one 3×3
    majority vote over the mask.
  - **The hillshade ignored the slope it computed.** Horn's formula had
    `cos(az)·sin(alt)` where `sin(alt)·cos(slope)` belongs, so `slope` was
    calculated and never used — every non-flat pixel got the full 0–1 lighting
    swing, and the 0/1 elevation alternation along a coast turned into
    salt-and-pepper. It now uses the standard Lambert form and is normalised so
    flat ground sits at 0.5 (the old formula's average, so overall brightness is
    unchanged; the relief finally follows the terrain).
  - **Downsampling was point sampling, which re-imported the noise.** The
    render loop took every second pixel of a grid that had been filtered at full
    resolution, so half the pixels — noise included — were simply dropped.
    Analysis now happens at output resolution: 2×2 **block mean** first, then a
    5×5 median restricted to the ±20 m band, then the sea flood and hillshade.
    This is what actually removed the Hong Kong / Jiangsu dashed coast; the
    filters alone did not.
  - **Macau was a 11x upscale.** Every province used z9, but Macau spans 0.07°
    — 128px of source stretched across 1400px. `pick_zoom()` now raises the
    zoom until the source is at least 700px wide (capped at z9+6 = z15):
    Beijing/Ningxia (z10), Tianjin/Shanghai (z11), Hong Kong (z12) and
    Macau (z15) change; the other 28 provinces stay at z9, so the repository
    does not grow tenfold.
  - **The corrected hillshade was nearly invisible — the map looked blurry.**
    Normalising the Lambert output to flat = 0.5 divided the shading by
    `2·cos(alt)`, which cut its standard deviation from 0.354 (the old buggy
    formula's, which was too strong for the wrong reason) to 0.032: a 1:1
    scale pixel is ~4,300 m of ground at z6 and ~500 m at z9, so true slopes
    are only a few degrees. The generator now applies a vertical exaggeration
    that scales with pixel ground distance, `z_factor = 8·cell_m/500` — about
    69 at z6 (plateaus and basins on the national map), 8 at z9 (province
    ridges and valleys), 1 at z12 — and normalises by `2·sin(alt)` so flat
    ground still sits at 0.5 and overall brightness is unchanged.
  - **Macau's coastline was a white mesh.** From z13 the terrarium data is a
    DSM that includes building roofs and streets, and reclaimed-land streets
    sit at exactly 0 m, connected to the sea — the border flood painted whole
    blocks sea-coloured. The sea mask is now decided at a coarser scale
    (~60–70 m block mean) and then refined by the full-resolution `e <= 0`
    test, so the flood cannot leak down a street while the coastline keeps its
    real detail. Hillshade at z13+ is computed from a 3×3 mean of the grid, so
    building-scale relief does not show up as a dirty pattern.
  - **The city-level terrain was a mosaic.** City views were overlaying the
    province's z9 image upscaled 4-5x. They now show only the national backdrop,
    at 0.42 of the province opacity. A CSS class (`is-province`, set in
    `setTerrain`) drives the difference.
  - **The tile boundary showed as a dark vertical line.** The national
    backdrop and the province image were each drawn at 0.62 opacity and the
    backdrop was punched out by the province image's inverted alpha. In the
    feather band both were semi-transparent at once, so their coverage summed
    to `1-(1-0.62)² ≈ 0.86` — darker than either side (sampled across the seam:
    190 → 188 → 199). Both images now live in one `<g class="terrain-layer">`
    that is composited opaque and made translucent as a group, so opacity is
    uniform everywhere; the seam sample is flat at 197.

- **`store.js` no longer requests a boundary file it knows is absent.**
  `NO_CHILD` was a hand-maintained allowlist covering only Taiwan and Hubei's
  four province-direct units, and the request was otherwise suppressed by
  `canDrill`'s `level === "county"` short-circuit. The 144 new entries that are
  `level: city` *without* their own boundary — the municipality districts and
  the Hainan/Xinjiang province-direct units — fell through both, so every visit
  issued a request guaranteed to 404 (confirmed in the browser: 5 distinct 404s).
  `seedGeoMiss()` now derives the set from `data/index.json` itself (a
  province/city entry with no child entries cannot have a child boundary), so
  adding a province no longer requires editing that list.

- **`build_province_city.py` wrote every city twice and could silently drop a
  city's whole content.** Two separate defects in the newly generalised loop:
  each city was processed both as itself and as a child of the province
  (49 builds for Hainan's 30 entries); and naively de-duplicating with a `done`
  set made it *worse* — the province round claimed the province-direct units
  first, so their own round was skipped and they never read their own content
  dictionary (Hainan ended up with 29 of 30 entries unrewritten). The rounds are
  now planned as `(city, its own children)` up front, with a province never
  claiming its grandchildren and orphaned entries reported rather than dropped.
  One casualty of the intermediate state survived into a committed write —
  130105 新华区 (石家庄) lost both its national protected sites — and was caught
  **only** by `audit_new_provinces.py`, which flagged it simultaneously as an
  omission (毗卢寺 and 中国人民银行总行旧址 present in the register, absent from
  the entry) and a false claim. Rebuilding Hebei (179 entries) restored it, and a
  subsequent scan of all 22 provinces for "register rows exist but the entry's
  corresponding array is empty" reported 0. The lesson worth keeping: the
  bidirectional audit found a real content loss that `validate.py` and
  `qa_sources.py` both passed clean, because an empty `sights` array is a
  perfectly valid entry.

- **`commons_candidates.py` retries on transient TLS failure.** Wikimedia
  intermittently aborts with `SSL: UNEXPECTED_EOF_WHILE_READING` on this host
  (the same class of interruption that makes zh.wikipedia unusable over plain
  urllib); a single failure was discarding an entire entry's candidate set.

### Added (tooling)

- **`tools/check_25p_render.cjs`** — Playwright smoke test asserting the
  user-visible outcome for the new provinces: national protected-sites and ICH
  names actually present in the DOM, register tier labels and the sources
  section rendered, the drill-down chain intact, and no `pageerror` /
  `console.error` / failed request. 93 assertions, all passing.
- **`tools/_corpus/audit_new_provinces.py`** — bidirectional register audit for
  the 22 provinces (omissions *and* false claims), the two directions that
  `audit_ich_coverage.py` and `audit_heritage.py` cover for Hubei. Reports 0 in
  both directions across all 22; falsified deliberately (deleting one item from
  360102 东湖区) to confirm it actually detects an omission rather than passing
  vacuously.
- **`tools/_corpus/collect_image_candidates_lane.py`** and
  **`pick_images_lane.py`** — candidate collection plus rule-based selection for
  the new provinces. The candidates are a raw geosearch pool, not usable images:
  text-searching Commons by sight name returns cross-province hits (陵水黎族自治县
  469028's pool contained 白云山伍仙桥门岗 in Guangzhou and a Jiangsu jade
  artefact). Selection therefore requires the file name or description to
  actually mention the place (in Chinese or pinyin), caps at 3 images, and
  verifies each download decodes before writing. Hainan: 3 of 5 pooled entries
  qualified, 40 candidates discarded as mismatched; 陵水 correctly stays without
  images rather than taking a wrong one.
  Three further defects were found by asserting the *rendered* result rather than
  the file's existence, and each is worth recording because the file-level check
  passed:
  - **Originals were being written, 20-50x too large.** The first pass put the
    4-10 MB Commons originals on disk (nine images, 57 MB) where existing entries
    average 211 KB. Now the 1280px thumbnail is fetched instead (~3.5 MB total).
    Getting the thumbnail URL right took two corrections: the `imageinfo` `url`
    carries a `?utm_source=…` query string that a `$`-anchored regex rejected, so
    `thumb_url()` silently returned the *original* URL and the size fix appeared
    to work while changing nothing; and Commons accepts only fixed widths
    (320/640/800/1024/1280/1920/2560), returning 400 for anything else.
  - **The image field was named `file`, but `place.js` reads `src`.** All nine
    images were on disk with correct credits and licences, and every one rendered
    as an empty `<img src="">` — invisible to a check that looked for the files.
    Now matches `docs/数据规范.md` and the existing entries, `origin` included.
  - **Download validation required Pillow, which this venv does not have.** Moved
    to the project's existing convention (`fetch_images.py`: Content-Type plus
    magic bytes), which also catches the case a length check misses — an HTML
    error page is non-empty and would have been written as a `.jpg`.
  - **The candidate collector reported progress with two different rulers, and
    could lose an hour of work on interruption.** Three faults, found by asking
    why the job looked like it was slowing down when the per-province timings
    showed the opposite (Hebei's 179 entries finished faster than Beijing's 17):
    - `done` only incremented when an entry *yielded* candidates, so the 81% that
      yield nothing printed no progress at all — Inner Mongolia showed `20/116`
      while 94 entries passed silently.
    - The print condition `done % 10 == 0` stays true while `done` is unchanged,
      so the same `20/116` line repeated five or six times, reading as a stall.
    - The checkpoint was also keyed to `done % 10`, so a run of fruitless entries
      wrote **nothing** to disk; and `todo` was `entries - pool`, which treats
      "tried, found nothing" as "never tried" and re-scrapes it on every restart.
      Measured on the stop-and-resume: Beijing had run all 17 entries but only 11
      were recorded as tried, Hebei 65 of 179, Inner Mongolia 22 of 116.
    Now the pool file carries `{_tried, _pool}`, every entry logs `有图`/`空`
    against real attempts, and checkpoints are written by attempt count.
  - **Text search was doing almost all the work and returning almost nothing.**
    Each entry unconditionally ran one geosearch plus six sight-name text
    searches. Measuring first: of Hebei's 112 place-matching candidates, 108 came
    from geosearch and the text stage rescued only 4 entries — while 39 of 65
    entries got nothing but cross-province noise from it. Text search is now a
    fallback that runs only when geosearch found no matching candidate, and stops
    early once five are in hand. Measured on Liaoning: 1-2 API calls per entry
    instead of 7, ~6 s/entry against ~14 s. Raising the geosearch radius from
    15 km to 40 km was also tested and did **not** help — 平山县, 井陉县 and
    元氏县 return zero candidates at either radius, because Commons geosearch
    only sees geotagged photos and those counties have none. That is a limit of
    the source, not a tunable parameter, so the fix was to stop paying for
    searches that cannot succeed.
  - **Satellite and aerial imagery passed the place-name rule.** 平陆县's only
    "match" was `File:Yuban Ancient Salt Road in 1970 by CORONA satellite.jpg` —
    a 1970 reconnaissance satellite frame, admitted because its description
    happens to contain the county name. These are not photographs of the place,
    so `CORONA`/`satellite`/`aerial`/`NASA`/`Landsat`/`Sentinel` titles are now
    rejected outright; 平陆县 drops from 1 image to none. 山西's other three picks
    verified as correct against the register (砥洎城坩埚城墙→阳城,
    崔府君庙→陵川, 二仙庙/定林寺→高平).
  - **Four more classes of wrong image, found by reading the picks instead of
    trusting the count.** After the 25-province download, 13 images were wrong and
    each type is now excluded:
    - **Wikipedia page banners and station photos.** 铁岭市's only image was
      `File:Tieling banner.jpg`, a category banner; 双塔区's were
      `File:Exit A of Shuangta Station` and `Platform of L1 Shuangta Station` —
      **Shenyang metro** exits, matched only because the station shares the name
      of 朝阳's 双塔区. A homonym the name rule structurally cannot see. Blank
      numbering now also spans 怀宁县/明光市/无为市 railway stations.
    - **Museum interiors holding objects from elsewhere.** 武安市 and 安乡县 both
      matched `National Museum of China`, and 大同市's `永固陵石券门（现藏中国国家博物馆）`
      — photographs of cases in Beijing, admitted because the description records
      where the artefact ended up. Deliberately **not** a blanket `博物馆` ban:
      合肥市's 安徽省博物馆陈列大楼, 北关区's 中国文字博物馆（安阳市北关区）and
      万柏林区's 中国煤炭博物馆 are all buildings that really are in those places,
      so only national-level collections and "现藏国家博物馆" phrasing are filtered.
    - **Schematic diagrams.** 西安市's `西安城墙各城门平面图示.png`,
      玛纳斯县's `玛纳斯古城遗址示意图.jpg`, 合浦县's `合浦汉墓群分布图` — maps and
      line drawings, not photographs.
    - One over-correction avoided: an earlier attempt to require the match on the
      **title alone** would have discarded 永年区's 弘济桥, 定州市's 定州贡院 and
      山海关区's 天下第一关 photographs. Commons names those in pinyin while the
      description carries the Chinese, and `PINYIN` only covers some 45 cities. The
      rule keeps title-or-description; the exclusions above do the real work.
    13 files and their references were removed; the six entries left with no image
    are correct rather than incomplete.
- **`tools/check_lane_images.cjs`** — asserts the *rendered* result for every image
  in the lane: that the figure area really contains `<img>` elements and that each
  one decodes (`naturalWidth > 0`), waiting on `load`/`error` rather than sleeping.
  Covers 252 entries / 563 images. It exists because two earlier defects were
  invisible to a file-existence check, and it immediately caught two more things a
  manual look would have missed.
  - Writing it surfaced a trap in the test itself: `page.evaluate` wiping
    `document.body` removed `#panel-body`, so `render()` threw at
    `title.textContent` and every image read as broken — a harness bug that looked
    exactly like a data bug. It now creates only the missing nodes.
  - **`d3 is not defined` is a sandbox artifact, not a defect.** `index.html`
    loads d3 from jsDelivr and this environment has no outbound network, so
    `map.js`/`app.js` abort and no images appear. `place.js` and `store.js` use no
    d3 on the image path, so the check drives `Store.place()` + `PlaceView.render()`
    directly — the same code path the page uses. Worth stating plainly: the earlier
    "93 assertions all passing" browser runs predate the network being cut, and any
    visual check claiming a screenshot today would be checking an unrendered page.

### Added (fields)

- **Shanxi (14) weak fields.** The brief's premise turned out to be inverted:
  Shanxi has only 15 corpus files for 129 entries, and of the 14 entries that
  *have* a corpus and an empty `customs`, the corpus contains no folk-custom
  material at all — 城区/矿区/郊区 and eight other counties hold only area,
  population and administrative divisions. Those stay empty rather than being
  padded. Two entries had real material and were filled: 140581 高平市
  `layout` (terrain, from its 4,581-character article) and 140602 朔城区
  `history` + `alias` (马邑/朔县 lineage, from the parent city's article).

### Fixed (same-name districts, Henan-standard alignment pass)

- **The register index attached one city's heritage sites to another city's
  identically-named district.** `build_index_nhi_cn.py` resolved a place name
  through a bare `name -> adcode` dict, so a district name shared by two cities
  could hold only one entry (last write wins) and the loser's sites landed on
  whichever survived. Two visible cases: Xuzhou's Gulou (320302) carried all six
  of Nanjing's Gulou (320106) sites while Nanjing's own entry had none, and
  Cangzhou's Xinhua (130902) carried Shijiazhuang's two. The `where` string in
  the register carries the city, so the resolver now keeps every adcode per name
  and selects the one whose parent city matches; the city name is matched
  shortest-first because a greedy match reads 济南市市中区's qualifier as
  济南市市. Rebuilding 13/32/33/35/44 leaves 0 unmatched in each and moves the
  sites to the right entries.

- **Two defects in `build_province_city.py` silently dropped authored content.**
  `load_content` globbed `content_{city}[a-z]*.py`, which never matches
  `content_441201.py` (digits are not `[a-z]`), so Sihui (441284)'s content was
  dropped; the earlier `[a-z]?*` attempt never worked either, since fnmatch
  treats `?` as exactly one character rather than optional. Separately, Ningbo's
  330205 and 330211 dictionaries were keyed inside `content_330100.py` — the
  Hangzhou file — so the engine never loaded them and both entries built empty.
  The glob is now the adcode's first four digits (province + city covers the
  city and all its districts without bleeding into neighbours). A reachability
  check was added at the end of each province run: a `CONTENT` key with no
  matching `data/places/{adcode}.json` now warns instead of vanishing, so this
  class of loss cannot recur silently.

### Added (climate, from a channel the corpus crawl missed)

- **11 climate entries filled from the transcluded `{{<地名>气候数据}} templates.**
  Chinese Wikipedia keeps county climate tables *outside* the article body, in
  `Template:<地名>气候数据`, so a raw-wikitext crawl of the article sees only the
  transclusion line and climate looks unsourced — this is why `climate` coverage
  stayed low across every built province. The template is what the article
  actually renders, so it is part of the entry's own S2 source and is cited as
  such. Only values the template states directly are taken; the parser keeps
  monthly mean highs (`Jan high C`) separate from true extremes
  (`Jan record high C`), so 无锡's 32.4℃ July average is never mislabelled as an
  extreme, and extremes are written only when real record fields exist.
  Province-level entries are skipped because their template is the capital's
  data. `tools/_corpus/_climate_from_template.py` proposes, `_climate_apply.py`
  fills only empty `climate` and is idempotent.

### Added (images)

- **632 freely-licensed images selected for the four provinces**, each chosen
  only when the file name or description actually names the entry or one of its
  sights — a bare geosearch pool is not usable, since it returns cross-city
  hits (see the parallel session's note on 陵水). Each carries caption, credit,
  license and the Commons file page. Guangdong and Zhejiang already had climate
  data, so the template channel was redundant there; 32/34/42 were the net gain.

### Fixed (existing, from the earlier Henan reconciliation)

- **Henan (41) national protected-sites register reconciled and repaired.**
  The province's entries predated the register pipeline and `_index/` held no
  `41_` index at all (the un-prefixed `nhi_*`/`ich_*` files are Hubei's), so
  nothing had ever been audited against the national lists. The 420-row
  《河南省境内的全国重点文物保护单位列表》 register (batches 1-8 =
  13/3/14/21/46/92/169/62, matching the article's own 420 total) was parsed and
  reconciled bidirectionally against the 175 entries:
  - **234 missing national sites placed** and **11 mislabelled ones upgraded**,
    across 85 entries; coverage went from 254/420 to **420/420 rows matched**
    (406 exact + 14 name variants), national-level `sights` claims from 316 to
    558.
  - **4 factual errors corrected** (`tools/_corpus/fix_henan_errors.py`): three
    provincial sites were labelled national — 嵩阳书院 (登封), 五岩寺石窟 and
    鹤壁集古瓷窑遗址 (鹤壁), none of which appear in the 420-row register; and
    超化吹歌's note claimed the first batch (2006) where ihchina and the
    province's own second-batch register place it in the second (2008).
  - `tools/_corpus/build_henan_nhi.py` (idempotent, same mechanical conventions
    as `build_province_city.py`) and `_hn_where_map.py`, which resolves the
    register's 所在 column — obsolete county names (偃师市→偃师区, 淮阳县→淮阳区,
    许昌县→建安区, 陕县→陕州区, 孟津县→孟津区), city-qualified district names and
    multi-place rows — against the adcodes actually present in `data/places/`,
    failing loudly rather than guessing. Unmapped values: 0.
  - Gates after the repair: `validate.py` 1,170 entries 0 problems;
    `qa_sources.py 41` 0 problems, heritage coverage 83%→85%.

### Added

- **Jiangsu (32), Zhejiang (33), Fujian (35) and Guangdong (44) built out end
  to end: 4 provinces + 55 prefecture cities + 390 counties, 449 entries
  mechanically enriched with 1,151 of 1,170 carrying content.** Same pipeline
  as Shanxi: national protected-sites registers parsed from the four
  《XX省境内的全国重点文物保护单位列表》 articles (251+281+169+133 placements,
  0 unmatched after reorganization-era alias maps, traditional-character
  normalization and a sliding-suffix resolver for decorated locations), the
  national ICH register from ihchina.cn (161+257+147+165 placements), and 51
  per-city curated content dictionaries written by parallel agents from the
  wiki_cn corpus.
  - `tools/_corpus/build_index_nhi_cn.py` and `build_index_ich_cn.py`: the
    register index builders, generic over the four provinces; both tables'
    layout styles (Guangdong's batch-section headers vs Jiangsu/Zhejiang/
    Fujian's flat sortable tables) are handled, and batches are never guessed
    when the list article does not state them.
  - `tools/_corpus/build_province_city.py`: the mechanical engine,
    `build_shanxi_city.py` generalized to multi-province use, now also
    covering province-level entries (cross-province register items such as the
    Grand Canal land in the province bucket) and deduplicating agent-written
    `sights_extra` against the register (31 duplicates removed).
  - `tools/_corpus/content_{32,33,35,44}*.py`: the 51 content dictionaries,
    each distilled only from its entry's own corpus article; stub corpora
    (disambiguation pages) left empty rather than fabricated.
  - Four province-level entries written to the Henan template: full stats
    (area/population/GDP with national ranks), climate, admin, history,
    10-11-item timelines, layout, customs, people, foods and world-heritage
    sights, all sourced to the province articles.
  - Gates: `validate.py` 1,170 entries 0 problems; `qa_sources.py
    32/33/35/44` 0 problems; `build_index.py` rebuilt;
    `tools/check_4p_render.cjs` (new, Playwright) renders all four province
    entries plus 南京/深圳/玄武区/顺德区 in a real browser — 20 assertions
    PASS, no pageerror/requestfailed.
- `tools/new_place.py`: `direct_children()` returns `[]` when a geo file's
  only feature is the adcode itself (东莞/中山 have no sub-divisions and
  DataV has no `_full.json` for them); the engine then cites the parent's
  boundary instead of listing the city as its own district.
- `geo/441900.json`, `geo/442000.json`: plain DataV boundaries for the two
  no-subdivision prefecture cities.

### Fixed

- `build_province_city.py` `load_content` globbed `content_{prefix}{city}`
  where `city` is already a 6-digit adcode, producing patterns like
  `content_32320100*` that matched nothing; all content dictionaries were
  silently ignored until the fix.
- 10 sub-2KB corpus files were disambiguation pages or wrong-place articles
  (南京/徐州/福州 鼓楼区, 南通 通州区, 连云港 海州区, 宁波 江北区/镇海区,
  舟山 普陀区, 龙岩 永定区, 广州 白云区); refetched from the correct
  disambiguation-target titles via crawl4ai.

### Changed

- **Shanxi (14) built out end to end: 1 province + 11 prefecture cities + 117
  counties, all with substantive content.** Following the Anhui/Shandong
  pipeline, 129 entries went from empty skeletons to `草稿` entries with
  summary, statistics, history, timeline, sights, people, heritage, foods and
  tiered sources. All figures and claims are distilled from a local corpus of
  Chinese Wikipedia raw wikitext fetched with crawl4ai (125 place articles plus
  disambiguation-title variants); nothing was written from model memory.
  - `tools/_corpus/build_shanxi_city.py`: a generic engine that merges the two
    S1 register indexes and per-city curated content dictionaries
    (`content_14*.py`) into entry JSON. It places every 全国重点文物保护单位
    (527 sites across 128 city/county buckets) into `sights` with batch, year,
    era and category, every national intangible-cultural-heritage item
    (181 placements in 82 buckets) into `heritage`, and assembles `sources`
    with tier labels: DataV boundary GeoJSON (S0), ihchina.cn (S1) where a
    heritage list exists, the entry's own Wikipedia article and the
    Shanxi protected-sites list article (S2). Content agents that die mid-run
    can never regress register coverage, because the mechanical layer is
    idempotent and independent of the dictionaries.
  - `tools/_corpus/audit_shanxi_heritage.py` (查错): every national-level
    heritage claim in 14* is checked against the ihchina register — name
    normalization, base-name match, batch and year. 181 claims, 0 problems.
  - `tools/_corpus/audit_shanxi_ich_coverage.py` (查漏): every register item
    parsed from ihchina must appear in its bucket entry's `heritage`. The two
    directions together prevent silent omissions. Both pass.
  - `tools/_corpus/build_index_shanxi_ich.py` fixes while placing the register:
    locality resolution prefers the longest match with a later text position
    (堆锦 was landing in the province bucket via 山西省长治市堆锦研究所),
    in-bucket duplicates dedupe on (name, batch, year), and ihchina's
    non-standard code 990434 maps to 上党区.
  - Gates: `validate.py` 725 entries 0 problems; `qa_sources.py 14` 128
    entries checked, 0 problems (per-item `source` present on every sights /
    people / timeline entry); `build_index.py` rebuilt.
- `tools/fetch_images.py`: additive `--prefix` flag to batch-process one
  province's entries (e.g. `--prefix 14`) without touching other provinces.
- **Shanxi (14) image pass.** 125 freely licensed photographs from Wikimedia
  Commons (CC0 / CC BY / CC BY-SA / public domain) across 54 entries — the
  province, all 11 prefecture cities and 42 counties — each carrying its own
  `caption`, `credit`, `license` and file-page `source`. Candidates were
  gathered by geosearch around each entry's center plus text search on its
  headline sights, then curated per city: same-name mismatches (Nanjing's
  清凉山, Changsha's 保宁寺, Hanoi's 镇国寺, Korea's 五台山, Japanese temples)
  were rejected entry by entry, and headline landmarks (云冈石窟 Cave 20,
  应县木塔, 悬空寺, 南禅寺/佛光寺, 鹳雀楼, 壶口瀑布, 恒山, 永乐宫) are covered.
  `tools/_corpus/collect_image_candidates_14.py` and
  `tools/_corpus/apply_images_14.py` (candidate collection and curation
  apply) plus `tools/check_shanxi_render.cjs` (browser regression asserting
  sights/heritage/dedup and decoded gallery images) support the pass.

### Changed

- `140000` 山西省 rewritten and verified: population 3,445.96万 ranking 18th
  (2024), area 156,000 km² (20th), GDP 25,495.70亿元 (20th, 2025), 53,875
  immovable cultural relics with 531 national-level sites (most of any
  province), 3 World Heritage sites (平遥 1997, 云冈 2001, 五台山 2009), 叶斗峰
  3,061.1 m as North China's highest peak, the 晋阳起兵 dated to 617 (the
  619 figure in the corpus is a transcription error), and a heritage list of
  5 province-bucket national ICH items (晋剧, 杨家将传说, 琉璃烧制技艺, and
  two 面食技艺 items shared under Ⅷ-160), each with register number and
  batch. 20 sights and 6 people carry their own sources; status stays `草稿`
  under the S2-primary policy.

### Fixed

- Register batches were rendered as 「第第五批批」 when the stored batch already
  contained 「第…批」; the engine now inserts the stored form verbatim
  （全国重点文物保护单位（第五批，2001）） and the audit needle was corrected to
  match. The self-consistent pair of bugs had passed both automated checks and
  was caught by manual spot-reading — noted here as a reminder that audits
  sharing an assumption with the builder cannot falsify it.
- Content dictionaries may transcribe traditional characters from the
  mixed-script corpus (師曠, 衛周祚); the engine now normalizes a conservative
  one-to-one traditional→simplified map (~90 unambiguous characters) when
  merging, leaving register data untouched.

### Added

- **Anhui (34) image pass.** Every one of the six prefecture cities that had no
  photograph now has freely licensed imagery, and the province entry grew from
  two images to six. 36 new images were added across 15 entries, all from
  Wikimedia Commons under CC0 / CC BY / CC BY-SA / public domain, each carrying
  its own `credit`, `license` and file-page `source`:
  - `341000` 黄山市 0 → 5 (黄山云海, 黄山, 西递, 屯溪老街, 胡开文墨庄)
  - `340600` 淮北市 0 → 2 (柳孜运河遗址, 城区眺望)
  - `340700` 铜陵市 0 → 3 (天井湖, 城区景观, 铜官山)
  - `341200` 阜阳市 0 → 3 (颍州西湖, 格拉条, 城市天际线)
  - `341300` 宿州市 0 → 3 (皇藏峪, 灵璧石, 宿州站)
  - `341500` 六安市 0 → 3 (天堂寨, 大别山, 佛子岭水库)
  - `340000` 安徽省 2 → 6 (增 九华山, 天柱山, 齐云山全景, 齐云山玉虚宫)
  - 8 further counties: `341021` 歙县 3, `341004` 徽州区 2, `340181` 巢湖市 2,
    `340123` 肥西县 2, `340621` 濉溪县 1, `340826` 宿松县 1, `341721` 东至县 1,
    `341523` 舒城县 1.
  Anhui `images` coverage rose from 35% to 46% of city/county entries.
- **Anhui (34) county-wide image pass: coverage 46% → 88%.** A second sweep
  gave 105 more freely licensed Commons photos across 46 city/county entries
  (39 by place-name match, 52 by GPS-inside-the-county-boundary polygon check
  against the DataV GeoJSON, 9 by romanised-name match guarded by
  Anhui/prefecture/polygon, 1 by sight-name-in-title, 4 from Commons category
  members). Maps (广西怀远舆图), locator PNGs, disaster shots and duplicate
  re-uploads are explicitly rejected; counties whose only photos fail these
  checks (14 mostly-urban districts) are left imageless per 宁可无图.
  `images` now stands at 106/120 entries (88%); `people` 68/120 (56%),
  `foods` 75/120 (62%), `climate` 62/120 (51%) — people and heritage were
  already at their register/wiki-source limits, and GI products
  (沱湖螃蟹→五河, 凤丹→义安, 天柱山瓜篓籽→潜山 …) were anchored to counties
  the prefix matcher had missed.
- `340000` 安徽省 gained a `heritage` list (12 national-level intangible
  cultural heritage items: 黄梅戏, 徽剧, 徽州三雕, 宣纸, 徽墨, 歙砚, 凤阳花鼓,
  花鼓灯, 池州傩戏, 青阳腔, 徽派民居营造技艺, 万安罗盘), sourced to
  `ihchina.cn` (S1), plus UNESCO World Heritage entries for 黄山 and 西递宏村.
- `341000` 黄山市 `sights` gained its headline attractions — 黄山 (World Heritage),
  皖南古村落（西递、宏村）(World Heritage), 齐云山 and 屯溪老街 — which the
  earlier 全国重点文物保护单位-only list had omitted.
- `tools/qa_sources.py`: a stricter complement to `validate.py`. It requires a
  per-item `source` URL on every `sights` / `people` / `timeline` entry and
  prints field-by-field coverage across the Henan city/county entries, so
  enrichment progress is measurable rather than anecdotal.
- `tools/check_anhui_render.cjs`: browser-render regression for the 15 Anhui
  entries touched above. It asserts the user-visible result, not an internal
  flag — every `.gallery img` decodes (`naturalWidth > 0`, after scrolling to
  defeat `loading="lazy"`), imageless entries render no 实物图 section, 黄山市's
  headline sights and the province `heritage` list are actually on the page, and
  no `pageerror` / `console.error` / `requestfailed` occurs. Run with a local
  server on 8777; exit 1 on any failed assertion.

### Changed

- `341000` 黄山市 and `340000` 安徽省 now cite the UNESCO World Heritage Centre
  (S1) for 黄山 and 皖南古村落, in addition to the existing Wikipedia (S2) sources.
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

### Changed (public access and first GitHub release)

- **Cloudflare Access login removed from the site.** The two self-hosted Access
  applications that gated the whole site since 2026-10-22 — `huanyu-tuzhi` for
  `huanyu-tuzhi-4z4.pages.dev` and `huanyu-tuzhi-wildcard` for
  `*.huanyu-tuzhi-4z4.pages.dev` previews — were deleted on 2026-12-22.
  (Later the same day two deny-only Access applications were added for the
  retired pages.dev hostnames; see the custom-domain entry above.)
  `docs/部署-Cloudflare.md` now records the public state and keeps the steps
  for optionally re-enabling Access.
- **Published as a public GitHub repository** at
  <https://github.com/yidoer/huanyu-tuzhi> (code MIT, prose and structured
  content CC BY-SA 4.0, images under their own licences; see `LICENSE`,
  `LICENSE-CONTENT`, `NOTICE`).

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

## [Unreleased]

### Added

- Corpus-derived prose for all 3238 entries: summaries, climate blocks,
  layouts, customs, timelines and foods for every province-level entity,
  including the 18 Hong Kong districts and 8 Macau parishes, each fact
  traced to the entry's own Chinese Wikipedia corpus.
- Generator layer (`_gen_layout_customs.py`) extracting layout/customs
  sections deterministically: 430 layout + 147 customs entries in this
  round; 28 provinces at 98-100% layout coverage against the Henan
  baseline.
