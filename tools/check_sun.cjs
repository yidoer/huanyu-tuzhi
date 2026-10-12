/* check_sun.cjs — 太阳位置与昼夜计算的回归检查（无需浏览器）
 *
 * sun.js 里那套公式最容易悄悄写错：一个符号、一个 15 倍、一次时区偏移，
 * 页面照样能画出来，只是昼夜线整体偏了几十度——肉眼很难发现。
 * 这里拿公开的日出日落、二分二至、节气时刻做基准，逐条比对，
 * 不符即退出码 1，便于在提交前跑一遍。
 *
 * 用法：node tools/check_sun.cjs
 *
 * 说明：只用到 sun.js 的纯数学部分（subsolar / altitude / sunTimes /
 * termDates），不经过 d3，所以这里给 d3 一个空壳即可。
 */
"use strict";
const fs = require("fs");
const path = require("path");

global.d3 = global.d3 || {};   // sun.js 只在 cap/nightCap 里用 d3，本检查不触及

const SRC = path.join(__dirname, "..", "assets", "js", "sun.js");
const src = fs.readFileSync(SRC, "utf8").replace(/^const Sun = /m, "global.Sun = ");
eval(src);

let failed = 0, passed = 0;
function near(label, got, want, tol, unit) {
  const ok = Math.abs(got - want) <= tol;
  if (ok) { passed++; return; }
  failed++;
  console.log(`  FAIL  ${label}: got ${got.toFixed(3)}${unit}, want ${want}±${tol}${unit}`);
}
function eq(label, got, want) {
  if (got === want) { passed++; return; }
  failed++;
  console.log(`  FAIL  ${label}: got ${got}, want ${want}`);
}
/** 把 UTC 时刻换成北京时间 HH:MM */
const bj = (d) => d ? new Date(d.getTime() + 8 * 3600000).toISOString().slice(11, 16) : "—";
/** 把 "HH:MM" 换成分钟数，便于比较 */
const mins = (s) => { const [h, m] = s.split(":").map(Number); return h * 60 + m; };

console.log("sun.js 回归检查\n");

// ---- 1. 直射点：二分二至 ----
console.log("直射点");
for (const [iso, dec, lon, note] of [
  ["2026-06-21T12:00:00Z", 23.44, 0, "夏至"],
  ["2026-12-21T12:00:00Z", -23.44, 0, "冬至"],
  ["2026-03-20T12:00:00Z", 0, 0, "春分"],
  ["2026-09-23T12:00:00Z", 0, 0, "秋分"],
]) {
  const s = Sun.subsolar(new Date(iso));
  near(`${note} 赤纬`, s.dec, dec, 0.3, "°");
  near(`${note} 直射经度`, s.lon, lon, 3, "°");
}

// ---- 2. 昼夜：夏至 12:00 UTC 时各地应当如何 ----
console.log("昼夜判定（2026-06-21T12:00Z）");
{
  const t = new Date("2026-06-21T12:00:00Z");
  for (const [nm, lat, lon, wantDay] of [
    ["伦敦", 51.5, -0.13, true],
    ["纽约", 40.7, -74.0, true],
    ["开普敦", -33.9, 18.4, true],
    ["悉尼", -33.9, 151.2, false],
    ["北极点", 89.9, 0, true],     // 极昼
    ["南极点", -89.9, 0, false],   // 极夜
  ]) {
    eq(`${nm} 应为${wantDay ? "白昼" : "黑夜"}`, Sun.isDay(lat, lon, t), wantDay);
  }
}

// ---- 3. 日出日落与昼长（对照公开数据，北京时间）----
console.log("日出日落");
for (const [nm, lat, lon, day, rise, set, hours] of [
  ["北京 夏至", 39.9, 116.4, "2026-06-21T04:00:00Z", "04:46", "19:47", 14.99],
  ["北京 冬至", 39.9, 116.4, "2026-12-21T04:00:00Z", "07:33", "16:53", 9.33],
  ["广州 夏至", 23.1, 113.3, "2026-06-21T04:00:00Z", "05:41", "19:16", 13.58],
  // 乌鲁木齐在 87.6°E，比北京地方时晚约 2.2 小时，夏至日落约 21:56（北京时间）
  ["乌鲁木齐 夏至", 43.8, 87.6, "2026-06-21T04:00:00Z", "06:26", "21:56", 15.50],
]) {
  const r = Sun.sunTimes(lat, lon, new Date(day));
  near(`${nm} 日出`, mins(bj(r.rise)), mins(rise), 3, "分");
  near(`${nm} 日落`, mins(bj(r.set)), mins(set), 4, "分");
  near(`${nm} 昼长`, r.daylight / 3600000, hours, 0.12, "h");
}

// ---- 4. 极昼 / 极夜 ----
console.log("极昼极夜");
{
  const up = Sun.sunTimes(89, 0, new Date("2026-06-21T12:00:00Z"));
  eq("北极点夏至 alwaysUp", up.alwaysUp, true);
  near("北极点夏至昼长", up.daylight / 3600000, 24, 0.1, "h");
  const dn = Sun.sunTimes(89, 0, new Date("2026-12-21T12:00:00Z"));
  eq("北极点冬至 alwaysDown", dn.alwaysDown, true);
  near("北极点冬至昼长", dn.daylight / 3600000, 0, 0.1, "h");
}

// ---- 5. 二十四节气（2026，北京时间）----
console.log("二十四节气");
{
  const want = {
    小寒: "2026-01-05T16:21", 春分: "2026-03-20T22:38", 夏至: "2026-06-21T16:24",
    秋分: "2026-09-23T08:16", 冬至: "2026-12-22T04:54", 立春: "2026-02-04T03:58",
  };
  const terms = Sun.termDates(2026);
  eq("节气个数", terms.length, 24);
  for (const [nm, iso] of Object.entries(want)) {
    const t = terms.find(x => x.name === nm);
    if (!t) { failed++; console.log(`  FAIL  缺 ${nm}`); continue; }
    const got = new Date(t.date.getTime() + 8 * 3600000).toISOString().slice(0, 16);
    const dMin = Math.abs(new Date(got + "Z") - new Date(iso + "Z")) / 60000;
    near(`${nm} 时刻(${got} vs ${iso})`, dMin, 0, 5, "分");
  }
  // 顺序应按公历递增
  let ordered = true;
  for (let i = 1; i < terms.length; i++) if (terms[i].date < terms[i - 1].date) ordered = false;
  eq("节气按公历排序", ordered, true);
}

console.log(`\n通过 ${passed}，失败 ${failed}`);
process.exit(failed ? 1 : 0);
