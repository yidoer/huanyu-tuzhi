/* check_shanxi_render.cjs — 山西(14) 落库内容在真实浏览器里的渲染检查
 *
 * 断言的是**用户看得见的结果**，不是内部标志：
 *   - 气候段的 .stat-v 里真的出现模板数值（如洪洞县 13.1℃）且带「临汾市域值」标注；
 *   - 城市布局 / 风土人情 两段有正文；
 *   - 资料来源段真的列出该气候模板页 URL。
 *
 * 同时查**反面**（这是本检查存在的理由）：人工写过 climate 的条目
 *   - 太原市(140100)、介休市(140781) 必须仍是人工值，且资料来源里
 *     **不得**出现该市气候模板（否则说明生成层覆盖了人工层），
 *   - 介休市不得出现「临汾市域值」（它在晋中，不是临汾）。
 *
 * 用法：node tools/check_shanxi_render.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 */
"use strict";
const { chromium } = require("playwright-core");

const BASE = (process.argv[2] || "http://127.0.0.1:8777").replace(/\/?$/, "/");
let pass = 0, fail = 0, allOk = true;
function report(ok, label, extra) {
  ok ? pass++ : fail++;
  if (!ok) allOk = false;
  console.log(`  ${ok ? "✓" : "✗"} ${label}${ok || !extra ? "" : "  ← " + extra}`);
}

async function open(page, adcode) {
  await page.goto(BASE + "#/" + adcode, { waitUntil: "networkidle" });
  await page.waitForTimeout(400);
}

async function probe(page) {
  return page.evaluate(() => {
    const sec = (k) => {
      const s = [...document.querySelectorAll(".section")].find((x) =>
        x.querySelector("h3")?.textContent.includes(k));
      return s ? s.innerText : "";
    };
    return {
      climateSection: sec("气候"),
      climateKeys: [...document.querySelectorAll(".stat-k")].map((e) => e.textContent.trim()),
      climateVals: [...document.querySelectorAll(".stat-v")].map((e) => e.textContent.trim()),
      layoutSection: sec("城市布局"),
      customsSection: sec("风土人情"),
      srcSection: sec("资料来源"),
      srcLinks: [...document.querySelectorAll(".src-list a")].map((e) => e.href),
      bodyLen: document.body.innerText.length,
    };
  });
}

/* [adcode, 标签, 气候段必须出现, 气候段必须不出现, 布局/民俗断言, 来源必须含/不含] */
const CHECKS = [
  // —— 生成层（模板值）必须真的落到屏幕上 ——
  ["141024", "洪洞县（父市模板值）", ["13.1℃", "临汾市域值"], [],
    { layout: true, customs: "洪洞道情" },
    { srcHas: "Template:临汾市气候数据" }],
  ["140302", "阳泉城区（父市模板值）", ["11.3℃", "阳泉市域值"], [],
    { layout: true, customs: null },
    { srcHas: "Template:阳泉市气候数据" }],
  ["140828", "夏县（父市模板值）", ["14.2℃", "运城市域值"], [],
    { layout: true, customs: null },
    { srcHas: "Template:运城市气候数据" }],
  ["140223", "广灵县（布局+民俗）", ["7.3℃", "大同市域值"], [],
    { layout: true, customs: "广灵染色剪纸" },
    { srcHas: "Template:大同市气候数据" }],

  // —— 反面：人工层优先，生成层不得越位 ——
  ["140100", "太原市（人工气候）", ["10.0°C"], ["市域值"],
    { layout: null, customs: null },
    { srcNotHas: "气候数据" }],
  ["140781", "介休市（人工气候，在晋中）", ["10.6℃"], ["市域值", "临汾市域值"],
    { layout: null, customs: null },
    { srcNotHas: "气候数据" }],
  ["140428", "长子县（人工 climate 非模板）", ["三面环山"], [],
    { layout: true, customs: "长子鼓书" },
    { srcNotHas: "Template:" }],
];

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const pageErrors = [];
  page.on("pageerror", (e) => pageErrors.push(String(e)));
  page.on("console", (m) => { if (m.type() === "error") pageErrors.push(m.text()); });

  for (const [ad, label, mustHave, mustNotHave, txt, src] of CHECKS) {
    console.log(`\n${ad} ${label}`);
    await open(page, ad);
    const p = await probe(page);

    report(p.bodyLen > 200, `${label}: 页面有内容 (${p.bodyLen} 字符)`);
    for (const v of mustHave) {
      report(p.climateSection.includes(v) || p.climateVals.some((x) => x.includes(v)),
        `${label}: 气候段出现「${v}」`, p.climateSection.slice(0, 160));
    }
    for (const v of mustNotHave) {
      report(!p.climateSection.includes(v),
        `${label}: 气候段不含「${v}」`, p.climateSection.slice(0, 160));
    }
    if (txt.layout === true) {
      const body = p.layoutSection.replace(/^城市布局\s*/, "").trim();
      report(body.length > 15, `${label}: 城市布局段有正文 (${body.length} 字)`, body.slice(0, 80));
    }
    if (txt.customs) {
      const body = p.customsSection.replace(/^风土人情\s*/, "").trim();
      report(body.includes(txt.customs), `${label}: 风土人情段含「${txt.customs}」`, body.slice(0, 120));
    }
    if (src.srcHas) {
      report(p.srcLinks.some((u) => decodeURIComponent(u).includes(src.srcHas)),
        `${label}: 资料来源含 ${src.srcHas}`,
        p.srcLinks.map((u) => decodeURIComponent(u)).join(" "));
    }
    if (src.srcNotHas) {
      report(!p.srcLinks.some((u) => decodeURIComponent(u).includes(src.srcNotHas)),
        `${label}: 资料来源不含 ${src.srcNotHas}`,
        p.srcLinks.map((u) => decodeURIComponent(u)).join(" "));
    }
  }

  // 省级条目不应被模板值顶替（140000 的人工气候必须原样）
  console.log("\n140000 山西省（省级，人工气候）");
  await open(page, "140000");
  const s = await probe(page);
  report(s.climateSection.includes("温带大陆性季风气候"),
    "山西省: 气候段仍是人工值", s.climateSection.slice(0, 160));
  report(!s.climateSection.includes("市域值"), "山西省: 气候段无「市域值」标注");

  report(pageErrors.length === 0, `无 pageerror / console.error (${pageErrors.length})`,
    pageErrors.slice(0, 3).join(" | "));

  await browser.close();
  console.log(`\n通过 ${pass}，失败 ${fail}`);
  process.exit(allOk ? 0 : 1);
})();
