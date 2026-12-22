/* check_world_label.cjs — 台湾省及其中县市不在地图/索引/检索中显示
 *
 * 断言的是**用户看得见的结果**，不是内部标志位：
 *   · 世界球体上没有「台」字标注，也没有 __id=710000 的板块；「中国」标注仍在且可见
 *   · 世界板块数由 177 变成 176；平面世界图由 175 变成 174（南极洲仍按原规则去掉）
 *   · 中国省图（#/100000）从 35 块变成 34 块（33 省 + 九段线），没有「台湾省」标注
 *   · 检索「台湾」「台北」不会出现台湾省或台北市的结果
 *   · 直接访问 #/710000 / #/710001 会被送回世界图，不会展示台湾条目
 *   · 全程零 pageerror / console.error
 *
 * 数据文件（data/places/710*.json、geo/710000.json）仍保留在仓库中，
 * 这里检查的是浏览层的显示过滤，不删除任何来源记录。
 *
 * 用法：node tools/check_world_label.cjs
 * 前置：仓库根目录起 `python -m http.server 8777`
 */
"use strict";

const { chromium } = require("playwright");

const BASE = process.env.BASE || "http://127.0.0.1:8777";

function assert(cond, msg) {
  if (!cond) throw new Error(msg);
}

/** 当前图面上的标注文本 + 真实可见性（去重叠把撞位的换成 display:none）。 */
function labels(page) {
  return page.$$eval("text.map-label", (els) =>
    els.map((e) => {
      const cs = getComputedStyle(e);
      return {
        text: e.textContent.trim(),
        display: cs.display,
        visibility: cs.visibility,
        opacity: parseFloat(cs.opacity),
        box: (() => { const b = e.getBoundingClientRect(); return { w: b.width, h: b.height }; })(),
      };
    })
  );
}

/** 等地图渲染完成：区域板块数与标注都到位。超时时报出实际数量。 */
async function waitMap(page, expectRegions, what) {
  try {
    await page.waitForFunction(
      (n) => document.querySelectorAll("path.region").length === n,
      expectRegions,
      { timeout: 20000 }
    );
  } catch (_) {
    const got = await page.evaluate(() => document.querySelectorAll("path.region").length);
    throw new Error(`${what}：期望 ${expectRegions} 块板块，实际 ${got} 块`);
  }
  await page.waitForTimeout(700);

  await page.waitForFunction(
    () => [...document.querySelectorAll("text.map-label")]
      .every((e) => parseFloat(getComputedStyle(e).opacity) > 0.99),
    null,
    { timeout: 5000 }
  ).catch(() => {});
}

/** 图面上不能出现台湾省或任何 710xxx 的板块。 */
async function assertNoTaiwanRegion(page, what) {
  const bad = await page.evaluate(() => {
    const hits = [];
    for (const p of document.querySelectorAll("path.region")) {
      const t = p.querySelector("title")?.textContent || "";
      if (p.__id === "710000" || /^7100/.test(p.__id || "") || t.includes("台湾")) {
        hits.push(`${p.__id || "?"}:${t}`);
      }
    }
    return hits;
  });
  assert(bad.length === 0, `${what}上仍出现台湾板块：${bad.join(", ")}`);
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push("console.error: " + m.text());
  });

  // ---------- 1) 世界球体：176 块，无台湾板块与标注，中国标注仍在 ----------
  await page.goto(BASE + "/#/", { waitUntil: "domcontentloaded" });
  await waitMap(page, 176, "世界球体（隐藏台湾后）");

  const isGlobe = await page.evaluate(() =>
    document.getElementById("map").classList.contains("is-globe")
  );
  assert(isGlobe, "世界图应默认是球体（is-globe）；否则这条检查没测到会标注的那一版");

  const world = await labels(page);
  const twLabels = world.filter((l) => l.text.includes("台"));
  assert(
    twLabels.length === 0,
    "世界图上不该有任何「台」字标注，实际有：" + JSON.stringify(twLabels)
  );
  const china = world.find((l) => l.text === "中国");
  assert(china, "世界图上「中国」的标注应当保留，实际标注：" + JSON.stringify(world.map((l) => l.text)));
  assert(
    china.display !== "none" && china.box.w > 0 && china.opacity > 0.9,
    "「中国」标注存在但不可见（display=" + china.display + " opacity=" + china.opacity + "）"
  );
  await assertNoTaiwanRegion(page, "世界球体");

  // 悬停命中测试：台湾原所在位置不应再有可悬停的板块（板块已整个从 SVG 移除）
  const leftover = await page.evaluate(() => {
    return [...document.querySelectorAll("path.region")]
      .filter((p) => /台湾|7100/.test((p.__id || "") + (p.querySelector("title")?.textContent || "")))
      .length;
  });
  assert(leftover === 0, "SVG 里仍有台湾相关板块：" + leftover);

  // ---------- 2) 平面世界图：174 块，同样无台湾 ----------
  await page.click("#btn-globe");
  await page.waitForFunction(
    () => !document.getElementById("map").classList.contains("is-globe"),
    null,
    { timeout: 15000 }
  );
  await waitMap(page, 174, "平面世界图（隐藏台湾并去掉南极洲后）");
  const flat = await labels(page);
  const flatTw = flat.filter((l) => l.text.includes("台"));
  assert(
    flatTw.length === 0,
    "平面世界图上不该有「台」字标注，实际：" + JSON.stringify(flatTw)
  );
  await assertNoTaiwanRegion(page, "平面世界图");

  // ---------- 3) 中国省图：34 块（33 省 + 九段线），无台湾省 ----------
  await page.goto(BASE + "/#/100000", { waitUntil: "domcontentloaded" });
  await waitMap(page, 34, "中国省图（隐藏台湾后）");
  const chinaTw = (await labels(page)).find((l) => l.text.includes("台"));
  assert(!chinaTw, "中国地图上仍出现「台」字标注：" + JSON.stringify(chinaTw));
  await assertNoTaiwanRegion(page, "中国省图");

  // ---------- 4) 检索：不返回台湾省、台北市 ----------
  await page.goto(BASE + "/#/", { waitUntil: "domcontentloaded" });
  await waitMap(page, 176, "世界球体");
  await page.click("#btn-search");
  await page.waitForSelector(".search-palette.is-open", { timeout: 5000 });
  await page.waitForFunction(
    () => !/正在载入/.test(document.getElementById("search-foot")?.textContent || ""),
    null,
    { timeout: 30000 }
  );
  for (const q of ["台湾", "台北"]) {
    await page.fill("#search-input", q);
    await page.waitForTimeout(350);
    // 只查「地点」结果名：其它条目的正文里提到「台湾省台北县」是合法内容
    // （例如盐城大丰区的得名由来），不能因为含「台湾」二字就判失败。
    const names = await page.$$eval(".search-row .search-main", (els) =>
      els.map((e) => e.textContent.replace(/\s+/g, " ").trim())
    );
    const bad = names.filter((t) => /^(台湾省|台北市|高雄市|台中市|台南市|新北市|桃园市)/.test(t));
    assert(bad.length === 0, `检索「${q}」仍返回台湾地点：` + bad.slice(0, 3).join(" | "));
  }
  await page.keyboard.press("Escape");
  await page.waitForTimeout(250);

  // ---------- 5) 深链 #/710000、#/710001 被送回世界图 ----------
  for (const code of ["710000", "710001"]) {
    await page.goto(BASE + "/#/" + code, { waitUntil: "domcontentloaded" });
    await page.waitForTimeout(1200);
    const hash = await page.evaluate(() => location.hash);
    assert(hash === "#/" || hash === "", `#/${code} 应被送回世界图，实际 hash=${hash}`);
    await waitMap(page, 176, `隐藏深链 #/${code} 回落世界图`);
    const title = await page.evaluate(() => document.getElementById("panel-title")?.textContent || "");
    assert(!title.includes("台湾"), `#/${code} 仍展示台湾条目：panel-title=${title}`);
  }

  assert(errors.length === 0, "浏览器报错：\n" + errors.join("\n"));

  console.log("OK: 世界/中国地图均无台湾省及其中县市板块与标注；检索无结果；#/710000 与 #/710001 回落世界图");
  await browser.close();
})().catch((e) => {
  console.error("FAIL:", e.message);
  process.exit(1);
});
