/* 本机 jsDelivr 不可达时，把两个 CDN 请求改由本地缓存响应。
 * 仅用于本地验证，不改仓库代码。用法：在测试脚本里 require 后调用。
 *
 * 缓存目录 tools/_cdn/ 在 .gitignore 里（不入库）。没有缓存的机器上
 * 必须放行到真实 CDN——abort 会让页面拿不到 d3，测试全线失败。 */
const fs = require("fs");
const path = require("path");
const DIR = process.env.CDN_CACHE || path.join(__dirname, "_cdn");
const MAP = {
  "d3@7/dist/d3.min.js": "d3.min.js",
  "topojson-client@3/dist/topojson-client.min.js": "topojson-client.min.js",
};
async function route(page) {
  await page.route("https://cdn.jsdelivr.net/**", async (route) => {
    const url = route.request().url();
    const hit = Object.entries(MAP).find(([k]) => url.includes(k));
    const p = hit && path.join(DIR, hit[1]);
    if (!p || !fs.existsSync(p)) return route.continue();
    await route.fulfill({
      status: 200,
      contentType: "application/javascript",
      body: fs.readFileSync(p, "utf8"),
    });
  });
}
module.exports = { route };
