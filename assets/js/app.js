/* app.js — 路由（hash）+ 应用装配 */

(() => {
  const mapEl = document.getElementById("map");
  const statusEl = document.getElementById("map-status");
  const breadcrumbEl = document.getElementById("breadcrumb");
  const panelEl = document.getElementById("panel");

  // adcode → 父级，用于面包屑。世界为根。
  // 中国省级父级统一为 100000；河南各市父级 410000（由数据可推，但这里显式列出便于离线）。
  const PARENT = {
    "100000": "world",
    "410000": "100000",
  };

  let indexMap = new Map();   // adcode → 索引项
  let currentId = "world";
  let lastChildren = [];      // 当前视图的下级（用于侧栏导航）

  // ---------- 工具 ----------
  function showStatus(msg, isError) {
    statusEl.hidden = false;
    statusEl.className = "map-status" + (isError ? " error" : "");
    statusEl.textContent = msg;
  }
  function hideStatus() { statusEl.hidden = true; }

  function parentOf(id) {
    if (id === "world") return null;
    // 优先用条目自带的 parent（权威）：省直辖县级市（如济源 419001）不能用 adcode 规则推
    const it = indexMap.get(String(id));
    if (it && it.parent) return it.parent;
    if (PARENT[id]) return PARENT[id];
    // 兜底：中国 adcode 规则 410000→100000；410100→410000；410105→410100
    if (/^\d{6}$/.test(id)) {
      if (id.endsWith("0000")) return "100000";        // 省级
      if (id.endsWith("00")) return id.slice(0, 2) + "0000";  // 市级 → 省
      return id.slice(0, 4) + "00";                    // 区县 → 市
    }
    return "world";
  }

  function nameOf(id) {
    if (id === "world") return "世界";
    const it = indexMap.get(id);
    return it ? it.name : id;
  }

  // ---------- 面包屑 ----------
  function renderBreadcrumb(id) {
    const chain = [];
    let cur = id;
    let guard = 0;
    while (cur && guard++ < 10) {
      chain.unshift(cur);
      if (cur === "world") break;
      cur = parentOf(cur);
    }
    breadcrumbEl.innerHTML = chain.map((c, i) => {
      const label = nameOf(c);
      const isLast = i === chain.length - 1;
      const link = isLast
        ? `<span class="cur">${label}</span>`
        : `<a href="#/${c === "world" ? "" : c}">${label}</a>`;
      return link + (isLast ? "" : `<span class="sep">›</span>`);
    }).join("");
  }

  // ---------- 主渲染 ----------
  async function render(id) {
    currentId = id;
    hideStatus();
    renderBreadcrumb(id);

    let raw = null;
    try {
      raw = await Store.childGeo(id === "world" ? "world" : id);
    } catch (_) { raw = null; }

    // 无下级边界（未收录，或本身是末端区县）：只显示条目，不报错
    if (!raw) {
      MapView.clear();
      const self = indexMap.has(id) ? await Store.place(id) : null;
      if (!self) showStatus(`「${nameOf(id)}」暂无边界数据，条目亦未建立。`, false);
      PlaceView.render(self, {
        adcode: id,
        fallbackName: nameOf(id),
        onNavigate: (ad) => { location.hash = "#/" + ad; },
      });
      return;
    }

    try {
      MapView.clear();
      const fc = Store.toFeatureCollection(raw);
      if (!fc || !fc.features.length) throw new Error("empty");

      const isWorld = (id === "world");

      // 收集下级列表（用于侧栏），并判断哪些有 geo/条目
      lastChildren = fc.features.map(f => {
        const p = f.properties || {};
        const rawId = p.adcode != null ? String(p.adcode) : String(f.id);
        const adcode = isWorld ? (Store.worldIdToAdcode(rawId) || rawId) : rawId;
        return { adcode, name: p.name || adcode, hasGeo: isWorld ? !!Store.worldIdToAdcode(rawId) : null };
      });

      MapView.render(mapEl, {
        key: id,
        fc,
        level: isWorld ? "world" : "province",
        idOf: f => {
          const p = f.properties || {};
          const rawId = p.adcode != null ? String(p.adcode) : String(f.id);
          return isWorld ? (Store.worldIdToAdcode(rawId) || rawId) : rawId;
        },
        labelOf: f => (f.properties || {}).name || "",
        activeId: null,
        hasEntryOf: (rid) => indexMap.has(rid) || (isWorld && !!Store.worldIdToAdcode(rid)),
        onSelect: (rid, f) => onRegionClick(rid, isWorld),
      });

      // 侧栏：显示当前区域自身的条目（若有）
      const self = indexMap.has(id) ? await Store.place(id) : null;
      PlaceView.render(self, {
        adcode: id,
        fallbackName: nameOf(id),
        children: lastChildren,
        onNavigate: (ad) => { location.hash = "#/" + ad; },
      });

    } catch (err) {
      showStatus(`无法加载该区域的边界数据（${id}）。\n${err.message}`, true);
      PlaceView.render(null, { adcode: id, fallbackName: nameOf(id), onNavigate: (ad) => { location.hash = "#/" + ad; } });
    }
  }

  async function onRegionClick(rid, isWorld) {
    if (isWorld) {
      // 世界地图：只有映射到中国的国家可下钻；其余提示暂无条目
      if (Store.worldIdToAdcode(rid)) {
        location.hash = "#/" + Store.worldIdToAdcode(rid);
      } else {
        const it = indexMap.get(rid);
        PlaceView.render(it ? await Store.place(rid) : null, {
          adcode: rid, fallbackName: (indexMap.get(rid) || {}).name || rid,
          onNavigate: (ad) => { location.hash = "#/" + ad; },
        });
      }
      return;
    }
    // 中国行政区：若有下级 geo 则下钻，否则在侧栏显示条目
    const child = await Store.childGeo(rid);
    if (child) {
      location.hash = "#/" + rid;
    } else {
      const p = await Store.place(rid);
      PlaceView.render(p, {
        adcode: rid, fallbackName: nameOf(rid),
        onNavigate: (ad) => { location.hash = "#/" + ad; },
      });
    }
  }

  // ---------- 路由 ----------
  function parseHash() {
    const h = location.hash.replace(/^#\/?/, "").trim();
    return h === "" ? "world" : h;
  }

  async function route() {
    const id = parseHash();
    await render(id);
  }

  // ---------- 启动 ----------
  async function boot() {
    const idx = await Store.getIndex();
    (idx.places || []).forEach(p => indexMap.set(String(p.adcode), p));
    document.getElementById("footer-stat").textContent =
      `已收录 ${indexMap.size} 个条目`;

    document.getElementById("btn-reset").addEventListener("click", () => { location.hash = "#/"; });
    document.getElementById("btn-toggle-panel").addEventListener("click", () => {
      panelEl.classList.toggle("collapsed");
    });
    window.addEventListener("hashchange", route);

    await route();
  }

  boot();
})();
