# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- 河南省 (410000) and 郑州市 (410100) entries: full sourced content — summary, key
  statistics, climate, history, historical timeline, urban layout, local customs,
  scenic sites (with protection levels), historical figures, intangible cultural
  heritage, local foods, sub-district lists, and locally-hosted images with
  credit/license/source.

### Changed

- Replaced the two demonstration entries with fully sourced drafts (`status: 草稿`).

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
