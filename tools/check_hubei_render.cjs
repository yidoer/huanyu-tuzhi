/* check_hubei_render.cjs — 湖北条目在真实浏览器里的渲染回归
 *
 * validate.py 只能证明 JSON 合法，证明不了页面把字段画出来了：一个键名写错、
 * 路由断掉、或图片 src 失效，数据看着都对，页面却是空白。这里用真实浏览器
 * 打开几条湖北条目，断言**用户看得见的结果**，而不是内部标志：
 *
 *   - 概况/名胜/历史变迁/特色饮食 等小节确实渲染，且文本非空
 *   - 本轮补入的历史名人真的列在页面上（江夏区熊廷弼、鹤峰县容美土司）
 *   - 本轮补入的地理标志/菜品真的列在页面上（房县黑木耳、沙市早堂面）
 *   - 被剔除的寄籍者不再出现（竹山县辜用琥是江西人）
 *   - 有图的条目，<img> 真的解码成功（naturalWidth > 0；懒加载的强制 eager）
 *   - 全程无 console error / pageerror
 *
 * 用法：node tools/check_hubei_render.cjs [baseUrl]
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
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(`${BASE}/#/${adcode}`, { waitUntil: "networkidle" });
  await page.waitForSelector(".entry, .place, h1, main", { timeout: 15000 }).catch(() => {});
  await page.waitForTimeout(600);
  const text = await page.evaluate(() => document.body.innerText);
  const html = await page.content();
  return { text, html, errors };
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();

  // --- 武汉市：字段最全的一条 ---
  console.log("武汉市 420100");
  {
    const { text, errors } = await openEntry(page, "420100");
    ok("标题含「武汉市」", text.includes("武汉市"));
    ok("渲染「名胜」小节", text.includes("名胜"));
    ok("渲染「历史变迁」小节", text.includes("历史变迁"));
    ok("渲染「特色饮食」小节", text.includes("特色饮食"));
    ok("饮食列出热干面", text.includes("热干面"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 江夏区：本轮补入的明代人物是否真的列出 ---
  console.log("江夏区 420115");
  {
    const { text, errors } = await openEntry(page, "420115");
    ok("标题含「江夏区」", text.includes("江夏区"));
    ok("历史名人列出熊廷弼", text.includes("熊廷弼"));
    ok("历史名人列出贺逢圣", text.includes("贺逢圣"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 竹山县：被剔除的寄籍者不应出现 ---
  console.log("竹山县 420323");
  {
    const { text, errors } = await openEntry(page, "420323");
    ok("标题含「竹山县」", text.includes("竹山县"));
    ok("不再列出寄籍江西的辜用琥", !text.includes("辜用琥"));
    ok("不再列出寄籍浙江的王诤", !text.includes("王诤"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 鹤峰县：本地容美土司应保留 ---
  console.log("鹤峰县 422828");
  {
    const { text, errors } = await openEntry(page, "422828");
    ok("标题含「鹤峰县」", text.includes("鹤峰县"));
    ok("历史名人列出容美土司田舜年", text.includes("田舜年"));
    ok("饮食列出鹤峰茶", text.includes("鹤峰茶"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 房县 / 沙市区：本轮并入的地理标志与菜品 ---
  console.log("房县 420325 / 沙市区 421002");
  {
    const { text, errors } = await openEntry(page, "420325");
    ok("房县饮食列出房县黑木耳", text.includes("房县黑木耳"));
    ok("房县饮食列出房县香菇", text.includes("房县香菇"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }
  {
    const { text, errors } = await openEntry(page, "421002");
    ok("沙市区饮食列出早堂面", text.includes("早堂面"));
    ok("沙市区不误挂武汉热干面", !text.includes("热干面"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 本轮补入的气候与民俗：条目自身数据（兴山=本县气候表；黄州区=市域民俗） ---
  console.log("气候（兴山县 420526 = 本县气候表；东宝区 420802）");
  {
    const { text, errors } = await openEntry(page, "420526");
    ok("渲染「气候」小节", text.includes("气候"));
    ok("列出兴山本县年均温 16.9℃", text.includes("16.9"));
    ok("气候标注本县来源而非市域值", !text.includes("市域值"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }
  {
    const { text, errors } = await openEntry(page, "420802");
    ok("东宝区气候渲染市域值标注", text.includes("市域值"));
    ok("东宝区气候来自荆门市", text.includes("荆门市市域值"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }
  console.log("民俗（黄州区 421102 = 市域民俗标注；阳新县 420222 = 本县非遗）");
  {
    const { text, errors } = await openEntry(page, "421102");
    ok("渲染「风土人情」小节", text.includes("风土人情"));
    ok("民俗带「黄冈市市域民俗」标注", text.includes("黄冈市市域民俗"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }
  {
    const { text, errors } = await openEntry(page, "420222");
    ok("阳新民俗列出本县国家级非遗「阳新布贴」", text.includes("阳新布贴"));
    ok("阳新民俗不误标市域值", !text.includes("市域民俗"));
    ok("民俗来源可点开（湖北省文旅厅）",
       text.includes("非物质文化遗产代表性项目名录"));
    ok("无 console/page 错误", errors.length === 0, errors.slice(0, 2).join(" | "));
  }

  // --- 有图的条目：断言图片真的解码成功 ---
  console.log("图片解码（强制 eager，规避懒加载）");
  {
    await openEntry(page, "422801");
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
