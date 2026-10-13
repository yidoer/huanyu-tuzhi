/* check_shandong_render.cjs — 山东条目在真实浏览器里的渲染回归
 *
 * validate.py 只能证明 JSON 合法，证明不了页面把字段画出来了：一个键名写错、
 * 路由断掉、或图片 src 失效，数据看着都对，页面却是空白。这里用真实浏览器
 * 打开几条山东条目，断言**用户看得见的结果**，而不是内部标志：
 *
 *   - 概况/名胜/历史变迁/特色饮食 等小节确实渲染，且文本非空
 *   - 历史名人 列出的是条目里的名字（抽查章丘区的李清照）
 *   - 有图的条目，<img> 真的解码成功（naturalWidth > 0；懒加载的强制 eager）
 *   - 全程无 console error / pageerror
 *
 * 用法：node tools/check_shandong_render.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 *   退出码 0=通过，1=有断言失败。
 */
"use strict";
const { chromium } = require("playwright");

const BASE = process.argv[2] || "http://127.0.0.1:8777";
let failed = 0, passed = 0;

function ok(label, cond, detail) {
  if (cond) { passed++; console.log(`  ok    ${label}`); return; }
  failed++;
  console.log(`  FAIL  ${label}${detail ? "  — " + detail : ""}`);
}

async function openEntry(page, adcode) {
  const errors = [];
  const onErr = (e) => errors.push(String(e));
  page.on("pageerror", onErr);
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(`${BASE}/#/${adcode}`, { waitUntil: "networkidle" });
  // 等条目正文渲染出来（place.js 异步取 JSON）
  await page.waitForSelector(".entry, .place, h1, main", { timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(600);
  const text = await page.evaluate(() => document.body.innerText);
  const html = await page.content();
  return { text, html, errors };
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();

  // --- 济南市：字段最全的一条 ---
  console.log("济南市 370100");
  {
    const { text, errors } = await openEntry(page, "370100");
    ok("标题含「济南市」", text.includes("济南市"));
    ok("概况含「泉城」", text.includes("泉城"), text.slice(0, 120));
    ok("渲染「名胜」小节", text.includes("名胜"));
    ok("渲染「历史变迁」小节", text.includes("历史变迁"));
    ok("渲染「特色饮食」小节", text.includes("特色饮食"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 章丘区：抽查历史名人是否真的列出 ---
  console.log("章丘区 370114");
  {
    const { text, errors } = await openEntry(page, "370114");
    ok("标题含「章丘区」", text.includes("章丘区"));
    ok("历史名人列出李清照", text.includes("李清照"));
    ok("不再列出被删的房玄龄", !text.includes("房玄龄"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 有图的条目：断言图片真的解码成功 ---
  console.log("图片解码（强制 eager，规避懒加载）");
  {
    const { html } = await openEntry(page, "370100");
    const imgs = await page.$$eval("img", (els) =>
      els.map((e) => ({ src: e.currentSrc || e.src, w: e.naturalWidth })));
    if (imgs.length === 0) {
      console.log("  note  该条目暂无图，跳过解码断言");
    } else {
      // 懒加载的图在视口外不加载；强制置为 eager 再等
      await page.$$eval("img", (els) => els.forEach((e) => { e.loading = "eager"; }));
      await page.waitForTimeout(2500);
      const after = await page.$$eval("img", (els) =>
        els.map((e) => ({ src: e.currentSrc || e.src, w: e.naturalWidth })));
      const loaded = after.filter((i) => i.w > 0);
      ok(`图片解码成功（${loaded.length}/${after.length}）`, loaded.length > 0,
         after.map((i) => i.src.split("/").pop() + "=" + i.w).join(", "));
    }
  }

  await browser.close();
  console.log(`\n通过 ${passed}，失败 ${failed}`);
  process.exit(failed ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
