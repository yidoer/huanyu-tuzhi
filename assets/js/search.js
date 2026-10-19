/* search.js — 站内检索浮层（命令面板）
 *
 * 为什么是浮层而不是页面：检索是**在图上找地方**的一个动作，不是一次跳转。
 * 结果点下去应当把地图带到那个地方并高亮它，而不是把地图换成一个列表页。
 * 所以浮层刻意不复用 #panel：openPanel() 会把 #map 置为 inert（见 app.js），
 * 那样结果点下去之后地图就成了死的。浮层挂在 body 上，与地图互不干扰。
 *
 * 两层索引，先快后全：
 *   第一层 data/index.json —— 开机就在内存里，打开检索框立刻能按**地点名**出结果；
 *   第二层 data/search.json —— 约 5 MB，首次打开检索框才开始取，到位后并入
 *   别名、拼音、2.9 万个实体（名胜/名人/非遗/饮食）与简介正文。
 * 这样「输入即有事发生」不依赖大文件，而大文件也不压在首屏上。
 *
 * 拼音只作补充：多音字取默认读音（见 tools/build_search.py），所以排序里
 * 中文原名命中一律压过拼音命中——拼音是为了接住「打不出汉字」的场景。
 */
const SearchView = (() => {
  const GROUP_ORDER = ["place", "sight", "person", "heritage", "food", "prose"];
  const GROUP_LABEL = {
    place: "地点", sight: "名胜", person: "名人",
    heritage: "非遗", food: "饮食", prose: "简介",
  };
  const PER_GROUP = 6;
  const TOTAL = 40;

  // 归一化：小写、去掉空白与常见标点。中文侧让「郑州 商城」也能命中
  // 「郑州商城遗址」，拼音侧让「zheng zhou」「zheng-zhou」都能命中 zhengzhou。
  const STRIP = /[\s　·・.,;:!?'"()（）［］【】《》〈〉\-—_/\\]/g;
  const norm = (s) => String(s || "").toLowerCase().replace(STRIP, "");

  let root = null, input = null, listEl = null, footEl = null, trigger = null;
  let indexMap = null;            // adcode -> 索引条目（name/level/parent），由 app.js 传入
  let navigate = null, goHome = null;

  let data = null;                // data/search.json
  // 归一化后的名字/别称。只在索引到位时算一次：每次按键对 3 万个实体
  // 各做一遍正则替换，本机要 30–60 ms，低端手机上会到 150 ms 以上，
  // 输入框会明显掉帧。这些数组与 data 一一对应，不额外持有原数据。
  let placesN = null, itemsN = null;
  let loadState = "idle";         // idle | loading | ready | failed
  let isOpen = false;
  let fromRoute = false;          // 本次是被深链 #/search?q= 打开的
  let hits = [];
  let activeIdx = -1;
  let lastQuery = null;

  // ---------- 匹配 ----------

  /**
   * 候选打分。分值区间刻意分开，好让「中文原名」永远排在「拼音」前面：
   * 多音字读错时，拼音命中会带来假阳性，不能让它盖过真正的名字命中。
   *
   * 入参已经是归一化过的小写串（见 prepare），所以这里不再做任何字符串清洗。
   */
  function scorePre(n, a, py, pys, q) {
    if (!n) return 0;
    if (n === q) return 1000;
    if (n.startsWith(q)) return 900 - Math.min(n.length, 60);
    if (n.includes(q)) return 800 - Math.min(n.length, 60);
    if (a && a.includes(q)) return 700;
    if (py && py.startsWith(q)) return 500;
    if (pys && pys.startsWith(q)) return 450;
    if (py && py.includes(q)) return 300;
    return 0;
  }

  /** 把索引里要参与匹配的字段归一化一次，之后每次按键直接比对。 */
  function prepare(d) {
    placesN = (d.places || []).map((r) => [r[0], r[1], r[2] || "", r[3] || "", r[4] || "",
                                            norm(r[1]), norm(r[2])]);
    itemsN = (d.items || []).map((r) => [r[0], r[1], r[2] || "", r[3] || "", r[4] || "",
                                          norm(r[2])]);
  }

  function matchPlacesN(q) {
    const out = [];
    for (const r of placesN) {
      const s = scorePre(r[5], r[6], r[3], r[4], q);
      if (s) out.push({ adcode: r[0], kind: "place", name: r[1], alias: r[2], score: s });
    }
    return out;
  }

  function matchItemsN(q) {
    const out = [];
    for (const r of itemsN) {
      const s = scorePre(r[5], "", r[3], r[4], q);
      if (s) out.push({ adcode: r[0], kind: r[1], name: r[2], alias: "", score: s });
    }
    return out;
  }

  function matchIndexPlaces(q) {
    const out = [];
    for (const [ad, p] of indexMap) {
      const s = scorePre(norm(p.name), "", "", "", q);
      if (s) out.push({ adcode: ad, kind: "place", name: p.name, alias: "", score: s });
    }
    return out;
  }

  function matchProse(rows, q) {
    const out = [];
    for (const r of rows) {
      const i = r[1].toLowerCase().indexOf(q);
      if (i >= 0) out.push({ adcode: r[0], kind: "prose", name: "", at: i, len: q.length,
                             text: r[1], score: 100 });
    }
    return out;
  }

  /** 祖先链（不含自身），最多两级：结果行上要能一眼看出「这是哪儿的」。 */
  function contextOf(ad) {
    const parts = [];
    let cur = indexMap.get(String(ad));
    for (let i = 0; i < 3 && cur && cur.parent; i++) {
      const p = indexMap.get(String(cur.parent));
      if (!p) break;
      parts.unshift(p.name);
      cur = p;
    }
    return parts.slice(-2).join(" · ");
  }

  function groupAndCap(all) {
    all.sort((a, b) => b.score - a.score
      || (a.name || "").length - (b.name || "").length
      || (a.name || "").localeCompare(b.name || ""));
    const byGroup = new Map();
    const out = [];
    for (const h of all) {
      const n = (byGroup.get(h.kind) || 0);
      if (n >= PER_GROUP) continue;
      byGroup.set(h.kind, n + 1);
      out.push(h);
      if (out.length >= TOTAL) break;   // 已按分数排好序，截断即取最高分的那批
    }
    // 截断之后再按分组顺序排列：分组是给人读的，分组内部保持分数序
    out.sort((a, b) => GROUP_ORDER.indexOf(a.kind) - GROUP_ORDER.indexOf(b.kind));
    return out;
  }

  function search(q) {
    const raw = q.trim();
    if (!raw) return [];
    const nq = norm(raw);
    if (!nq) return [];
    let all;
    if (data) {
      all = matchPlacesN(nq)
        .concat(matchItemsN(nq))
        .concat(matchProse(data.prose || [], nq));
    } else {
      all = matchIndexPlaces(nq);
    }
    return groupAndCap(all);
  }

  // ---------- 索引加载 ----------

  function ensureIndex() {
    if (loadState !== "idle") return;
    loadState = "loading";
    Store.searchIndex().then((d) => {
      // 「拿到了但里面是空的」与「没拿到」必须分开处理。store 把 404 归一成
      // 空表，若照单全收，data 就成了真值而一张结果都出不来——连开机就在
      // 内存里的地点名也一起丢了。空表等同于不可用：退回第一层，并说清楚。
      if (d && (d.places || []).length) {
        data = d;
        prepare(d);
        loadState = "ready";
        if (footEl) delete footEl.dataset.warn;
      } else if (d) {
        loadState = "empty";       // 404 是确定答案，不再重试
        if (footEl) footEl.dataset.warn = "1";
      } else {
        // 5xx / 断网：不写负缓存（见 store.js），下次输入再试
        loadState = "idle";
        if (footEl) footEl.dataset.warn = "1";
      }
      if (isOpen) refresh(lastQuery || "");
    });
  }

  // ---------- 渲染 ----------

  function highlightInto(el, text, q) {
    // 只用 createElement/textContent 构造，绝不拼 HTML——条目名来自 data/places/，
    // 是仓库内容而不是用户输入，但「内容进 DOM 一律走文本节点」是本站的规矩，
    // 免得哪天有人的名字里带一个 < 就把整行吃掉。
    const i = q ? text.toLowerCase().indexOf(q) : -1;
    if (i < 0) { el.textContent = text; return; }
    el.appendChild(document.createTextNode(text.slice(0, i)));
    const m = document.createElement("mark");
    m.textContent = text.slice(i, i + q.length);
    el.appendChild(m);
    el.appendChild(document.createTextNode(text.slice(i + q.length)));
  }

  function snippetOf(h, q) {
    const t = h.text;
    const start = Math.max(0, h.at - 12);
    return (start > 0 ? "…" : "") + t.slice(start, h.at + h.len + 26) + "…";
  }

  function renderList(q) {
    listEl.textContent = "";
    if (!isOpen) return;
    const nq = norm(q);

    if (!q.trim()) {
      listEl.appendChild(emptyRow("输入地名、名胜、名人或饮食。拼音亦可：zhengzhou、zz。"));
      renderFoot(0);
      return;
    }
    if (!hits.length) {
      listEl.appendChild(emptyRow(`没有匹配「${q.trim()}」的条目。`));
      renderFoot(0);
      return;
    }

    let curGroup = null;
    hits.forEach((h, i) => {
      if (h.kind !== curGroup) {
        curGroup = h.kind;
        const head = document.createElement("div");
        head.className = "search-group";
        head.setAttribute("role", "presentation");
        head.textContent = GROUP_LABEL[h.kind] || h.kind;
        listEl.appendChild(head);
      }
      const row = document.createElement("div");
      row.className = "search-row";
      row.id = "search-opt-" + i;
      row.setAttribute("role", "option");
      row.setAttribute("aria-selected", i === activeIdx ? "true" : "false");
      if (i === activeIdx) row.classList.add("is-active");

      const main = document.createElement("div");
      main.className = "search-main";
      if (h.kind === "prose") {
        highlightInto(main, snippetOf(h, nq), "");
        const who = document.createElement("span");
        who.className = "search-kind";
        who.textContent = nameOfAd(h.adcode);
        main.appendChild(who);
      } else {
        highlightInto(main, h.name, q.trim());
        if (h.alias) {
          const al = document.createElement("span");
          al.className = "search-alias";
          al.textContent = h.alias;
          main.appendChild(al);
        }
      }
      const ctx = document.createElement("div");
      ctx.className = "search-ctx";
      ctx.textContent = h.kind === "prose"
        ? "简介命中"
        : (contextOf(h.adcode) || (h.kind === "place" ? "" : nameOfAd(h.adcode)));
      row.appendChild(main);
      row.appendChild(ctx);
      row.addEventListener("mousedown", (e) => { e.preventDefault(); choose(i); });
      row.addEventListener("mousemove", () => setActive(i));
      listEl.appendChild(row);
    });
    renderFoot(hits.length);
  }

  function nameOfAd(ad) {
    const p = indexMap.get(String(ad));
    return p ? p.name : String(ad);
  }

  function emptyRow(text) {
    const d = document.createElement("div");
    d.className = "search-empty";
    d.textContent = text;
    return d;
  }

  function renderFoot(n) {
    if (!footEl) return;
    if (footEl.dataset.warn === "1") {
      footEl.textContent = "检索索引未载入，当前只按地点名匹配。";
      return;
    }
    if (loadState === "loading") {
      footEl.textContent = n ? `${n} 条 · 正在载入完整索引…` : "正在载入检索索引…";
      return;
    }
    footEl.textContent = n ? `${n} 条结果 · ↑↓ 选择 · Enter 打开 · Esc 关闭`
                           : "↑↓ 选择 · Enter 打开 · Esc 关闭";
  }

  function setActive(i) {
    if (i === activeIdx) return;
    const prev = listEl.querySelector(".search-row.is-active");
    if (prev) { prev.classList.remove("is-active"); prev.setAttribute("aria-selected", "false"); }
    activeIdx = i;
    if (i < 0) { input.removeAttribute("aria-activedescendant"); return; }
    const el = listEl.querySelector("#search-opt-" + i);
    if (!el) return;
    el.classList.add("is-active");
    el.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", el.id);
    el.scrollIntoView({ block: "nearest" });
  }

  function refresh(q) {
    lastQuery = q;
    hits = search(q);
    activeIdx = hits.length ? 0 : -1;
    renderList(q);
    if (activeIdx >= 0) {
      const el = listEl.querySelector("#search-opt-0");
      if (el) { el.classList.add("is-active"); el.setAttribute("aria-selected", "true");
                input.setAttribute("aria-activedescendant", el.id); }
    } else {
      input.removeAttribute("aria-activedescendant");
    }
  }

  // ---------- 开合 ----------

  function open(opts) {
    const o = opts || {};
    if (!root) return;      // init 时没找到 DOM（页面被改坏）——宁可不做事，也别抛
    if (isOpen) {
      if (typeof o.query === "string" && o.query !== input.value) {
        input.value = o.query;
        refresh(o.query);
      }
      input.focus();
      input.select();
      return;
    }
    isOpen = true;
    fromRoute = !!o.fromRoute;
    root.hidden = false;
    requestAnimationFrame(() => root.classList.add("is-open"));
    if (trigger) trigger.setAttribute("aria-expanded", "true");
    input.value = o.query || "";
    ensureIndex();
    refresh(input.value);
    input.focus();
  }

  /** 由 app.js 的路由调用：只有「输入框里不是这个查询」时才覆盖，
   * 免得用户正在打字时被一次 hashchange 把内容顶掉。 */
  function openFromRoute(q) {
    open({ query: q || "", fromRoute: true });
  }

  function close(opts) {
    const o = opts || {};
    if (!isOpen) return;
    isOpen = false;
    root.classList.remove("is-open");
    // 等淡出结束再 hidden，否则会「啪」地消失
    setTimeout(() => { if (!isOpen) root.hidden = true; }, 140);
    if (trigger) trigger.setAttribute("aria-expanded", "false");
    if (o.restoreFocus && trigger) trigger.focus();

    if (fromRoute) {
      fromRoute = false;
      // 深链进来时画布是空的，必须真的画一次世界图。用 goHome 而不是直接改
      // hash：改 hash 会往历史里塞一条记录，于是「关掉浮层」也能被后退键撤销。
      if (goHome) goHome();
    }
  }

  function choose(i) {
    const h = hits[i];
    if (!h) return;
    fromRoute = false;      // 已经离开深链那条路由，关闭时不该再退回世界图
    close({ restoreFocus: false });
    if (navigate) navigate(h.adcode);
  }

  function move(delta) {
    if (!hits.length) return;
    let i = activeIdx + delta;
    if (i < 0) i = hits.length - 1;
    if (i >= hits.length) i = 0;
    setActive(i);
  }

  // ---------- 初始化 ----------

  function init(opts) {
    const o = opts || {};
    indexMap = o.places;
    navigate = o.navigate;
    goHome = o.goHome;

    root = document.getElementById("search-palette");
    input = document.getElementById("search-input");
    listEl = document.getElementById("search-list");
    footEl = document.getElementById("search-foot");
    trigger = document.getElementById("btn-search");
    if (!root || !input || !listEl || !trigger) return;

    trigger.setAttribute("aria-expanded", "false");
    trigger.addEventListener("click", () => { if (isOpen) close(); else open(); });

    input.addEventListener("input", () => refresh(input.value));
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "Enter") { e.preventDefault(); choose(activeIdx); }
      else if (e.key === "Home") { e.preventDefault(); setActive(0); }
      else if (e.key === "End") { e.preventDefault(); setActive(hits.length - 1); }
    });

    // 点浮层外的暗色区域关闭。用 mousedown 而不是 click：拖拽选词松手时
    // 不该被当成「点了外面」。
    root.addEventListener("mousedown", (e) => { if (e.target === root) close(); });

    // 全局快捷键。'/' 只在非输入状态下生效——否则在任何输入框里打斜杠
    // 都会被这个浮层抢走（本站有日期、时刻、地名等多个输入点）。
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (isOpen) close({ restoreFocus: true }); else open();
        return;
      }
      if (e.key === "/" && !isOpen && !isTyping()) {
        e.preventDefault();
        open();
      }
    });

    // Esc 关闭，用**捕获阶段**注册：app.js 里也有一句 Esc 处理（关闭条目浮窗），
    // 两个同挂在 document 上的监听谁先跑，取决于 boot() 里的注册顺序——那是一处
    // 一改就静默失效的隐式依赖。捕获阶段的监听一定先于冒泡阶段的执行，于是
    // 「Esc 只关最上面那一层」不再依赖顺序：这里 stopPropagation 之后，
    // app.js 那句就不会再顺手把底下的条目浮窗也关掉。
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape" || !isOpen) return;
      e.preventDefault();
      e.stopPropagation();
      close({ restoreFocus: true });
    }, true);
  }

  function isTyping() {
    const el = document.activeElement;
    if (!el) return false;
    const tag = el.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el.isContentEditable;
  }

  return { init, open, openFromRoute, close, isOpen: () => isOpen };
})();
