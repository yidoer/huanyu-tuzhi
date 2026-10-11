/* app.js — 路由（hash）+ 应用装配 */

(() => {
  const mapEl = document.getElementById("map");
  const statusEl = document.getElementById("map-status");
  const breadcrumbEl = document.getElementById("breadcrumb");
  const panelEl = document.getElementById("panel");
  const fabEl = document.getElementById("panel-fab");
  const closePanelEl = document.getElementById("btn-close-panel");
  const scrimEl = document.getElementById("panel-scrim");

  // adcode → 父级，用于面包屑。世界为根。
  // 中国省级父级统一为 100000；河南各市父级 410000（由数据可推，但这里显式列出便于离线）。
  const PARENT = {
    "100000": "world",
    "410000": "100000",
  };

  let indexMap = new Map();   // adcode → 索引项
  let currentId = "world";
  let navigating = false;     // 翻页/推近期间抑制重复点击

  // ---------- 工具 ----------
  function showStatus(msg, isError) {
    statusEl.hidden = false;
    statusEl.className = "map-status" + (isError ? " error" : "");
    statusEl.textContent = msg;
  }
  function hideStatus() { statusEl.hidden = true; }

  // ---------- 条目浮窗 ----------
  function openPanel() {
    panelEl.classList.remove("closed");
    scrimEl.classList.add("show");
    fabEl.setAttribute("aria-expanded", "true");
  }
  function closePanel() {
    panelEl.classList.add("closed");
    scrimEl.classList.remove("show");
    fabEl.setAttribute("aria-expanded", "false");
  }
  function panelOpen() { return !panelEl.classList.contains("closed"); }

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
    const selfItem = indexMap.get(id);
    const isLeaf = id !== "world" && selfItem && selfItem.level === "county";
    if (!isLeaf) {
      try {
        raw = await Store.childGeo(id === "world" ? "world" : id);
      } catch (_) { raw = null; }
    }

    // 无下级边界（未收录，或本身是末端区县）：只显示条目，不报错
    if (!raw) {
      MapView.clear();
      const self = indexMap.has(id) ? await Store.place(id) : null;
      MapView.markActive(null);
      if (!self) showStatus(`「${nameOf(id)}」暂无边界数据，条目亦未建立。`, false);
      PlaceView.render(self, {
        adcode: id,
        fallbackName: nameOf(id),
        onNavigate: (ad) => { location.hash = "#/" + ad; },
      });
      if (self) openPanel(); else closePanel();
      return;
    }

    try {
      MapView.clear();
      const fc = Store.toFeatureCollection(raw);
      if (!fc || !fc.features.length) throw new Error("empty");

      const isWorld = (id === "world");

      // 世界图去掉南极洲（无条目、且投影后会拉成一条横带，破坏画面）
      if (isWorld) {
        fc.features = fc.features.filter(f => {
          const nm = (f.properties || {}).name || "";
          return !/Antarctica|Fr\. S\. Antarctic/i.test(nm);
        });
      }

      // 下级列表（用于侧栏「下辖区域」与检索）
      const children = fc.features.map(f => {
        const p = f.properties || {};
        const rawId = p.adcode != null ? String(p.adcode) : String(f.id);
        const adcode = isWorld ? (Store.worldIdToAdcode(rawId) || rawId) : rawId;
        return { adcode, name: p.name || adcode };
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
        onSelect: (rid, f) => onRegionClick(rid, isWorld, f),
      });

      // 浮窗：显示当前区域自身的条目（若有）
      const self = indexMap.has(id) ? await Store.place(id) : null;
      PlaceView.render(self, {
        adcode: id,
        fallbackName: nameOf(id),
        children,
        onNavigate: (ad) => { location.hash = "#/" + ad; },
      });
      // 仅当浮窗已经打开时才随导航刷新内容；默认保持关闭，地图不被遮挡
      if (panelOpen()) openPanel(); else closePanel();

    } catch (err) {
      showStatus(`无法加载该区域的边界数据（${id}）。\n${err.message}`, true);
      PlaceView.render(null, { adcode: id, fallbackName: nameOf(id), onNavigate: (ad) => { location.hash = "#/" + ad; } });
    }
  }

  /**
   * 点选一块板块：先把它平滑放大充满画面（「抽出来看」），
   * 随后若有下级边界则翻页下钻，否则在侧栏展开该地详细信息。
   */
  async function onRegionClick(rid, isWorld, feature) {
    if (navigating) return;

    // rid 已由 idOf 归一化：世界地图上返回的是 adcode（中国 100000、台湾 710000）。
    const targetId = rid;

    // 是否可下钻：仅对「已建条目、且为省/市/国家、且非末端」者下钻。
    // 同步判断，不发请求——避免点选国家/区县时产生 404。
    const it = indexMap.get(targetId);
    const drill = !!it && it.level !== "county" && !Store.isTerminal(targetId);
    if (feature && drill) {
      navigating = true;
      await MapView.flyToRegion(feature);
      navigating = false;
      location.hash = "#/" + targetId;
      return;
    }

    // 2) 末端区域（区县 / 无下级）：放大后「钉住」高亮，右侧展开详情
    if (feature) {
      navigating = true;
      await MapView.flyToRegion(feature, 520);
      navigating = false;
    }
    MapView.markActive(targetId);
    const p = indexMap.has(targetId) ? await Store.place(targetId) : null;
    PlaceView.render(p, {
      adcode: targetId,
      fallbackName: (indexMap.get(targetId) || {}).name || nameOf(targetId),
      onNavigate: (ad) => { location.hash = "#/" + ad; },
    });
    openPanel();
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

    // 条目浮窗：地图旁按钮开合，关闭按钮收起，Esc 亦可关闭
    fabEl.addEventListener("click", () => {
      if (panelOpen()) closePanel(); else openPanel();
    });
    closePanelEl.addEventListener("click", closePanel);
    scrimEl.addEventListener("click", closePanel);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && panelOpen()) closePanel();
    });

    window.addEventListener("hashchange", route);

    await route();
  }

  boot();
})();
