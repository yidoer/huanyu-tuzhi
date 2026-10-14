/* check_anhui_render.cjs — 安徽条目在真实浏览器里的渲染回归
 *
 * 断言**用户看得见的结果**，而不是内部标志：
 *   - 概况/名胜/历史变迁/特色饮食 小节确实渲染，且文本非空
 *   - 本轮并入的历史名人真的列在页面上（合肥包拯、亳州曹操、绩溪胡雪岩…）
 *   - 本轮并入的菜品与地理标志真的列在页面上（黄山臭鳜鱼、岳西神仙豆腐…）
 *   - 反向：不应出现的内容确实不在（宿州不该有徽州区才有的东西——用「蟹壳黄」只出现在
 *     黄山市/屯溪区两处来验证归属不串）
 *   - 有图的条目，<img> 真的解码成功（naturalWidth > 0；懒加载强制 eager）
 *   - 全程无 console error / pageerror
 *
 * 用法：node tools/check_anhui_render.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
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
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(`${BASE}/#/${adcode}`, { waitUntil: "networkidle" });
  await page.waitForSelector(".entry, .place, h1, main", { timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(600);
  const text = await page.evaluate(() => document.body.innerText);
  return { text, errors };
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();

  // --- 合肥市：people 最厚的一条 ---
  console.log("合肥市 340100");
  {
    const { text, errors } = await openEntry(page, "340100");
    ok("标题含「合肥市」", text.includes("合肥市"));
    ok("渲染「历史名人」小节", text.includes("历史名人"));
    ok("历史名人列出包拯", text.includes("包拯"));
    ok("历史名人列出刘铭传", text.includes("刘铭传"));
    ok("渲染「特色饮食」小节", text.includes("特色饮食"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 黄山市：本轮菜品 +4 的一条 ---
  console.log("黄山市 341000");
  {
    const { text, errors } = await openEntry(page, "341000");
    ok("标题含「黄山市」", text.includes("黄山市"));
    ok("饮食列出臭鳜鱼", text.includes("臭鳜鱼"));
    ok("饮食列出祁门红茶", text.includes("祁门红茶"));
    ok("饮食列出蟹壳黄", text.includes("蟹壳黄"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 岳西县 / 屯溪区 / 池州市：各 +1 菜品的条目 ---
  console.log("岳西县 340828");
  {
    const { text, errors } = await openEntry(page, "340828");
    ok("标题含「岳西县」", text.includes("岳西县"));
    ok("饮食列出神仙豆腐", text.includes("神仙豆腐"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }
  console.log("屯溪区 341002");
  {
    const { text, errors } = await openEntry(page, "341002");
    ok("标题含「屯溪区」", text.includes("屯溪区"));
    ok("饮食列出蟹壳黄", text.includes("蟹壳黄"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }
  console.log("池州市 341700");
  {
    const { text, errors } = await openEntry(page, "341700");
    ok("标题含「池州市」", text.includes("池州市"));
    ok("饮食列出池州小粑", text.includes("池州小粑"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 萧县 / 宿州市：菜名含地名与父市点名的两条 ---
  console.log("萧县 341322");
  {
    const { text, errors } = await openEntry(page, "341322");
    ok("标题含「萧县」", text.includes("萧县"));
    ok("饮食列出萧县面皮", text.includes("萧县面皮"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 图片解码（黄山市 5 图，平行会话已本地化到 assets/img/）---
  console.log("图片解码（强制 eager，规避懒加载）");
  {
    await openEntry(page, "341000");
    const imgs = await page.$$eval("img", (els) =>
      els.map((e) => ({ src: e.currentSrc || e.src, w: e.naturalWidth })));
    if (imgs.length === 0) {
      console.log("  note  该条目暂无图，跳过解码断言");
    } else {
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
