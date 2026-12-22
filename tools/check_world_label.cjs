/* check_world_label.cjs — 世界图不单独标注台湾（防止「与中国平级的国家」读法）
 *
 * 断言的是**用户看得见的结果**，不是内部标志位：
 *   · 世界球体上没有任何一行标注写着「台湾」（连「台」字都不许有），
 *     而「中国」的标注仍在且真的显示着（computed display，不是 hidden 属性）
 *   · 台湾板块的几何还在（177 块不变少），悬停提示仍念「台湾省」，
 *     <title> 仍念「台湾省」——不标注不等于把这块地变成无名装饰
 *   · 点台湾板块仍能下钻：#/710000，面包屑是「世界 › 中国 › 台湾省」
 *     （即站内口径仍把台湾放在中国之下，与「不标注」并不矛盾）
 *   · 反方向：中国地图（#/100000）上「台湾省」必须照常标注并显示——
 *     那一层它是省，与其余 33 个省级板块同级；在这里藏掉才是错的
 *   · 平面世界图（点「平面」）同样不许出现「台湾」标注
 *   · 全程零 pageerror / console.error
 *
 * 为什么要有这条脚本：默认实现很容易「顺手」把 labelOf 置空来消掉这行字，
 * 那样 tooltip、<title> 与点击下钻会一起哑掉（map.js 的 named(d) 就用 labelOf）。
 * 本脚本同时钉住「不标注」和「照样可点、照样有名」，两个方向都要对。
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
        // getBoundingClientRect 为空 = 没有字形落位；非空 = 屏幕上真占了一块
        box: (() => { const b = e.getBoundingClientRect(); return { w: b.width, h: b.height }; })(),
      };
    })
  );
}

/** 等世界图/省图渲染完成：区域板块数与标注都到位。超时时报出实际数量。 */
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
  await page.waitForTimeout(700);   // 等标注淡入的 320ms 过渡结束再量 opacity

  // 标注淡入是 320ms 的过渡，量 opacity 会撞上中间值。等它们都稳定在 1 再断言，
  // 并用「真的占了一块屏幕」而不是「opacity 恰好等于 1」作为可见的判据。
  await page.waitForFunction(
    () => [...document.querySelectorAll("text.map-label")]
      .every((e) => parseFloat(getComputedStyle(e).opacity) > 0.99),
    null,
    { timeout: 5000 }
  ).catch(() => {});
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push("console.error: " + m.text());
  });

  // ---------- 1) 世界球体：没有「台湾」标注，但「中国」标注在且可见 ----------
  await page.goto(BASE + "/#/", { waitUntil: "domcontentloaded" });
  await waitMap(page, 177, "世界球体");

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

  // 台湾板块本身必须还在：177 块一块不少，而且要能被悬停/点开
  const plate = await page.evaluate(() => {
    const tw = [...document.querySelectorAll("path.region")].find((p) => p.__id === "710000");
    if (!tw) return { exists: false };
    const b = tw.getBoundingClientRect();
    const title = tw.querySelector("title");
    return {
      exists: true,
      title: title ? title.textContent : null,
      x: b.x + b.width / 2,
      y: b.y + b.height / 2,
    };
  });
  assert(plate.exists, "世界图上的台湾板块（__id=710000）不见了——不标注不等于删掉这块地");
  assert(
    plate.title === "台湾省",
    "台湾板块的 <title> 应仍是「台湾省」（悬停/读屏要念得出来），实际：" + plate.title
  );

  // ---------- 2) 悬停：提示框真的弹出来念「台湾省」 ----------
  const hover = await page.evaluate((pt) => {
    const tw = [...document.querySelectorAll("path.region")].find((p) => p.__id === "710000");
    tw.dispatchEvent(
      new MouseEvent("mousemove", { clientX: pt.x, clientY: pt.y, bubbles: true })
    );
    const el = document.getElementById("map-tooltip");
    return {
      hidden: el.hidden,
      display: getComputedStyle(el).display,
      text: el.textContent.trim(),
    };
  }, plate);
  assert(hover.text === "台湾省", "悬停提示应念「台湾省」，实际：" + hover.text);
  assert(
    hover.display !== "none",
    "悬停提示设了 text 却没显示出来（display=" + hover.display + " hidden=" + hover.hidden + "）"
  );

  // 移开就收起（反方向）
  await page.evaluate(() => {
    const tw = [...document.querySelectorAll("path.region")].find((p) => p.__id === "710000");
    tw.dispatchEvent(new MouseEvent("mouseleave", { bubbles: true }));
  });
  const after = await page.evaluate(() => {
    const el = document.getElementById("map-tooltip");
    return { hidden: el.hidden, display: getComputedStyle(el).display };
  });
  assert(
    after.display === "none",
    "移开台湾板块后提示框应 hidden，实际 display=" + after.display
  );

  // ---------- 3) 点台湾板块仍能下钻到 #/710000 ----------
  await page.evaluate(() => {
    const tw = [...document.querySelectorAll("path.region")].find((p) => p.__id === "710000");
    tw.dispatchEvent(new MouseEvent("click", { bubbles: true }));
  });
  await page.waitForFunction(() => location.hash === "#/710000", null, { timeout: 15000 });
  await waitMap(page, 22, "台湾 22 县市");       // 台湾 22 个县市
  const breadcrumb = await page.evaluate(() =>
    (document.getElementById("breadcrumb").textContent || "").replace(/\s+/g, " ").trim()
  );
  assert(
    breadcrumb.includes("中国") && breadcrumb.includes("台湾省"),
    "下钻到台湾后，面包屑应把台湾挂在中国之下（世界 › 中国 › 台湾省），实际：" + breadcrumb
  );

  // ---------- 4) 反方向：中国省图上「台湾省」必须照常标注且可见 ----------
  await page.goto(BASE + "/#/100000", { waitUntil: "domcontentloaded" });
  await waitMap(page, 35, "中国省图（34 省 + 九段线）");   // 34 个省级板块（含港澳台）+ 九段线
  const chinaTw = (await labels(page)).find((l) => l.text === "台湾省");
  assert(chinaTw, "中国地图上「台湾省」的标注被误伤了——它在这一层是省，应当照常标注");
  assert(
    chinaTw.display !== "none" && chinaTw.box.w > 0 && chinaTw.opacity > 0.9,
    "中国地图上「台湾省」标注存在但不可见（display=" +
      chinaTw.display + " opacity=" + chinaTw.opacity + "）"
  );

  // ---------- 5) 平面世界图：同样不许出现「台湾」标注 ----------
  await page.goto(BASE + "/#/", { waitUntil: "domcontentloaded" });
  await waitMap(page, 177, "世界球体");
  await page.click("#btn-globe");
  await page.waitForFunction(
    () => !document.getElementById("map").classList.contains("is-globe"),
    null,
    { timeout: 15000 }
  );
  await page.waitForFunction(
    () => document.querySelectorAll("path.region").length === 175,
    null,
    { timeout: 15000 }
  );   // 平面世界图去掉南极洲（177-2）
  const flat = await labels(page);
  const flatTw = flat.filter((l) => l.text.includes("台"));
  assert(
    flatTw.length === 0,
    "平面世界图上不该有「台」字标注，实际：" + JSON.stringify(flatTw)
  );

  assert(errors.length === 0, "浏览器报错：\n" + errors.join("\n"));

  console.log("OK: 世界图无「台湾」标注（球体/平面）且「中国」仍在；悬停仍念「台湾省」；点选仍下钻 #/710000；中国地图仍标注「台湾省」");
  await browser.close();
})().catch((e) => {
  console.error("FAIL:", e.message);
  process.exit(1);
});

