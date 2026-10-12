/* sun.js — 太阳位置与昼夜界线的天文计算（无 DOM 依赖）
 *
 * 只做一件事：给定时刻，算出太阳直射点、任意地点的太阳高度角、
 * 以及「昼夜界线」这条等高度角圈的几何。全部在浏览器内完成，
 * 不请求任何第三方天文接口。
 *
 * 采用 NOAA / 天文年历常用的低精度公式（视黄经误差 < 0.01°，
 * 换算到地表约 1 公里量级），对一张世界地图而言远够用。
 * 明确不计入的：地形高度、大气折射的逐点差异（只统一取
 * -0.8333° 这一标准日出日落阈值）、天气与建筑遮挡。
 */

const Sun = (() => {
  const D2R = Math.PI / 180;
  const R2D = 180 / Math.PI;

  /* 日出日落的标准定义：太阳**中心**几何高度角 ≤ -0.8333°
   * （-0.8333° = 50′ 蒙气差 + 16′ 太阳视半径）时视为日落之后。 */
  const HORIZON = -0.8333;

  /* 晨昏蒙影的三个阶段（太阳高度角），用于给昼夜界线做渐层。 */
  const TWILIGHT = { civil: -6, nautical: -12, astronomical: -18 };

  /* 一个儒略世纪的天数 / J2000.0 历元 */
  const J2000 = 2451545.0;

  /** JS Date → 儒略日 */
  function julianDay(date) {
    return date.getTime() / 86400000 + 2440587.5;
  }

  /**
   * 太阳视黄经（度，0–360）。春分点为 0°，夏至点 90°。
   * 含中心差（1.915 sin g + 0.020 sin 2g）与黄赤交角。
   */
  function apparentLongitude(date) {
    const d = julianDay(date) - J2000;
    const L = 280.460 + 0.9856474 * d;             // 平黄经
    const g = ((357.528 + 0.9856003 * d) % 360) * D2R;  // 平近点角
    return ((L + 1.915 * Math.sin(g) + 0.020 * Math.sin(2 * g)) % 360 + 360) % 360;
  }

  /**
   * 太阳直射点（赤纬 dec、经度 lon，单位度）。
   * lon 为地理经度：正东、负西。
   */
  function subsolar(date) {
    const d = julianDay(date) - J2000;
    const lam = apparentLongitude(date) * D2R;
    const eps = (23.439 - 0.0000004 * d) * D2R;    // 黄赤交角
    const dec = Math.asin(Math.sin(eps) * Math.sin(lam));
    const ra = Math.atan2(Math.cos(eps) * Math.sin(lam), Math.cos(lam));
    // 格林尼治平恒星时（小时）→ 直射点经度
    const gmst = (18.697374558 + 24.06570982441908 * d) % 24;
    let lon = (ra * R2D / 15 - gmst) * 15;
    lon = ((lon + 540) % 360) - 180;
    return { dec: dec * R2D, lon };
  }

  /** 某地点在给定时刻的太阳高度角（度）。 */
  function altitude(lat, lon, date) {
    const s = subsolar(date);
    const p = lat * D2R, p0 = s.dec * D2R, dl = (lon - s.lon) * D2R;
    const sinAlt = Math.sin(p) * Math.sin(p0) +
                   Math.cos(p) * Math.cos(p0) * Math.cos(dl);
    return Math.asin(Math.max(-1, Math.min(1, sinAlt))) * R2D;
  }

  /** 该时刻该地是否为白天（太阳中心高度角 ≥ -0.8333°）。 */
  function isDay(lat, lon, date) {
    return altitude(lat, lon, date) >= HORIZON;
  }

  /**
   * 「太阳高度角 ≥ alt」的区域边界——球面上的一个小圆，
   * 圆心即直射点。alt ≤ 0 时是昼半球（含晨昏线），
   * alt > 0 时是极昼范围；都用 d3.geoCircle 生成，
   * 它能正确处理半径 > 90°（小圆把极点包进去）的情形。
   */
  function cap(date, alt) {
    const s = subsolar(date);
    return d3.geoCircle().center([s.lon, s.dec]).radius(90 + alt).precision(2)();
  }

  /**
   * 「太阳高度角 ≤ alt」的区域边界——以直射点的**对跖点**为圆心的小圆。
   * alt = 0 即夜半球，alt = -6/-12/-18 依次是民用/航海/天文晨昏蒙影的内圈，
   * 由外向内叠画即可得到一条自然的昼夜渐变带。
   */
  function nightCap(date, alt) {
    const s = subsolar(date);
    const anti = [((s.lon + 180 + 540) % 360) - 180, -s.dec];
    return d3.geoCircle().center(anti).radius(90 + alt).precision(2)();
  }

  /**
   * 某地的日出、日落与昼长（返回 UTC 的 Date；极昼极夜时 rise/set 为 null）。
   *
   * 时间窗取**当地太阳日**（当地太阳时午夜起 24 小时），而不是 UTC 日：
   * 东经地区在 UTC 日 00:00 时往往已经天亮，按 UTC 日扫会先遇到日落、
   * 把「次日日出」当成今天的日出。昼长则直接按采样积分给出，
   * 这样极昼（全天 24h）与极夜（0h）也自然成立，无需特判。
   */
  function sunTimes(lat, lon, date) {
    const dayStart = Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate())
                     - (lon / 15) * 3600000;      // 当地太阳时午夜（UTC）
    const stepMin = 1;                            // 1 分钟采样
    const steps = 24 * 60 / stepMin;
    const f = (h) => altitude(lat, lon, new Date(dayStart + h * 3600000)) - HORIZON;

    let rise = null, set = null, lit = 0;
    let prev = f(0);
    for (let i = 1; i <= steps; i++) {
      const h = (i * stepMin) / 60;
      const cur = f(h);
      if (cur > 0) lit += stepMin;
      if (prev <= 0 && cur > 0 && rise === null) rise = bisect(f, h - stepMin / 60, h);
      if (prev > 0 && cur <= 0 && set === null) set = bisect(f, h - stepMin / 60, h);
      prev = cur;
    }
    const at = (h) => h === null ? null : new Date(dayStart + h * 3600000);
    return {
      rise: at(rise), set: at(set),
      daylight: lit * 60000,
      alwaysUp: rise === null && set === null && f(12) > 0,
      alwaysDown: rise === null && set === null && f(12) <= 0,
    };
  }

  function bisect(f, lo, hi) {
    for (let i = 0; i < 40; i++) {
      const mid = (lo + hi) / 2;
      if (f(mid) === 0) return mid;
      if (f(mid) < 0) lo = mid; else hi = mid;
    }
    return (lo + hi) / 2;
  }

  /* 二十四节气：太阳视黄经每 15° 一个节点。 */
  const TERMS = [
    ["小寒", 285], ["大寒", 300], ["立春", 315], ["雨水", 330],
    ["惊蛰", 345], ["春分", 0], ["清明", 15], ["谷雨", 30],
    ["立夏", 45], ["小满", 60], ["芒种", 75], ["夏至", 90],
    ["小暑", 105], ["大暑", 120], ["立秋", 135], ["处暑", 150],
    ["白露", 165], ["秋分", 180], ["寒露", 195], ["霜降", 210],
    ["立冬", 225], ["小雪", 240], ["大雪", 255], ["冬至", 270],
  ];

  /**
   * 某年某节气对应的时刻（UTC）。
   * 从该年 1 月 1 日起按视黄经的角速度（约 0.9856°/日）估算初值，再牛顿迭代收敛。
   */
  function termDate(year, longitude) {
    const target = ((longitude % 360) + 360) % 360;
    let t = Date.UTC(year, 0, 1) + (target / 0.9856) * 86400000;
    // 目标黄经在年内可能落在年初之前（如小寒在 1 月），回退一个回归年再找
    if (target > 280) t -= 365.2422 * 86400000;
    for (let i = 0; i < 12; i++) {
      const lam = apparentLongitude(new Date(t));
      let diff = target - lam;
      while (diff > 180) diff -= 360;
      while (diff < -180) diff += 360;
      t += (diff / 0.9856) * 86400000;
      if (Math.abs(diff) < 1e-6) break;
    }
    return new Date(t);
  }

  /** 一年 24 节气 → [{name, longitude, date}]，按公历时间排序。 */
  function termDates(year) {
    return TERMS
      .map(([name, lon]) => ({ name, longitude: lon, date: termDate(year, lon) }))
      .sort((a, b) => a.date - b.date);
  }

  return {
    HORIZON, TWILIGHT, TERMS,
    julianDay, apparentLongitude, subsolar, altitude, isDay,
    cap, nightCap, sunTimes, termDate, termDates,
  };
})();
