#!/usr/bin/env node
/*
 * check_site_acceptance.cjs — 寰宇图志真实浏览器全站验收
 *
 * 用法：
 *   python -m http.server 8777 --bind 127.0.0.1   # 仓库根目录，另开一个窗口
 *   node tools/check_site_acceptance.cjs
 *
 * 退出码：
 *   0 = 所有适用断言通过，且没有未解释的 pageerror / console.error /
 *       requestfailed / 4xx-5xx 响应
 *   1 = 本地服务不可用，或存在失败断言 / 未解释的浏览器错误
 *   2 = 脚本自身的异常（例如 Playwright 启动失败）
 *
 * 断言对象是用户看得见的结果，而不是内部标志：
 *   - 正文长度、可见错误提示、面包屑文字、子级 chip 的实际点击
 *   - #map 内 SVG 的 path 数与 getBoundingClientRect()
 *   - 地图截图的像素方差（地图像素非空，不只查 DOM）
 *   - 球体/平面、昼夜图层切换前后的截图哈希与可见图层
 *   - 3D 视图的 canvas 宽高与截图变化
 *   - 移动端 documentElement.scrollWidth 与关键区块布局
 *
 * 已知预期 404（只排除这一种）：末端条目的 geo/{adcode}.json 404。
 * store.js 会捕获它并缓存到 geoMiss；如果网页把其它 404 也当成正常，
 * 本脚本不会替它掩盖。
 */
"use strict";

const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");
const zlib = require("zlib");
const crypto = require("crypto");

const BASE = (process.argv[2] || "http://127.0.0.1:8777").replace(/\/+$/, "");
const OUT = path.join(process.cwd(), "tmp", "accept", "render");
const SHOT = path.join(OUT, "screens");
const REPORT = path.join(OUT, "report.md");
const VIEWPORT = { width: 1280, height: 900 };
const MOBILE = { width: 390, height: 844 };
const BODY_MIN = 500;

fs.mkdirSync(SHOT, { recursive: true });

// ---------- 结果记录 ----------
const results = { pass: 0, fail: 0, skip: 0 };
const byCategory = new Map();
const failures = [];
const skips = [];
const provinceResults = [];
const searchResults = [];
const interactionResults = [];
const mobileResults = [];
let worldBodyLen = 0;
const runtime = {
  pageErrors: [],
  consoleErrors: [],
  requestFailures: [],
  httpErrors: [],
  externalRequests: [],
};
let eventSeq = 0;
let page = null;
let indexMap = new Map();
let childrenMap = new Map();
let grandChildrenMap = new Map();
let leafAdcodes = new Set();

function category(name) {
  if (!byCategory.has(name)) byCategory.set(name, { pass: 0, fail: 0, skip: 0 });
  return byCategory.get(name);
}

function record(cat, ok, label, detail, url) {
  const c = category(cat);
  if (ok) {
    results.pass++;
    c.pass++;
  } else {
    results.fail++;
    c.fail++;
    failures.push({ cat, label, detail: detail == null ? "" : String(detail), url: url || (page ? page.url() : BASE) });
    console.log(`  ✗ [${cat}] ${label}${detail ? " — " + String(detail).slice(0, 220) : ""}`);
  }
}

function skip(cat, label, reason, url) {
  results.skip++;
  category(cat).skip++;
  skips.push({ cat, label, reason: reason || "", url: url || (page ? page.url() : BASE) });
}

// ---------- PNG 像素统计（无第三方图像库） ----------
function pngStats(buf) {
  if (buf.length < 24 || buf.toString("ascii", 1, 4) !== "PNG") {
    throw new Error("不是 PNG");
  }
  let off = 8;
  let width = 0, height = 0, bitDepth = 0, colorType = 0, interlace = 0;
  const idat = [];
  while (off < buf.length) {
    const len = buf.readUInt32BE(off);
    const type = buf.toString("ascii", off + 4, off + 8);
    const data = buf.subarray(off + 8, off + 8 + len);
    if (type === "IHDR") {
      width = data.readUInt32BE(0);
      height = data.readUInt32BE(4);
      bitDepth = data[8];
      colorType = data[9];
      interlace = data[12];
    } else if (type === "IDAT") {
      idat.push(data);
    } else if (type === "IEND") {
      break;
    }
    off += 12 + len;
  }
  if (bitDepth !== 8 || interlace !== 0) throw new Error(`不支持 PNG bd=${bitDepth} interlace=${interlace}`);
  const channels = { 0: 1, 2: 3, 4: 2, 6: 4 }[colorType];
  if (!channels) throw new Error(`不支持 PNG colorType=${colorType}`);
  const raw = zlib.inflateSync(Buffer.concat(idat));
  const stride = width * channels;
  const pixels = Buffer.alloc(height * stride);
  let pos = 0;
  const paeth = (a, b, c) => {
    const p = a + b - c;
    const pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
    return pa <= pb && pa <= pc ? a : (pb <= pc ? b : c);
  };
  for (let y = 0; y < height; y++) {
    const filter = raw[pos++];
    const row = raw.subarray(pos, pos + stride);
    pos += stride;
    const prev = y ? pixels.subarray((y - 1) * stride, y * stride) : null;
    const cur = pixels.subarray(y * stride, (y + 1) * stride);
    for (let x = 0; x < stride; x++) {
      const a = x >= channels ? cur[x - channels] : 0;
      const b = prev ? prev[x] : 0;
      const c = prev && x >= channels ? prev[x - channels] : 0;
      let v = row[x];
      if (filter === 1) v += a;
      else if (filter === 2) v += b;
      else if (filter === 3) v += Math.floor((a + b) / 2);
      else if (filter === 4) v += paeth(a, b, c);
      cur[x] = v & 255;
    }
  }
  let n = 0, sum = 0, sum2 = 0;
  const colors = new Set();
  const stepX = Math.max(1, Math.floor(width / 180));
  const stepY = Math.max(1, Math.floor(height / 140));
  for (let y = 0; y < height; y += stepY) {
    for (let x = 0; x < width; x += stepX) {
      const i = y * stride + x * channels;
      const r = pixels[i];
      const g = pixels[i + 1] ?? r;
      const b = pixels[i + 2] ?? r;
      const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      sum += lum;
      sum2 += lum * lum;
      n++;
      colors.add(`${r >> 3},${g >> 3},${b >> 3}`);
    }
  }
  const mean = n ? sum / n : 0;
  return {
    width, height,
    mean: +mean.toFixed(2),
    sd: +Math.sqrt(Math.max(0, sum2 / n - mean * mean)).toFixed(2),
    colors: colors.size,
  };
}

function shotHash(buf) {
  return crypto.createHash("sha256").update(buf).digest("hex").slice(0, 16);
}

// ---------- 运行时错误收集 ----------
function isLeafGeoUrl(url, status) {
  if (status !== 404) return false;
  let p;
  try { p = new URL(url).pathname; } catch (_) { return false; }
  const m = p.match(/\/geo\/(\d{6})\.json$/);
  return !!(m && leafAdcodes.has(m[1]));
}

function eventUrl(e) {
  return e.url || e.pageUrl || "";
}

function prettyEvent(e) {
  const bits = [];
  bits.push(`[${e.kind}]`);
  if (e.status) bits.push(`HTTP ${e.status}`);
  bits.push(eventUrl(e));
  if (e.pageUrl && e.pageUrl !== e.url) bits.push(`(页面 ${e.pageUrl})`);
  if (e.text) bits.push(e.text);
  return bits.join(" · ");
}

function eventIsExpected(e) {
  if (e.kind === "http") return isLeafGeoUrl(e.url, e.status);
  if (e.kind === "console") {
    const u = e.url || "";
    return isLeafGeoUrl(u, 404) && /404|Failed to load resource|无法加载/i.test(e.text || "");
  }
  return false;
}

function allUnexpectedEvents() {
  return [
    ...runtime.pageErrors,
    ...runtime.consoleErrors,
    ...runtime.requestFailures,
    ...runtime.httpErrors,
  ].filter((e) => !eventIsExpected(e)).sort((a, b) => a.seq - b.seq);
}

function unexpectedSince(seq) {
  return allUnexpectedEvents().filter((e) => e.seq > seq);
}

function expectedGeo404s() {
  const seen = new Set();
  const out = [];
  for (const e of [...runtime.httpErrors, ...runtime.consoleErrors]) {
    if (!eventIsExpected(e)) continue;
    const u = eventUrl(e);
    if (!seen.has(u)) { seen.add(u); out.push({ url: u, event: e }); }
  }
  return out;
}

function attachPageListeners(p) {
  p.on("pageerror", (err) => {
    runtime.pageErrors.push({ seq: ++eventSeq, kind: "pageerror", pageUrl: p.url(), text: err.message });
  });
  p.on("console", (msg) => {
    if (msg.type() !== "error") return;
    const loc = msg.location && msg.location();
    const text = msg.text();
    const url = (loc && loc.url) || "";
    const e = { seq: ++eventSeq, kind: "console", pageUrl: p.url(), url: url || p.url(), text };
    runtime.consoleErrors.push(e);
  });
  p.on("requestfailed", (req) => {
    const failure = req.failure && req.failure();
    runtime.requestFailures.push({
      seq: ++eventSeq, kind: "requestfailed", pageUrl: p.url(),
      url: req.url(), text: (failure && failure.errorText) || "request failed",
    });
  });
  p.on("response", (res) => {
    if (res.status() < 400) return;
    runtime.httpErrors.push({
      seq: ++eventSeq, kind: "http", pageUrl: p.url(),
      url: res.url(), status: res.status(), text: res.statusText() || "",
    });
  });
  p.on("request", (req) => {
    let u;
    try { u = new URL(req.url()); } catch (_) { return; }
    if (!/^https?:$/.test(u.protocol)) return;
    if (u.hostname === "127.0.0.1" || u.hostname === "localhost") return;
    runtime.externalRequests.push({
      seq: ++eventSeq, kind: "external", pageUrl: p.url(),
      url: req.url(), text: `站外请求（${req.resourceType()}）`,
    });
  });
}

// ---------- 页面导航与读取 ----------
async function settle(ms = 220) {
  await page.waitForLoadState("networkidle", { timeout: 4000 }).catch(() => {});
  await page.waitForTimeout(ms);
}

async function waitForMapRoute(code, name, timeout = 25000) {
  const expectedHash = code === "world" ? "#/" : `#/${code}`;
  try {
    await page.waitForFunction(({ expectedHash, name }) => {
      if (location.hash !== expectedHash) return false;
      const bc = document.querySelector("#breadcrumb");
      const cur = bc && bc.querySelector(".cur");
      const title = document.querySelector("#panel-title");
      if (!cur || cur.textContent.trim() !== name) return false;
      if (!title || title.textContent.trim() !== name) return false;
      const svg = document.querySelector("#map svg");
      const rect = svg && svg.getBoundingClientRect();
      return !!(svg && rect && rect.width > 100 && rect.height > 100 &&
        svg.querySelectorAll("path").length > 0);
    }, { expectedHash, name }, { timeout });
    return true;
  } catch (_) {
    return false;
  }
}

async function go(code, name) {
  const hash = code === "world" ? "#/" : `#/${code}`;
  await page.evaluate((h) => {
    if (location.hash !== h) location.hash = h;
  }, hash).catch(() => {});
  const ok = await waitForMapRoute(code, name);
  await settle();
  return ok;
}

async function readPage() {
  return page.evaluate(() => {
    const text = (el) => (el ? el.innerText || "" : "");
    const visible = (el) => {
      if (!el) return false;
      const s = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      return s.display !== "none" && s.visibility !== "hidden" && r.width > 0 && r.height > 0;
    };
    const bc = document.getElementById("breadcrumb");
    const labels = bc ? [...bc.children].filter((e) => !e.classList.contains("sep")).map((e) => e.textContent.trim()) : [];
    const svg = document.querySelector("#map svg");
    const rect = svg ? svg.getBoundingClientRect() : null;
    const allPaths = svg ? [...svg.querySelectorAll("path")] : [];
    const regionPaths = svg ? [...svg.querySelectorAll("path.region")] : [];
    const status = document.getElementById("map-status");
    const panel = document.getElementById("panel");
    const panelBody = document.getElementById("panel-body");
    const chips = [...document.querySelectorAll(".child-chip")].map((e) => {
      const r = e.getBoundingClientRect();
      const s = getComputedStyle(e);
      return {
        text: (e.textContent || "").trim(),
        tag: e.tagName,
        adcode: e.getAttribute("data-adcode") || "",
        href: e.getAttribute("href") || "",
        w: Math.round(r.width), h: Math.round(r.height),
        display: s.display, visibility: s.visibility, pointerEvents: s.pointerEvents,
      };
    });
    const errRe = /加载失败|加载出错|出错了|无法加载|载入失败|读取失败|404 Not Found/i;
    const errorBlocks = [...document.querySelectorAll(".error,.error-box,.empty-state,[role=alert]")]
      .filter((e) => visible(e) && errRe.test(e.textContent || ""))
      .map((e) => (e.textContent || "").trim().slice(0, 300));
    return {
      hash: location.hash,
      bodyLen: text(document.body).length,
      bodyText: text(document.body).slice(0, 7000),
      bodyHasError: errRe.test(text(document.body)),
      crumb: {
        labels,
        cur: bc?.querySelector(".cur")?.textContent.trim() || "",
        text: bc?.innerText || "",
      },
      panel: {
        title: document.getElementById("panel-title")?.textContent.trim() || "",
        bodyLen: text(panelBody).length,
        bodyText: text(panelBody).slice(0, 1200),
        closed: panel ? panel.classList.contains("closed") : true,
        opacity: panel ? getComputedStyle(panel).opacity : "0",
        rect: panel ? (() => { const r = panel.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; })() : null,
      },
      map: {
        hasSvg: !!svg,
        pathCount: allPaths.length,
        regionCount: regionPaths.length,
        pathsWithD: allPaths.filter((p) => (p.getAttribute("d") || "").trim().length > 0).length,
        rect: rect ? { w: Math.round(rect.width), h: Math.round(rect.height), x: Math.round(rect.x), y: Math.round(rect.y) } : { w: 0, h: 0 },
        display: svg ? getComputedStyle(svg).display : "none",
        visible: visible(svg),
      },
      status: {
        visible: visible(status),
        hidden: status ? status.hidden : true,
        text: text(status).trim(),
      },
      errorBlocks,
      childChips: chips,
    };
  });
}

async function ensurePanelOpen() {
  const closed = await page.evaluate(() => document.getElementById("panel")?.classList.contains("closed"));
  if (closed) {
    await page.locator("#panel-fab").click({ timeout: 5000 }).catch(() => {});
    await page.waitForFunction(() => !document.getElementById("panel")?.classList.contains("closed"), null, { timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(160);
  }
}

async function ensurePanelClosed() {
  const open = await page.evaluate(() => !document.getElementById("panel")?.classList.contains("closed"));
  if (open) {
    await page.locator("#btn-close-panel").click({ timeout: 5000 }).catch(async () => {
      await page.keyboard.press("Escape").catch(() => {});
    });
    await page.waitForFunction(() => document.getElementById("panel")?.classList.contains("closed"), null, { timeout: 5000 }).catch(() => {});
    await page.waitForTimeout(220);
  }
}

async function takePageShot(name) {
  const file = path.join(SHOT, name);
  await page.screenshot({ path: file, type: "png", animations: "disabled", timeout: 15000 }).catch(() => {});
  return file;
}

async function takeMapShot(name) {
  const file = path.join(SHOT, name);
  let buf;
  try {
    buf = await page.locator("#map").screenshot({ type: "png", animations: "disabled", timeout: 15000 });
    fs.writeFileSync(file, buf);
  } catch (_) {
    try { buf = fs.readFileSync(file); } catch (_) { buf = Buffer.alloc(0); }
  }
  let stats = null;
  try { stats = pngStats(buf); } catch (_) { stats = null; }
  return { file, buf, hash: buf.length ? shotHash(buf) : "", stats };
}

function mapDrawn(info) {
  return !!(info.map.hasSvg && info.map.display !== "none" &&
    info.map.pathCount > 0 && info.map.regionCount > 0 &&
    info.map.rect.w > 100 && info.map.rect.h > 100);
}

function noVisibleError(info) {
  return !info.status.visible && info.errorBlocks.length === 0 && !info.bodyHasError;
}

function crumbOk(info, expected) {
  return JSON.stringify(info.crumb.labels) === JSON.stringify(expected);
}

function pixelsLookDrawn(stats) {
  return !!stats && stats.colors >= 32 && stats.sd >= 4.5;
}

function pageUrlFor(info) {
  return BASE + (info.hash || "");
}

async function checkMainPage({ code, name, label, expectedCrumb, bodyMin = BODY_MIN, startSeq, shotName, cat = "干线下钻" }) {
  // 主页面必须按用户直接打开深链时的默认状态检查：浮窗关闭、地图不被条目面板遮挡。
  // 否则从上一个省的抽查流程过来时面板还开着，截图会变成「面板盖住地图」，
  // 正文长度也会把面板正文算进去，断言就失真了。
  await ensurePanelClosed();
  await page.waitForTimeout(150);
  const info = await readPage();
  const url = pageUrlFor(info);
  const mapStat = await takeMapShot(`map-${code}.png`);
  await takePageShot(shotName);
  record(cat, info.bodyLen > bodyMin, `${label} 正文长度 > ${bodyMin}`, `实际 ${info.bodyLen} 字符`, url);
  record(cat, noVisibleError(info), `${label} 无「加载失败/出错了」错误块`,
    info.status.visible ? `可见状态：${info.status.text}` : (info.errorBlocks.join(" | ") || (info.bodyHasError ? "正文出现错误措辞" : "")), url);
  record(cat, crumbOk(info, expectedCrumb), `${label} 面包屑层级正确`,
    `期望 ${expectedCrumb.join(" › ")}；实际 ${info.crumb.labels.join(" › ") || "(空)"}`, url);
  record(cat, mapDrawn(info), `${label} 地图 SVG 已画出`,
    `path=${info.map.pathCount}, region=${info.map.regionCount}, rect=${info.map.rect.w}x${info.map.rect.h}`, url);
  record(cat, pixelsLookDrawn(mapStat.stats), `${label} 地图像素非空`,
    mapStat.stats ? `截图 ${mapStat.stats.width}x${mapStat.stats.height}, 色块=${mapStat.stats.colors}, 标准差=${mapStat.stats.sd}` : "截图/解码失败", url);
  const evs = unexpectedSince(startSeq);
  record(cat, evs.length === 0, `${label} 本次导航无运行时错误`, evs.map(prettyEvent).join(" | "), url);
  return { info, mapStat, url, ok: true };
}

// ---------- 省 → 市 → 县 ----------
async function sampleProvince(prov, directKids) {
  const eligibleCities = directKids.filter((k) => (childrenMap.get(String(k.adcode)) || []).length > 0);
  const hasCountyLayer = eligibleCities.length > 0;
  const chosen = (hasCountyLayer ? eligibleCities : directKids).slice(0, 3);
  const result = {
    adcode: prov.adcode, name: prov.name, hasCountyLayer,
    directCount: directKids.length, citiesChecked: 0, countiesChecked: 0,
    skipped: false, note: "",
  };

  record("省→市→县", directKids.length >= 3, `${prov.name} 直接下级 ≥ 3`, `实际 ${directKids.length}`, BASE + "#/" + prov.adcode);
  record("省→市→县", chosen.length === 3, `${prov.name} 可抽取 3 个下级`, `实际 ${chosen.length}`, BASE + "#/" + prov.adcode);

  await ensurePanelOpen();
  let info = await readPage();
  const chipAll = info.childChips;
  record("省→市→县",
    chipAll.length > 0 && chipAll.every((c) => c.text.length > 0),
    `${prov.name} 子级 chip 非空且可见`,
    `chip=${chipAll.length}；空文本=${chipAll.filter((c) => !c.text).length}`, pageUrlFor(info));

  if (hasCountyLayer) {
    result.note = "省→市→县完整三层";
  } else {
    result.note = "该省级单位无地级市→县级两层（直辖市/港澳台结构），改为抽 3 个直接下级";
    skip("省→市→县", `${prov.name} 3 个区县`, "索引中该省级单位没有县级孙子条目，无法按字面抽 3 个区县", BASE + "#/" + prov.adcode);
  }

  for (let i = 0; i < chosen.length; i++) {
    const city = chosen[i];
    const cityCode = String(city.adcode);
    const provinceHash = `#/${prov.adcode}`;

    // 确保回到省级页面并且面板打开
    if (!info || info.hash !== provinceHash) {
      await go(String(prov.adcode), prov.name);
      await ensurePanelOpen();
      info = await readPage();
    }
    const chip = info.childChips.find((c) => c.adcode === cityCode);
    record("省→市→县",
      !!(chip && chip.tag === "A" && chip.href.includes(cityCode) && chip.pointerEvents !== "none"),
      `${prov.name} → ${city.name} 子级 chip 可点`,
      chip ? `${chip.tag} href=${chip.href} pointer=${chip.pointerEvents}` : `未找到 data-adcode=${cityCode} 的 chip`,
      pageUrlFor(info));

    if (!chip) {
      result.skipped = true;
      continue;
    }

    const clickSeq1 = eventSeq;
    const clicked1 = await page.locator(`.child-chip[data-adcode="${cityCode}"]`).first()
      .click({ timeout: 6000 }).then(() => true).catch(() => false);
    const arrived1 = await waitForMapRoute(cityCode, city.name);
    await settle();
    const cityInfo = await readPage();
    const cityUrl = pageUrlFor(cityInfo);
    result.citiesChecked++;
    record("省→市→县", clicked1 && arrived1 && cityInfo.hash === `#/${cityCode}`,
      `${prov.name} → ${city.name} URL/hash 正确`,
      `clicked=${clicked1}; hash=${cityInfo.hash}`, cityUrl);
    record("省→市→县", cityInfo.bodyLen > 300, `${city.name} 页面正文非空`, `实际 ${cityInfo.bodyLen}`, cityUrl);
    record("省→市→县", cityInfo.panel.bodyLen > 80, `${city.name} 条目正文非空`, `panel=${cityInfo.panel.bodyLen} 字符`, cityUrl);
    record("省→市→县", mapDrawn(cityInfo), `${city.name} 地图 SVG 已画出`,
      `path=${cityInfo.map.pathCount}, region=${cityInfo.map.regionCount}, rect=${cityInfo.map.rect.w}x${cityInfo.map.rect.h}`, cityUrl);
    record("省→市→县", noVisibleError(cityInfo), `${city.name} 无错误提示块`,
      cityInfo.status.visible ? cityInfo.status.text : cityInfo.errorBlocks.join(" | "), cityUrl);
    let evs1 = unexpectedSince(clickSeq1);
    record("省→市→县", evs1.length === 0, `${city.name} 本次下钻无 404/运行时错误`,
      evs1.map(prettyEvent).join(" | "), cityUrl);
    if (i === 0) {
      await page.screenshot({ path: path.join(SHOT, `chain-${prov.adcode}-${cityCode}-city.jpg`), type: "jpeg", quality: 70, animations: "disabled", timeout: 15000 }).catch(() => {});
    }

    if (hasCountyLayer) {
      const counties = childrenMap.get(cityCode) || [];
      const county = counties[0];
      if (!county) {
        result.skipped = true;
        continue;
      }
      const countyCode = String(county.adcode);
      const cityChip = cityInfo.childChips.find((c) => c.adcode === countyCode);
      record("省→市→县",
        !!(cityChip && cityChip.tag === "A" && cityChip.href.includes(countyCode) && cityChip.pointerEvents !== "none"),
        `${city.name} → ${county.name} 子级 chip 可点`,
        cityChip ? `${cityChip.tag} href=${cityChip.href}` : `chip=${cityInfo.childChips.length}，未找到 ${countyCode}`,
        cityUrl);
      if (!cityChip) {
        result.skipped = true;
      } else {
        const clickSeq2 = eventSeq;
        const clicked2 = await page.locator(`.child-chip[data-adcode="${countyCode}"]`).first()
          .click({ timeout: 6000 }).then(() => true).catch(() => false);
        const arrived2 = await waitForMapRoute(countyCode, county.name);
        await settle();
        const countyInfo = await readPage();
        const countyUrl = pageUrlFor(countyInfo);
        result.countiesChecked++;
        record("省→市→县", clicked2 && arrived2 && countyInfo.hash === `#/${countyCode}`,
          `${city.name} → ${county.name} URL/hash 正确`,
          `clicked=${clicked2}; hash=${countyInfo.hash}`, countyUrl);
        record("省→市→县", countyInfo.bodyLen > 300, `${county.name} 页面正文非空`,
          `body=${countyInfo.bodyLen}`, countyUrl);
        record("省→市→县", countyInfo.panel.bodyLen > 80, `${county.name} 条目正文非空`,
          `panel=${countyInfo.panel.bodyLen}`, countyUrl);
        record("省→市→县", mapDrawn(countyInfo), `${county.name} 父级地图仍可见`,
          `path=${countyInfo.map.pathCount}, region=${countyInfo.map.regionCount}, rect=${countyInfo.map.rect.w}x${countyInfo.map.rect.h}`, countyUrl);
        record("省→市→县", noVisibleError(countyInfo), `${county.name} 无错误提示块`,
          countyInfo.status.visible ? countyInfo.status.text : countyInfo.errorBlocks.join(" | "), countyUrl);
        const evs2 = unexpectedSince(clickSeq2);
        record("省→市→县", evs2.length === 0, `${county.name} 本次下钻无 404/运行时错误`,
          evs2.map(prettyEvent).join(" | "), countyUrl);
        if (i === 0) {
          await page.screenshot({ path: path.join(SHOT, `chain-${prov.adcode}-${countyCode}-county.jpg`), type: "jpeg", quality: 70, animations: "disabled", timeout: 15000 }).catch(() => {});
        }
      }
    }

    // 回到省级页面，准备下一个市
    if (i < chosen.length - 1) {
      await go(String(prov.adcode), prov.name);
      await ensurePanelOpen();
      info = await readPage();
    }
  }
  return result;
}

// ---------- 站内检索 ----------
async function runSearch() {
  console.log("站内检索…");
  const startSeq = eventSeq;
  await page.locator("#btn-search").click({ timeout: 5000 }).catch(() => {});
  await page.waitForSelector("#search-palette:not([hidden])", { timeout: 8000 }).catch(() => {});
  // 等 search.json 真正加载：先输入拼音，只有完整索引到位后才会出现「郑州市」
  await page.fill("#search-input", "zhengzhou").catch(() => {});
  const pinyinReady = await page.waitForFunction(() =>
    [...document.querySelectorAll(".search-row .search-main")].some((e) => e.textContent.includes("郑州市")),
    null, { timeout: 30000 }).then(() => true).catch(() => false);
  record("站内检索", pinyinReady, "拼音索引已载入（zhengzhou → 郑州市）", "30 秒内未出现结果", BASE + "#/search?q=zhengzhou");

  const cases = [
    ["郑州", "郑州市"], ["开封", "开封市"], ["洛阳", "洛阳市"],
    ["龙门石窟", "龙门石窟"], ["少林寺", "少林寺"],
    ["zhengzhou", "郑州市"], ["kaifeng", "开封市"], ["luoyang", "洛阳市"],
    ["longmenshiku", "龙门石窟"], ["shaolinsi", "少林寺"],
  ];
  for (const [q, expected] of cases) {
    await page.fill("#search-input", q).catch(() => {});
    await page.waitForTimeout(120);
    const hit = await page.waitForFunction((exp) =>
      [...document.querySelectorAll(".search-row .search-main")].some((e) => e.textContent.includes(exp)),
      expected, { timeout: 5000 }).then(() => true).catch(() => false);
    const data = await page.evaluate(() => ({
      rows: [...document.querySelectorAll(".search-row")].slice(0, 8).map((r) => ({
        main: r.querySelector(".search-main")?.textContent.trim() || "",
        ctx: r.querySelector(".search-ctx")?.textContent.trim() || "",
      })),
      listText: document.querySelector("#search-list")?.innerText || "",
      foot: document.querySelector("#search-foot")?.textContent || "",
    }));
    const found = data.rows.some((r) => r.main.includes(expected)) || data.listText.includes(expected);
    record("站内检索", hit && found, `检索「${q}」命中「${expected}」`,
      `前几条：${data.rows.slice(0, 5).map((r) => r.main).join(" / ") || "(无)"}`, BASE + "#/search?q=" + encodeURIComponent(q));
    searchResults.push({ q, expected, ok: hit && found, rows: data.rows.slice(0, 5).map((r) => r.main), foot: data.foot });
  }

  // 结果点得动：搜「郑州」，点地点行「郑州市」，应切到 #/410100
  await page.fill("#search-input", "郑州").catch(() => {});
  await page.waitForTimeout(150);
  const rowIndex = await page.evaluate(() =>
    [...document.querySelectorAll(".search-row")].findIndex((r) =>
      (r.querySelector(".search-main")?.textContent || "").includes("郑州市")));
  const clickSeq = eventSeq;
  let clicked = false;
  if (rowIndex >= 0) {
    clicked = await page.locator(".search-row").nth(rowIndex).click({ timeout: 5000 }).then(() => true).catch(() => false);
    await waitForMapRoute("410100", "郑州市");
    await settle();
  }
  const info = await readPage();
  record("站内检索", clicked && info.hash === "#/410100" && info.panel.title === "郑州市",
    "搜索结果可点击并进入条目", `rowIndex=${rowIndex}; hash=${info.hash}; title=${info.panel.title}`, pageUrlFor(info));
  const evs = unexpectedSince(startSeq);
  record("站内检索", evs.length === 0, "检索流程无运行时错误", evs.map(prettyEvent).join(" | "), pageUrlFor(info));
  await page.keyboard.press("Escape").catch(() => {});
  await page.waitForTimeout(200);
}

// ---------- 交互 ----------
async function runInteractions() {
  console.log("地图交互…");
  await go("world", "世界");
  await ensurePanelClosed();
  await page.waitForTimeout(500);
  let info = await readPage();
  if (!(await page.evaluate(() => document.getElementById("map").classList.contains("is-globe")))) {
    await page.locator("#btn-globe").click({ timeout: 5000 }).catch(() => {});
    await page.waitForFunction(() => document.getElementById("map").classList.contains("is-globe"), null, { timeout: 8000 }).catch(() => {});
    await page.waitForTimeout(500);
  }
  const globeBefore = await takeMapShot("interaction-globe.png");
  const globeStateBefore = await page.evaluate(() => ({
    cls: document.getElementById("map").className,
    sphere: getComputedStyle(document.querySelector(".globe-sphere")).display,
    paths: document.querySelectorAll("#map svg path").length,
  }));
  record("交互", globeStateBefore.sphere !== "none", "球体视图默认/可进入",
    `class=${globeStateBefore.cls}; sphere=${globeStateBefore.sphere}`, BASE + "#/");

  const toggleSeq1 = eventSeq;
  await page.locator("#btn-globe").click({ timeout: 5000 }).catch(() => {});
  await page.waitForFunction(() =>
    !document.getElementById("map").classList.contains("is-globe") &&
    getComputedStyle(document.querySelector(".globe-sphere")).display === "none",
  null, { timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(500);
  const flatShot = await takeMapShot("interaction-flat.png");
  const flatState = await page.evaluate(() => ({
    cls: document.getElementById("map").className,
    sphere: getComputedStyle(document.querySelector(".globe-sphere")).display,
    paths: document.querySelectorAll("#map svg path").length,
    regions: document.querySelectorAll("#map svg path.region").length,
  }));
  record("交互", flatState.sphere === "none" && flatState.paths > 0 && flatState.regions > 0,
    "球体 → 平面后 SVG 地图仍在", `sphere=${flatState.sphere}; path=${flatState.paths}; region=${flatState.regions}`, BASE + "#/");
  record("交互", globeBefore.hash !== flatShot.hash, "球体 → 平面画面确有变化",
    `截图哈希 ${globeBefore.hash} → ${flatShot.hash}`, BASE + "#/");

  await page.locator("#btn-globe").click({ timeout: 5000 }).catch(() => {});
  await page.waitForFunction(() => document.getElementById("map").classList.contains("is-globe"), null, { timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(500);
  const globeAgain = await takeMapShot("interaction-globe-again.png");
  record("交互", flatShot.hash !== globeAgain.hash, "平面 → 球体画面确有变化",
    `截图哈希 ${flatShot.hash} → ${globeAgain.hash}`, BASE + "#/");
  const evs1 = unexpectedSince(toggleSeq1);
  record("交互", evs1.length === 0, "平面/球体切换无运行时错误", evs1.map(prettyEvent).join(" | "), BASE + "#/");

  // 昼夜图层
  const daySeq = eventSeq;
  const dayOff = await takeMapShot("interaction-daylight-off.png");
  const before = await page.evaluate(() => ({
    barHidden: document.getElementById("daylight-bar").hidden,
    paths: document.querySelectorAll("#map .map-daylight path").length,
  }));
  await page.locator("#dl-toggle").click({ timeout: 5000 }).catch(() => {});
  await page.waitForFunction(() =>
    !document.getElementById("daylight-bar").hidden &&
    document.querySelectorAll("#map .map-daylight path").length > 0,
  null, { timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(400);
  const dayOn = await takeMapShot("interaction-daylight-on.png");
  const after = await page.evaluate(() => ({
    barHidden: document.getElementById("daylight-bar").hidden,
    paths: document.querySelectorAll("#map .map-daylight path").length,
    readout: document.getElementById("dl-readout")?.textContent.trim() || "",
  }));
  record("交互", before.barHidden && before.paths === 0, "日照图层关闭时没有可见光罩",
    `barHidden=${before.barHidden}; paths=${before.paths}`, BASE + "#/");
  record("交互", !after.barHidden && after.paths > 0 && /北京时间|直射点/.test(after.readout),
    "日照图层打开后光罩出现", `barHidden=${after.barHidden}; paths=${after.paths}; ${after.readout.slice(0, 80)}`, BASE + "#/");
  record("交互", dayOff.hash !== dayOn.hash, "日照图层开关画面确有变化",
    `截图哈希 ${dayOff.hash} → ${dayOn.hash}`, BASE + "#/");
  await page.locator("#dl-close").click({ timeout: 5000 }).catch(() => {});
  await page.waitForFunction(() => document.getElementById("daylight-bar").hidden &&
    document.querySelectorAll("#map .map-daylight path").length === 0,
  null, { timeout: 8000 }).catch(() => {});
  await page.waitForTimeout(300);
  const afterClose = await page.evaluate(() => ({
    barHidden: document.getElementById("daylight-bar").hidden,
    paths: document.querySelectorAll("#map .map-daylight path").length,
  }));
  record("交互", afterClose.barHidden && afterClose.paths === 0, "关闭日照图层后光罩消失",
    `barHidden=${afterClose.barHidden}; paths=${afterClose.paths}`, BASE + "#/");
  const evs2 = unexpectedSince(daySeq);
  record("交互", evs2.length === 0, "日照图层切换无运行时错误", evs2.map(prettyEvent).join(" | "), BASE + "#/");

  interactionResults.push({
    name: "球体/平面", ok: globeBefore.hash !== flatShot.hash && flatShot.hash !== globeAgain.hash,
    detail: `${globeBefore.hash} → ${flatShot.hash} → ${globeAgain.hash}`,
  });
  interactionResults.push({
    name: "日照图层", ok: after.paths > 0 && afterClose.paths === 0 && dayOff.hash !== dayOn.hash,
    detail: `paths ${before.paths} → ${after.paths} → ${afterClose.paths}`,
  });
}

async function run3d() {
  console.log("3D 城市视图…");
  for (const [code, name] of [["410100", "郑州市"], ["420100", "武汉市"]]) {
    await go(code, name);
    await ensurePanelClosed();
    await page.waitForTimeout(300);
    const btn = await page.evaluate(() => {
      const b = document.getElementById("btn-3d");
      return { exists: !!b, hidden: b ? b.hidden : true, text: b ? b.textContent.trim() : "" };
    });
    record("交互", btn.exists && !btn.hidden, `${name} 有「立体」入口`, `hidden=${btn.hidden}; text=${btn.text}`, BASE + "#/" + code);
    const flat = await takeMapShot(`3d-${code}-flat.png`);
    const flatInfo = await readPage();
    const seq = eventSeq;
    await page.locator("#btn-3d").click({ timeout: 5000 }).catch(() => {});
    const arrived = await page.waitForFunction((c) => {
      const canvas = document.querySelector("#map canvas");
      const r = canvas && canvas.getBoundingClientRect();
      return location.hash === `#/${c}/3d` && !!canvas && canvas.width > 0 && canvas.height > 0 &&
        r.width > 100 && r.height > 100 &&
        (document.querySelector(".city3d-credit")?.textContent || "").trim().length > 0;
    }, code, { timeout: 35000 }).then(() => true).catch(() => false);
    await page.waitForTimeout(1500);
    const info = await readPage();
    const canvas = await page.evaluate(() => {
      const c = document.querySelector("#map canvas");
      const r = c && c.getBoundingClientRect();
      return {
        exists: !!c, width: c?.width || 0, height: c?.height || 0,
        rect: r ? { w: Math.round(r.width), h: Math.round(r.height) } : { w: 0, h: 0 },
        credit: (document.querySelector(".city3d-credit")?.textContent || "").trim().slice(0, 160),
        pressed: document.getElementById("btn-3d")?.getAttribute("aria-pressed"),
      };
    });
    const shot = await takeMapShot(`3d-${code}.png`);
    const url = pageUrlFor(info);
    record("交互", arrived && info.hash === `#/${code}/3d` && info.panel.title === name,
      `${name} 3D URL/标题正确`, `arrived=${arrived}; hash=${info.hash}; title=${info.panel.title}`, url);
    record("交互", canvas.exists && canvas.width > 0 && canvas.height > 0 && canvas.rect.w > 100 && canvas.rect.h > 100,
      `${name} 3D canvas 已出现且尺寸有效`, JSON.stringify(canvas), url);
    record("交互", canvas.credit.length > 0 && canvas.pressed === "true", `${name} 3D 已挂载并亮起「立体」`, `credit=${canvas.credit.slice(0, 60)}; pressed=${canvas.pressed}`, url);
    record("交互", flat.hash !== shot.hash, `${name} 平面 → 3D 画面确有变化`,
      `截图哈希 ${flat.hash} → ${shot.hash}`, url);
    record("交互", pixelsLookDrawn(shot.stats), `${name} 3D 截图像素非空`,
      shot.stats ? `色块=${shot.stats.colors}, sd=${shot.stats.sd}` : "截图失败", url);
    record("交互", noVisibleError(info), `${name} 3D 无错误提示块`,
      info.status.visible ? info.status.text : info.errorBlocks.join(" | "), url);
    const evs = unexpectedSince(seq);
    record("交互", evs.length === 0, `${name} 3D 流程无运行时错误`, evs.map(prettyEvent).join(" | "), url);
    interactionResults.push({ name: `3D ${name}`, ok: arrived && shot.hash !== flat.hash && canvas.width > 0, detail: `${flat.hash} → ${shot.hash}; canvas ${canvas.width}x${canvas.height}` });
  }
}

// ---------- 移动端 ----------
async function runMobile(browser) {
  console.log("移动端 390x844…");
  const ctx = await browser.newContext({
    viewport: MOBILE,
    isMobile: true,
    hasTouch: true,
    deviceScaleFactor: 1,
    reducedMotion: "reduce",
  });
  const mp = await ctx.newPage();
  attachPageListeners(mp);
  page = mp;
  await page.goto(BASE + "/#/", { waitUntil: "networkidle", timeout: 30000 }).catch(() => {});
  let ok = await waitForMapRoute("world", "世界");
  await settle();
  const cases = [
    ["world", "世界", "mobile-world.png"],
    ["410100", "郑州市", "mobile-410100.png"],
    ["410102", "中原区", "mobile-410102.png"],
  ];
  for (const [code, name, shotName] of cases) {
    if (code !== "world") {
      ok = await go(code, name);
    }
    const info = await readPage();
    const layout = await page.evaluate(() => {
      const rect = (sel) => {
        const e = document.querySelector(sel);
        if (!e) return null;
        const r = e.getBoundingClientRect();
        const s = getComputedStyle(e);
        return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height), display: s.display, opacity: s.opacity, visibility: s.visibility };
      };
      return {
        scrollWidth: document.documentElement.scrollWidth,
        bodyScrollWidth: document.body.scrollWidth,
        innerWidth: window.innerWidth,
        header: rect(".site-header"),
        map: rect("#map"),
        footer: rect(".site-footer"),
        panel: rect("#panel"),
        panelClosed: document.getElementById("panel")?.classList.contains("closed"),
      };
    });
    const url = pageUrlFor(info);
    record("移动端", ok && info.hash === (code === "world" ? "#/" : `#/${code}`) && info.panel.title === name,
      `${name} 移动端页面打开`, `ok=${ok}; hash=${info.hash}; title=${info.panel.title}`, url);
    record("移动端", layout.scrollWidth <= layout.innerWidth + 2 && layout.bodyScrollWidth <= layout.innerWidth + 2,
      `${name} 无横向溢出`, `scrollWidth=${layout.scrollWidth}, body=${layout.bodyScrollWidth}, innerWidth=${layout.innerWidth}`, url);
    record("移动端",
      !!(layout.header && layout.header.w > 300 && layout.header.h > 30 && layout.header.display !== "none" &&
        layout.map && layout.map.w > 300 && layout.map.h > 200 && layout.map.display !== "none" &&
        layout.footer && layout.footer.w > 300 && layout.footer.h > 20 && layout.footer.display !== "none"),
      `${name} 顶栏/地图/页脚关键区块可见`,
      `header=${JSON.stringify(layout.header)}; map=${JSON.stringify(layout.map)}; footer=${JSON.stringify(layout.footer)}`, url);
    record("移动端", mapDrawn(info), `${name} 移动端地图已画出`,
      `path=${info.map.pathCount}, region=${info.map.regionCount}, rect=${info.map.rect.w}x${info.map.rect.h}`, url);

    if (code !== "world") {
      await ensurePanelOpen();
      const after = await page.evaluate(() => {
        const p = document.getElementById("panel");
        const r = p.getBoundingClientRect();
        return {
          scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth,
          panel: { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) },
          panelClosed: p.classList.contains("closed"),
          panelBody: (document.getElementById("panel-body")?.innerText || "").length,
        };
      });
      record("移动端", !after.panelClosed && after.panel.x >= -2 && after.panel.x + after.panel.w <= after.innerWidth + 2 &&
        after.panelBody > 80 && after.scrollWidth <= after.innerWidth + 2,
        `${name} 打开条目浮窗后可见且不溢出`,
        `panel=${JSON.stringify(after.panel)}; body=${after.panelBody}; scrollWidth=${after.scrollWidth}`, url);
    }
    await page.screenshot({ path: path.join(SHOT, shotName), type: "png", animations: "disabled", timeout: 15000 }).catch(() => {});
    mobileResults.push({ code, name, layout, mapDrawn: mapDrawn(info), ok });
  }
  await ctx.close();
}

// ---------- 报告 ----------
function mdCell(s) {
  return String(s == null ? "" : s).replace(/\|/g, "\\|").replace(/\r?\n/g, "<br>");
}

function writeReport(browserVersion, startedAt, endedAt) {
  const unexpected = allUnexpectedEvents();
  const excluded = expectedGeo404s();
  const external = [...new Map(runtime.externalRequests.map((e) => [e.url, e])).values()];
  const cats = [...byCategory.entries()].sort((a, b) => a[0].localeCompare(b[0], "zh"));
  const ok = failures.length === 0 && unexpected.length === 0 && external.length === 0;
  const lines = [];
  lines.push("# 寰宇图志 · 真实浏览器全站验收报告");
  lines.push("");
  lines.push(`- 时间：${startedAt} → ${endedAt}`);
  lines.push(`- 本地服务：${BASE}`);
  lines.push(`- 浏览器：${browserVersion}`);
  lines.push(`- 桌面视口：${VIEWPORT.width}×${VIEWPORT.height}；移动视口：${MOBILE.width}×${MOBILE.height}`);
  lines.push(`- **结论：${ok ? "PASS" : "FAIL"}**`);
  lines.push(`- 断言：**${results.pass} 通过 / ${results.fail} 失败 / ${results.skip} 跳过**`);
  lines.push(`- 未解释的浏览器错误：pageerror ${runtime.pageErrors.length}、console.error ${runtime.consoleErrors.length}、requestfailed ${runtime.requestFailures.length}、HTTP 4xx/5xx ${runtime.httpErrors.length}`);
  lines.push(`- 已排除的预期 404：${excluded.length} 个（仅末端 geo/{adcode}.json）`);
  lines.push(`- 站外请求：${external.length} 个`);
  lines.push("");

  lines.push("## 一、分类统计");
  lines.push("");
  lines.push("| 类别 | 通过 | 失败 | 跳过 |");
  lines.push("|---|---:|---:|---:|");
  for (const [name, c] of cats) lines.push(`| ${mdCell(name)} | ${c.pass} | ${c.fail} | ${c.skip} |`);
  lines.push(`| **合计** | **${results.pass}** | **${results.fail}** | **${results.skip}** |`);
  lines.push("");

  lines.push("## 二、33 个省级单位下钻");
  lines.push("");
  lines.push("| adcode | 名称 | 正文长度 | 面包屑 | SVG path / region | SVG 尺寸 | 地图像素 | 市抽查 | 县抽查 | 说明 | 结果 |");
  lines.push("|---|---|---:|---|---:|---:|---|---:|---:|---|---|");
  for (const r of provinceResults) {
    lines.push(`| ${r.adcode} | ${mdCell(r.name)} | ${r.bodyLen} | ${r.crumbOk ? "OK" : "FAIL"} | ${r.pathCount} / ${r.regionCount} | ${r.rect.w}×${r.rect.h} | ${r.pixelOk ? "OK" : "FAIL"} | ${r.citiesChecked} | ${r.countiesChecked} | ${mdCell(r.note)} | ${r.ok ? "PASS" : "FAIL"} |`);
  }
  lines.push("");

  lines.push("## 三、检索 10 例");
  lines.push("");
  lines.push("| 查询 | 预期条目 | 命中 | 前几条结果 |");
  lines.push("|---|---|---|---|");
  for (const r of searchResults) lines.push(`| ${mdCell(r.q)} | ${mdCell(r.expected)} | ${r.ok ? "是" : "**否**"} | ${mdCell(r.rows.join(" / "))} |`);
  lines.push("");

  lines.push("## 四、交互");
  lines.push("");
  lines.push("| 项目 | 结果 | 证据 |");
  lines.push("|---|---|---|");
  for (const r of interactionResults) lines.push(`| ${mdCell(r.name)} | ${r.ok ? "PASS" : "FAIL"} | ${mdCell(r.detail)} |`);
  lines.push("");

  lines.push("## 五、移动端 390×844");
  lines.push("");
  lines.push("| 页面 | scrollWidth / innerWidth | 顶栏 | 地图 | 页脚 | 结果 |");
  lines.push("|---|---:|---|---|---|---|");
  for (const r of mobileResults) {
    lines.push(`| ${r.name} (${r.code}) | ${r.layout.scrollWidth} / ${r.layout.innerWidth} | ${r.layout.header ? `${r.layout.header.w}×${r.layout.header.h}` : "无"} | ${r.layout.map ? `${r.layout.map.w}×${r.layout.map.h}` : "无"} | ${r.layout.footer ? `${r.layout.footer.w}×${r.layout.footer.h}` : "无"} | ${r.ok && r.layout.scrollWidth <= r.layout.innerWidth + 2 ? "PASS" : "FAIL"} |`);
  }
  lines.push("");

  lines.push("## 六、失败明细（URL + 错误）");
  lines.push("");
  if (!failures.length) {
    lines.push("无失败断言。");
  } else {
    lines.push("| 类别 | 页面 URL | 断言 | 实际/错误 |");
    lines.push("|---|---|---|---|");
    for (const f of failures) lines.push(`| ${mdCell(f.cat)} | ${mdCell(f.url)} | ${mdCell(f.label)} | ${mdCell(f.detail)} |`);
  }
  lines.push("");

  lines.push("## 七、pageerror / console.error / requestfailed / 4xx-5xx（全部列出）");
  lines.push("");
  if (!unexpected.length) {
    lines.push("无未解释的 pageerror / console.error / requestfailed / 4xx-5xx。");
  } else {
    lines.push("| 类型 | 页面 | URL | 文本 |");
    lines.push("|---|---|---|---|");
    for (const e of unexpected) lines.push(`| ${mdCell(e.kind)}${e.status ? " " + e.status : ""} | ${mdCell(e.pageUrl)} | ${mdCell(eventUrl(e))} | ${mdCell(e.text)} |`);
  }
  lines.push("");
  if (excluded.length) {
    lines.push("### 已排除的预期 geo 404（只排除这一种）");
    lines.push("");
    for (const x of excluded) lines.push(`- ${x.url}`);
    lines.push("");
  } else {
    lines.push("### 已排除的预期 geo 404");
    lines.push("");
    lines.push("本次未观察到末端 geo/{adcode}.json 404。");
    lines.push("");
  }
  if (external.length) {
    lines.push("### 站外请求");
    lines.push("");
    for (const e of external) lines.push(`- [${e.kind}] ${e.url}（页面 ${e.pageUrl}）`);
    lines.push("");
  }
  lines.push("");

  lines.push("## 八、跳过与未覆盖边界（老实说明）");
  lines.push("");
  for (const s of skips) lines.push(`- SKIP [${s.cat}] ${s.label}：${s.reason}（${s.url}）`);
  lines.push("- 33 个省级单位全部打开并断言（台湾省及其中县市在浏览层隐藏，见 check_world_label.cjs）；其中北京/天津/上海/重庆、香港、澳门在索引中没有「地级市 → 县」两级（只有直接下级），脚本改为抽查 3 个直接下级，因此这 6 个省级单位的「3 个区县」按字面无法执行，已记为 SKIP，而不是伪造通过。");
  lines.push("- 其余 27 个省级单位各抽查 3 个有县级下辖的地级市，并从每个市点进 1 个区县，共 3 市 + 3 县。");
  lines.push(`- 世界根页没有条目正文（\`#/\` 的 body.innerText 为 ${worldBodyLen} 字符，面板也没有长正文）。任务要求正文 > 500，本脚本按字面记为 FAIL；这不是地图或下钻失败，而是根页没有条目正文这一结构事实。`);
  lines.push("- 「地图已画出」同时断言了 SVG path/region 数与 getBoundingClientRect，并额外解码地图截图像素看色块/方差；但像素统计只能证明画面非空，不能证明每个行政区边界在语义上画对了。");
  lines.push("- 球体/平面、日照图层、3D 的「画面确有变化」用截图哈希比较；哈希只能证明像素发生变化，不能证明变化就是正确的投影/光罩/建筑。3D 还断定了 canvas 宽高、挂载完成和署名条出现，但没有做逐帧/交互后的视觉正确性回归。");
  lines.push("- 面包屑、正文长度、错误块、子级 chip、检索结果、移动端溢出均为 DOM/布局断言，不是像素级。移动端没有做截图 diff，也没有覆盖 320/360/768 等其它宽度。");
  lines.push("- 省→市→县每省只抽 3 市 + 3 县（或 7 个无县级层单位的 3 个直接下级），不是全省 475 市 / 2728 县穷举；抽查未覆盖的市/县仍可能各自有问题。");
  lines.push("- 检索只测了 10 个查询（5 中文 + 5 拼音）和点击 1 个结果，没有测多音字、同音词、空结果、键盘上下键、Esc 等所有分支。");
  lines.push("- 3D 只在 Chromium headless + SwiftShader 下测了郑州、武汉；没有测有 GPU/无 WebGL/移动端 3D。");
  lines.push("- 全站错误收集只在本次会话经过的页面上生效；未访问的页面如果单独出错不会被这份报告发现。");
  lines.push("");

  fs.writeFileSync(REPORT, lines.join("\n"), "utf8");
  return { ok, unexpected, excluded, external };
}

// ---------- 启动 ----------
(async () => {
  const startedAt = new Date().toISOString();
  console.log(`检查本地服务 ${BASE} …`);
  let res;
  try {
    res = await fetch(BASE + "/", { signal: AbortSignal.timeout(4000) });
  } catch (e) {
    console.error(`\n错误：本地静态服务不可用（${BASE}）。`);
    console.error("请先在仓库根目录另开一个窗口运行：");
    console.error("  python -m http.server 8777 --bind 127.0.0.1");
    console.error(`原始错误：${e.message}`);
    process.exit(1);
  }
  if (!res.ok) {
    console.error(`\n错误：${BASE} 返回 HTTP ${res.status}，不是可用的静态站。`);
    process.exit(1);
  }

  const idx = JSON.parse(fs.readFileSync(path.join(process.cwd(), "data", "index.json"), "utf8"));
  // 与 assets/js/store.js 的 isHiddenAdcode() 保持一致：台湾省及其中县市只在
  // 浏览层隐藏（数据文件保留），全站验收不把它们当作可打开的省级单位。
  const hidden = (ad) => String(ad).startsWith("7100");
  for (const p of idx.places || []) {
    if (hidden(p.adcode)) continue;
    const ad = String(p.adcode);
    indexMap.set(ad, p);
    if (!childrenMap.has(String(p.parent))) childrenMap.set(String(p.parent), []);
    childrenMap.get(String(p.parent)).push(p);
    if (p.level === "county") leafAdcodes.add(ad);
  }
  // childrenMap 本身就是权威的「父 → 直接子」映射；抽查市→县时直接查
  // childrenMap.get(city)，不要再造一份容易错位的孙级缓存。
  // 末端 = county，或 city/province 没有任何子条目（DataV 无下级）
  for (const p of idx.places || []) {
    if (hidden(p.adcode)) continue;
    const ad = String(p.adcode);
    if (p.level === "county") leafAdcodes.add(ad);
    else if ((p.level === "city" || p.level === "province") && !(childrenMap.get(ad) || []).length) leafAdcodes.add(ad);
  }

  const provinces = (idx.places || []).filter((p) => String(p.parent) === "100000" && !hidden(p.adcode));
  console.log(`索引：${idx.count || idx.places.length} 条；省级 ${provinces.length} 个；输出 ${OUT}`);

  let browser;
  try {
    browser = await chromium.launch({
      headless: true,
      args: ["--use-gl=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"],
    });
    const version = await browser.version();
    const ctx = await browser.newContext({ viewport: VIEWPORT, reducedMotion: "reduce" });
    page = await ctx.newPage();
    attachPageListeners(page);

    console.log("世界根页…");
    await page.goto(BASE + "/#/", { waitUntil: "networkidle", timeout: 30000 });
    let startSeq = 0;
    let routeOk = await waitForMapRoute("world", "世界");
    await settle();
    let main = await checkMainPage({
      code: "world", name: "世界", label: "世界根页", expectedCrumb: ["世界"],
      startSeq, shotName: "world.png",
    });
    worldBodyLen = main.info.bodyLen;
    record("干线下钻", routeOk, "世界根页路由完成", `routeOk=${routeOk}`, BASE + "#/");

    console.log("中国…");
    startSeq = eventSeq;
    routeOk = await go("100000", "中国");
    main = await checkMainPage({
      code: "100000", name: "中国", label: "中国", expectedCrumb: ["世界", "中国"],
      startSeq, shotName: "china.png",
    });
    record("干线下钻", routeOk, "中国路由完成", `routeOk=${routeOk}`, BASE + "#/100000");

    for (let i = 0; i < provinces.length; i++) {
      const prov = provinces[i];
      const code = String(prov.adcode);
      const name = prov.name;
      startSeq = eventSeq;
      routeOk = await go(code, name);
      const checked = await checkMainPage({
        code, name, label: `${name}（${code}）`, expectedCrumb: ["世界", "中国", name],
        startSeq, shotName: `province-${code}.png`,
      });
      const kids = childrenMap.get(code) || [];
      let sample;
      try {
        sample = await sampleProvince(prov, kids);
      } catch (e) {
        record("省→市→县", false, `${name} 抽查流程异常`, e.message, BASE + "#/" + code);
        sample = { hasCountyLayer: false, citiesChecked: 0, countiesChecked: 0, note: "抽查异常", skipped: true };
      }
      provinceResults.push({
        adcode: code, name, bodyLen: checked.info.bodyLen,
        crumbOk: crumbOk(checked.info, ["世界", "中国", name]),
        pathCount: checked.info.map.pathCount, regionCount: checked.info.map.regionCount,
        rect: checked.info.map.rect, pixelOk: pixelsLookDrawn(checked.mapStat.stats),
        citiesChecked: sample.citiesChecked, countiesChecked: sample.countiesChecked,
        note: sample.note, ok: routeOk && checked.info.bodyLen > BODY_MIN && crumbOk(checked.info, ["世界", "中国", name]) && mapDrawn(checked.info) && pixelsLookDrawn(checked.mapStat.stats) && sample.citiesChecked >= 3 && (sample.hasCountyLayer ? sample.countiesChecked >= 3 : true),
      });
      console.log(`  ${i + 1}/${provinces.length} ${code} ${name} 市=${sample.citiesChecked} 县=${sample.countiesChecked}${sample.hasCountyLayer ? "" : "（无县级层）"}`);
    }

    await runSearch();
    await runInteractions();
    await run3d();
    await runMobile(browser);

    // 全局错误断言
    const unexpectedAll = allUnexpectedEvents();
    record("运行错误", unexpectedAll.length === 0, "全程无未解释的 pageerror/console.error/requestfailed/4xx-5xx",
      unexpectedAll.map(prettyEvent).join(" | "), BASE + "/");
    const externalAll = [...new Map(runtime.externalRequests.map((e) => [e.url, e])).values()];
    record("运行错误", externalAll.length === 0, "全程无站外请求", externalAll.map((e) => e.url).join(" | "), BASE + "/");

    const endedAt = new Date().toISOString();
    const report = writeReport(version, startedAt, endedAt);
    console.log(`\n报告：${REPORT}`);
    console.log(`断言：${results.pass} 通过 / ${results.fail} 失败 / ${results.skip} 跳过`);
    console.log(`未解释错误：${report.unexpected.length}；预期 geo 404：${report.excluded.length}；站外请求：${report.external.length}`);
    console.log(`结果：${report.ok ? "PASS" : "FAIL"}`);
    await browser.close();
    process.exit(report.ok ? 0 : 1);
  } catch (e) {
    console.error("脚本异常：", e && e.stack || e);
    if (browser) await browser.close().catch(() => {});
    process.exit(2);
  }
})().catch((e) => {
  console.error("脚本异常：", e && e.stack || e);
  process.exit(2);
});
