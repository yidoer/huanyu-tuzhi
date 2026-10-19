/* check_external.cjs — 站外请求闸门（浏览器检查共用）
 *
 * 这个位置从前叫 route_cdn.cjs，做的是另一件事：index.html 那时从 jsDelivr
 * 引 d3 与 topojson-client，本机不可达（ERR_CONNECTION_RESET）时整站瘫在
 * 「d3 is not defined」上，于是把两个 CDN 请求改由 tools/_cdn/ 的本地副本顶上。
 *
 * 两个库现在随仓库分发（assets/vendor/，见 index.html 里的说明），垫片没有
 * 存在的理由了。位置留着，改成一道闸门：**任何站外请求一律 abort**。
 *
 * 为什么 abort 而不是静默放行：abort 会触发 requestfailed，而调用本模块的
 * 检查脚本都在断言「无失败请求」（check_terrain / check_25p_render /
 * check_city3d）。于是「有人又往页面里贴了一个 <script src="https://…">」
 * 会在 CI 上立刻炸出来，而不是等到某台断网的机器上变成一页空白。
 * 这正是本站「运行时零第三方依赖」那条规矩的机器化表达。
 *
 * 用法：在 page.goto 之前 await guard.route(page)。返回 Promise，必须 await。
 */
const LOCAL = /^(https?:\/\/(127\.0\.0\.1|\[::1\]|localhost)(:\d+)?\/|data:|blob:|about:|file:)/i;

async function route(page) {
  // 只挂站外那部分，本机请求不进拦截器：本站一张地图要发上百个请求
  // （边界、地势、条目），全量拦截会明显拖慢检查。
  await page.route(/^https?:\/\/(?!127\.0\.0\.1|\[::1\]|localhost)/i, (r) => {
    r.abort("blockedbyclient");
  });
  // 兜底：万一有请求没被上面的模式覆盖到（比如协议相对 URL 解析出的其它主机）
  page.on("request", (req) => {
    if (LOCAL.test(req.url())) return;
    console.error("  ✗ 站外请求：" + req.url());
  });
}

module.exports = { route };
