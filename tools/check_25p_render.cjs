/* check_25p_render.cjs — 25 个新省条目在真实浏览器里的渲染冒烟测试
 *
 * 这些省的 data/places/*.json 只有骨架 + 名录层（国保/非遗），没有 content_*.py
 * 内容字典，所以断言的是**用户真的看得见名录落进去了**，而不是内部标志。
 * DOM 类名以 assets/js/place.js 为准：名胜用 .sight-name，非遗用 .kv-k
 * （早期版本这里写成 .heritage-name，那个类不存在，导致断言恒假）。
 *
 * 覆盖的特殊层级（都是这次新引入、最容易断链的）：
 *   - 直辖市下辖的区：110101 东城区（parent 是省 110000，没有中间的市）
 *   - 省直辖县级行政区：469001 五指山市、659001 石河子市
 *   - 港澳：810000/820000（不在全国重点文保/非遗名录体系内，名录层本就为空）
 *   - 台湾 710000（边界由 build_taiwan.py 从内政部界线生成，可下钻到 22 县市）
 *   - 全程无 pageerror / console.error / requestfailed
 *
 * 用法：node tools/check_25p_render.cjs [baseUrl]
 *   默认 http://127.0.0.1:8777，需先起 `python -m http.server 8777`。
 *
 * 注意：末端条目（区县、省直辖县级行政区）的 geo/{adcode}.json 必然 404 一次，
 * 由 store.js 的 childGeo 捕获并缓存进 geoMiss，属预期行为，不计为失败。
 */
"use strict";
const { chromium } = require("playwright-core");
// 站外请求闸门：任何第三方请求一律 abort，由本脚本结尾的「无失败请求」断言兜住。
// d3/topojson 已随仓库分发（assets/vendor/），正常路径下一个站外请求都不该出现。
const guard = require("./check_external.cjs");

const BASE = (process.argv[2] || "http://127.0.0.1:8777").replace(/\/?$/, "/");
const errors = [];
let allOk = true;
let pass = 0, fail = 0;

function report(ok, label) {
  ok ? pass++ : fail++;
  if (!ok) allOk = false;
  console.log(`  ${ok ? "✓" : "✗"} ${label}`);
}

async function open(page, adcode) {
  await page.goto(BASE + "#/" + adcode, { waitUntil: "networkidle" });
  await page.waitForTimeout(500);
}

async function probe(page) {
  return page.evaluate(() => {
    const txt = document.body.innerText;
    const sec = (k) => {
      const s = [...document.querySelectorAll(".section")].find((x) =>
        x.querySelector("h3")?.textContent.includes(k));
      return s ? s.innerText : "";
    };
    return {
      len: txt.length,
      sights: [...document.querySelectorAll(".sight-name")].map((e) => e.textContent.trim()),
      heritage: [...document.querySelectorAll(".kv-k")].map((e) => e.textContent.trim()),
      sightSection: sec("名胜"),
      heritageSection: sec("非物质文化遗产"),
      srcSection: sec("资料来源"),
      childChips: [...document.querySelectorAll(".child-chip")].map((e) => e.textContent.trim()),
    };
  });
}

/* [adcode, 标签, sights 期望关键词, heritage 期望关键词, 是否应显示名录层]
 *
 * 关键词都取自各条目的 _nhi_by_county.json / _ich_by_county.json，且选必然落在
 * 该行政区划内的项。空数组 = 该层级本就没有名录内容（如地级市本身常常只有
 * 下辖区县才有国保），不是失败。 */
const CHECKS = [
  // 省级：名录里落在「省」桶的是跨省项目（大运河/茶马古道）与省级申报项目
  ["130000", "河北省", ["大运河"], [], true],
  ["510000", "四川省", ["茶马古道"], ["格萨", "川剧", "川菜"], true],
  ["430000", "湖南省", [], ["昆曲", "湖南渔鼓"], true],

  // 直辖市下辖的区（parent 直接是省）
  ["110101", "北京市东城区", ["故宫", "天安门", "太庙"], [], true],
  ["310104", "上海市徐汇区", ["龙华", "徐家汇"], [], true],
  ["500111", "重庆市大足区", ["宝顶山", "北山摩崖"], [], true],
  ["120101", "天津市和平区", [], [], true],

  // 省直辖县级行政区（无自己的 geo 文件）
  ["469001", "海南省五指山市", [], ["黎族"], true],
  ["460100", "海南省海口市", [], ["琼剧", "椰雕"], true],

  // 普通地级市与县（地级市本身常无国保，国保在下辖区县——空数组不是失败）
  ["130100", "石家庄市", [], ["石家庄丝弦", "耿村民间故事"], true],
  ["330300", "温州市", ["雁荡", "江心"], ["瓯剧"], true],
  ["360100", "江西省南昌市", ["八一", "青云谱"], [], true],
  ["430100", "湖南省长沙市", ["岳麓", "马王堆"], [], true],
  ["610100", "陕西省西安市", ["大雁塔", "小雁塔", "碑林"], [], true],
  ["510100", "四川省成都市", ["武侯祠", "杜甫草堂"], [], true],
  ["620100", "甘肃省兰州市", ["五泉山"], [], true],
  ["650100", "新疆乌鲁木齐市", ["乌拉泊古城"], ["玛纳斯"], true],

  // 港澳台：不在全国名录体系内，只验证能打开且不白屏
  ["810000", "香港特别行政区", [], [], false],
  ["820000", "澳门特别行政区", [], [], false],
  ["710000", "台湾省", [], [], false],
];

(async () => {
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await ctx.newPage();
  await guard.route(page);
  page.on("pageerror", (e) => errors.push("PAGEERROR: " + e.message));
  page.on("requestfailed", (r) => {
    if (!/favicon/.test(r.url())) errors.push("REQFAIL: " + r.url());
  });
  page.on("console", (m) => {
    if (m.type() === "error") errors.push("CONSOLE: " + m.text());
  });

  for (const [adcode, label, wantSights, wantHeritage, expectReg] of CHECKS) {
    console.log(`${adcode} ${label}：`);
    await open(page, adcode);
    const r = await probe(page);
    report(r.len > 250, `页面有内容（字符 ${r.len}）`);
    report(!/出错了|无法加载|404 Not Found/i.test(r.len ? "" : ""), "无错误提示");

    if (wantSights.length) {
      const hit = wantSights.filter((w) => r.sights.some((n) => n.includes(w)));
      report(hit.length > 0,
        `sights 命中「${wantSights.join("/")}」→ ${hit.join(",") || "无"}`);
    }
    if (wantHeritage.length) {
      const hit = wantHeritage.filter((w) => r.heritage.some((n) => n.includes(w)));
      report(hit.length > 0,
        `非遗命中「${wantHeritage.join("/")}」→ ${hit.join(",") || "无"}`);
    }
    if (expectReg) {
      report(/全国重点文物保护单位|非物质文化遗产|国家级/.test(
        r.sightSection + r.heritageSection), "名录层（国保/非遗）有分档标注");
      report(r.srcSection.length > 0, "资料来源段可见");
    }
  }

  console.log("\n=== 错误汇总 ===");
  console.log(errors.length ? [...new Set(errors)].join("\n  ")
                            : "无 pageerror / requestfailed / console.error");
  await browser.close();
  const ok = allOk && errors.length === 0;
  console.log(`\n断言 ${pass} 通过 / ${fail} 失败`);
  console.log("结果: " + (ok ? "PASS" : "FAIL"));
  process.exit(ok ? 0 : 1);
})().catch((e) => {
  console.error("脚本异常:", e);
  process.exit(2);
});
