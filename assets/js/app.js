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

  /** 球体/平面按钮只在世界图上出现，文案显示「将切换到」的视图。 */
  function updateViewBtn(isWorld) {
    const btn = document.getElementById("btn-globe");
    if (btn) {
      btn.hidden = !isWorld;
      btn.textContent = dl.globe ? "平面" : "球体";
      btn.title = dl.globe ? "切换为平面世界地图" : "切换为球体地球（可拖动旋转）";
    }
    // 「回到世界」在世界图上是一个空操作，不摆在那里占位置
    const reset = document.getElementById("btn-reset");
    if (reset) reset.hidden = isWorld;
    const hint = document.getElementById("map-hint");
    if (hint) {
      // 球面上拖才旋转（球外空白处不响应，见 map.js 的 dragStart），
      // 提示要与实际手感一致
      hint.textContent = (isWorld && dl.globe)
        ? "拖动球面旋转 · 滚轮缩放 · 点击下钻"
        : "点击区域下钻 · 滚轮缩放 · 拖拽平移";
      flashHint(hint);
    }
  }

  /* 操作提示只在切换视图后亮一会儿：它是给新读者的，不是常驻界面。
   * 8 秒后压到很淡（仍可悬停看），鼠标移上去立刻恢复。 */
  const HINT_MS = 8000;
  let hintTimer = null;
  function flashHint(hint) {
    hint.classList.remove("is-faded");
    if (hintTimer) clearTimeout(hintTimer);
    hintTimer = setTimeout(() => {
      hintTimer = null;
      hint.classList.add("is-faded");
    }, HINT_MS);
  }

  // ---------- 昼夜控制 ----------
  // 时间一律按北京时间（UTC+8）理解与显示，与设备时区无关。
  const dl = {
    date: null,          // 北京时间当日 00:00 对应的时刻（Date, UTC 基准）
    y: 0, mo: 0, d: 0,   // 北京时间的年月日（单独存，勿从 date 反推：
                         // date 落在 UTC 的前一天，反推会差一天）
    minutes: 0,          // 当日 0:00 起的分钟数
    strength: 0.55,      // 夜色浓度
    globe: true,         // 世界图是否用球体
    expanded: false,     // 昼夜面板是否展开（默认收起）
    playing: false,
    raf: null,
    last: 0,
    bar: null,           // 控制条元素
  };
  // 几个代表性城市，用来直观展示「同一时刻，天各一方」
  const DL_CITIES = [
    { name: "北京", lat: 39.9, lon: 116.4 },
    { name: "伦敦", lat: 51.5, lon: -0.13 },
    { name: "纽约", lat: 40.7, lon: -74.0 },
    { name: "悉尼", lat: -33.9, lon: 151.2 },
  ];

  /** 北京时间（date + minutes）→ 真实时刻（Date, UTC 基准）。 */
  function dlInstant() {
    return new Date(dl.date.getTime() + dl.minutes * 60000);
  }

  function pad2(n) { return String(n).padStart(2, "0"); }

  /** 把「北京时间的年月日」构造为 UTC 午夜 - 8 小时的偏移基准。 */
  function dlBeijingMidnight(y, m, d) {
    // 北京 00:00 = UTC 前一日 16:00
    return new Date(Date.UTC(y, m, d) - 8 * 3600000);
  }

  function dlSetDate(y, m, d) {
    dl.y = y; dl.mo = m; dl.d = d;
    dl.date = dlBeijingMidnight(y, m, d);
  }

  /** 重绘昼夜图层 + 读数。仅球体视图显示光罩；面板收起时不画，画面保持干净。 */
  function dlDraw() {
    const host = MapView.daylightHost(() => dlDraw());
    const t = dlInstant();
    const on = !!dl.expanded && currentId === "world" && MapView.isGlobe();
    if (host && host.parent && on) {
      Daylight.render({
        parent: host.parent, path: host.path,
        time: t, strength: dl.strength, show: true,
      });
    } else {
      Daylight.clear();
    }
    dlReadout(t);
  }

  function dlReadout(t) {
    const out = document.getElementById("dl-readout");
    if (!out) return;
    const s = Sun.subsolar(t);
    const clock = `${pad2(Math.floor(dl.minutes / 60))}:${pad2(dl.minutes % 60)}`;
    const ns = s.dec >= 0 ? "N" : "S";
    const ew = s.lon >= 0 ? "E" : "W";
    const cities = DL_CITIES.map(c =>
      `${c.name}<b>${Sun.isDay(c.lat, c.lon, t) ? "昼" : "夜"}</b>`).join(" · ");
    out.innerHTML =
      `北京时间 <b>${dl.y}-${pad2(dl.mo + 1)}-${pad2(dl.d)} ${clock}</b>` +
      ` ｜ 直射点 <b>${Math.abs(s.dec).toFixed(1)}°${ns} ${Math.abs(s.lon).toFixed(1)}°${ew}</b>` +
      ` ｜ ${cities}`;
  }

  function dlShowBar(show) {
    const dock = dl.dock || (dl.dock = document.getElementById("dl-dock"));
    if (!dock) return;
    dock.hidden = !show;
    // 离开球体视图时顺手收起面板，回来时保持「收起」这一克制状态
    if (!show) dlExpand(false);
  }

  /* 面板闲置自动收起：展开后 12 秒内没有操作就收回左下角那枚按钮。
   * 只认面板上的操作（指针、滚轮、键盘、改控件）；地图上的拖动不算——
   * 读者转地球时面板本就在旁边，没必要因此常亮。
   * 播放中不收起：按下播放就是要看昼夜推进，收掉面板等于把动画打断。
   * 停止播放后重新计时。 */
  const DL_IDLE_MS = 12000;
  let dlIdleTimer = null;
  let dlIdleSeen = 0;         // 最近一次活动的时刻，避免 pointermove 每帧重建定时器

  function dlClearIdle() {
    if (dlIdleTimer) { clearTimeout(dlIdleTimer); dlIdleTimer = null; }
  }

  function dlNoteActivity() {
    if (!dl.expanded) { dlClearIdle(); return; }
    if (dl.playing) { dlClearIdle(); return; }   // 播放中不收起，也不必计时
    const now = Date.now();
    // 指针移动以约 0.9 秒为粒度重置：连续移动时没必要每帧 clearTimeout。
    // 注意不能在提前返回的分支里更新 dlIdleSeen，否则每帧都刷新它，
    // 计时器再也不会被重建，面板仍会在第一次移动后 12 秒被收走。
    if (dlIdleTimer && now - dlIdleSeen < 900) return;
    dlIdleSeen = now;
    dlClearIdle();
    dlIdleTimer = setTimeout(function () {
      dlIdleTimer = null;
      if (!dl.expanded || dl.playing) return;
      dlExpand(false);
    }, DL_IDLE_MS);
  }

  /** 展开 / 收起昼夜面板（收起时只留左下角一枚小按钮）。 */
  function dlExpand(on) {
    const bar = dl.bar || (dl.bar = document.getElementById("daylight-bar"));
    const btn = document.getElementById("dl-toggle");
    if (!bar) return;
    bar.hidden = !on;
    dl.expanded = on;
    if (btn) btn.setAttribute("aria-expanded", on ? "true" : "false");
    if (!on) dlPlay(false);          // 收起即停，别在背后空转
    dlDraw();
    dlNoteActivity();
  }

  function dlSyncInputs() {
    const dateEl = document.getElementById("dl-date");
    const timeEl = document.getElementById("dl-time");
    const clockEl = document.getElementById("dl-clock");
    if (dateEl) dateEl.value = `${dl.y}-${pad2(dl.mo + 1)}-${pad2(dl.d)}`;
    if (timeEl) timeEl.value = String(dl.minutes);
    if (clockEl) clockEl.textContent = `${pad2(Math.floor(dl.minutes / 60))}:${pad2(dl.minutes % 60)}`;
  }

  /** 播放：按真实时间推进。1 秒 ≈ 12 分钟，一天约 2 分钟走完。 */
  const DL_MIN_PER_SEC = 12;

  function dlTick(ts) {
    if (!dl.playing) return;
    if (!dl.last) dl.last = ts;
    const dt = Math.min((ts - dl.last) / 1000, 0.25);   // 掉帧时不过冲
    dl.last = ts;
    let m = dl.minutes + dt * DL_MIN_PER_SEC;
    while (m >= 1440) {                                  // 跨日则进位
      m -= 1440;
      const nx = new Date(Date.UTC(dl.y, dl.mo, dl.d) + 86400000);
      dlSetDate(nx.getUTCFullYear(), nx.getUTCMonth(), nx.getUTCDate());
    }
    dl.minutes = m;
    dlSyncInputs();
    dlDraw();
    dl.raf = requestAnimationFrame(dlTick);
  }

  function dlPlay(on) {
    dl.playing = on;
    const btn = document.getElementById("dl-play");
    if (btn) {
      btn.querySelector(".dl-ico-play").hidden = on;
      btn.querySelector(".dl-ico-pause").hidden = !on;
      btn.setAttribute("aria-label", on ? "暂停" : "播放");
    }
    if (dl.raf) { cancelAnimationFrame(dl.raf); dl.raf = null; }
    dl.last = 0;
    if (on) dl.raf = requestAnimationFrame(dlTick);
    // 播放期间不收起面板；停播后重新开始计闲置时间
    dlNoteActivity();
  }

  function dlInit() {
    const now = new Date();
    // 以北京时间为准取「今天」，与设备时区无关
    const bj = new Date(now.getTime() + 8 * 3600000);
    dlSetDate(bj.getUTCFullYear(), bj.getUTCMonth(), bj.getUTCDate());
    dl.minutes = bj.getUTCHours() * 60 + bj.getUTCMinutes();

    const dateEl = document.getElementById("dl-date");
    const timeEl = document.getElementById("dl-time");
    const strEl = document.getElementById("dl-strength");
    const termEl = document.getElementById("dl-term");
    const playEl = document.getElementById("dl-play");

    // 日期范围：去年 1 月 1 日 – 明年 12 月 31 日
    const y = dl.date.getUTCFullYear();
    if (dateEl) {
      dateEl.min = `${y - 1}-01-01`;
      dateEl.max = `${y + 1}-12-31`;
    }
    // 二十四节气下拉（按当年排）
    if (termEl) {
      const terms = Sun.termDates(y);
      termEl.innerHTML = `<option value="">节气…</option>` +
        terms.map((x, i) => {
          const bjt = new Date(x.date.getTime() + 8 * 3600000);
          return `<option value="${i}">${x.name} ${pad2(bjt.getUTCMonth() + 1)}/${pad2(bjt.getUTCDate())}</option>`;
        }).join("");
    }
    dl.terms = Sun.termDates(y);

    if (dateEl) dateEl.addEventListener("change", () => {
      const [yy, mm, dd] = dateEl.value.split("-").map(Number);
      if (!yy) return;
      dlSetDate(yy, mm - 1, dd);
      dlDraw();
    });
    if (timeEl) timeEl.addEventListener("input", () => {
      dl.minutes = Number(timeEl.value);
      dlSyncInputs();
      dlDraw();
    });
    if (strEl) strEl.addEventListener("input", () => {
      dl.strength = Number(strEl.value) / 100;
      dlDraw();
    });
    if (playEl) playEl.addEventListener("click", () => dlPlay(!dl.playing));
    const toggleEl = document.getElementById("dl-toggle");
    const closeEl = document.getElementById("dl-close");
    if (toggleEl) toggleEl.addEventListener("click", () => dlExpand(!dl.expanded));
    if (closeEl) closeEl.addEventListener("click", () => dlExpand(false));

    if (termEl) termEl.addEventListener("change", () => {
      const i = Number(termEl.value);
      if (termEl.value === "" || Number.isNaN(i) || !dl.terms[i]) return;
      const bjt = new Date(dl.terms[i].date.getTime() + 8 * 3600000);
      dlSetDate(bjt.getUTCFullYear(), bjt.getUTCMonth(), bjt.getUTCDate());
      dl.minutes = bjt.getUTCHours() * 60 + bjt.getUTCMinutes();
      dlSyncInputs();
      dlDraw();
    });

    document.querySelectorAll(".dl-chip").forEach(chip => {
      chip.addEventListener("click", () => {
        document.querySelectorAll(".dl-chip").forEach(c => c.classList.remove("on"));
        chip.classList.add("on");
        dlPreset(chip.dataset.preset);
      });
    });

    // 面板上的任何操作都推迟自动收起；指针移入也让计时归零，
    // 免得手停在面板上思考时它突然消失。
    const barEl = dl.bar || (dl.bar = document.getElementById("daylight-bar"));
    if (barEl) {
      ["pointerdown", "pointermove", "wheel", "keydown", "input", "change"].forEach((ev) => {
        barEl.addEventListener(ev, dlNoteActivity, { passive: true });
      });
      barEl.addEventListener("pointerleave", dlNoteActivity);
    }

    // 键盘：仅面板展开时响应，避免与地图交互抢键
    document.addEventListener("keydown", (e) => {
      if (!dl.expanded) return;
      const tag = (e.target.tagName || "").toLowerCase();
      if (tag === "input" || tag === "select" || tag === "textarea") return;
      if (e.key === " " || e.code === "Space") { e.preventDefault(); dlPlay(!dl.playing); }
      else if (e.key === "ArrowLeft") { dl.minutes = Math.max(0, dl.minutes - 10); dlSyncInputs(); dlDraw(); }
      else if (e.key === "ArrowRight") { dl.minutes = Math.min(1439, dl.minutes + 10); dlSyncInputs(); dlDraw(); }
    });

    dlSyncInputs();
  }

  function dlPreset(name) {
    const y = dl.date.getUTCFullYear();
    if (name === "now") {
      const bj = new Date(Date.now() + 8 * 3600000);
      dlSetDate(bj.getUTCFullYear(), bj.getUTCMonth(), bj.getUTCDate());
      dl.minutes = bj.getUTCHours() * 60 + bj.getUTCMinutes();
    } else if (name === "summer" || name === "winter") {
      const lon = name === "summer" ? 90 : 270;      // 夏至 / 冬至
      const bjt = new Date(Sun.termDate(y, lon).getTime() + 8 * 3600000);
      dlSetDate(bjt.getUTCFullYear(), bjt.getUTCMonth(), bjt.getUTCDate());
      dl.minutes = 12 * 60;                           // 正午，昼夜界线最舒展
    } else if (name === "terminator") {
      // 让昼夜界线尽量纵贯画面：取直射点经度落在 0° 附近的时刻（UTC 12:00）
      dl.minutes = 20 * 60;                           // 北京 20:00 = UTC 12:00
    }
    dlSyncInputs();
    dlDraw();
  }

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

  /** 任一 adcode 所属的省级 adcode（410102 → 410000）。用于找地形 PNG。 */
  function provinceOf(id) {
    if (!/^\d{6}$/.test(String(id))) return null;
    let cur = String(id);
    for (let i = 0; i < 3 && cur && cur !== "world"; i++) {
      if (cur.endsWith("0000")) return cur;
      cur = parentOf(cur);
    }
    return null;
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

    const selfItem = indexMap.get(id);
    // 末端条目（区县，以及无下级边界的省直辖县级市/台湾省）：只显示条目，
    // 保留地图现状（不 clear、不重绘），并高亮它——否则从市下钻到区县时
    // 整张地图会被清空，读者失去方位。
    const isLeaf = id !== "world" && selfItem && !Store.canDrill(id, selfItem);
    if (isLeaf) {
      // 直接深链到末端条目（如 #/429004）时图面还是空的：先把父级地图画出来，
      // 再把这块「钉住」高亮，读者才知道自己在哪。
      // 判断条件是 key 而不只是 hasContent：从世界图深链到区县时画布上
      // 仍有 177 个国家板块（hasContent 为真），但那不是父级省图。
      if (!MapView.hasContent() || MapView.currentMapKey() !== parentOf(id)) {
        await renderParentMap(id);
      }
      MapView.markActive(id);
      // 末端视图也要同步顶栏与昼夜入口：从世界图深链/下钻到区县时，
      // 若沿用世界图的按钮态，「球体」会留在一个已经离开的视图上，
      // 「回到世界」又恰好被藏起来——两头都不对。
      updateViewBtn(false);
      dlShowBar(false);
      const self = await Store.place(id);
      PlaceView.render(self, {
        adcode: id,
        fallbackName: nameOf(id),
        knownAdcodes: indexMap,
        onNavigate: (ad) => { location.hash = "#/" + ad; },
      });
      if (self) openPanel(); else closePanel();
      return;
    }

    let raw = null;
    if (id !== "world") {
      try {
        raw = await Store.childGeo(id);
      } catch (_) { raw = null; }
    } else {
      raw = await Store.childGeo("world");
    }

    // 无下级边界（未收录，或本身是末端区县）：只显示条目，不报错
    if (!raw) {
      if (!MapView.hasContent()) MapView.clear();
      updateViewBtn(false);
      dlShowBar(false);
      const self = indexMap.has(id) ? await Store.place(id) : null;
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

      // 平面世界图上去掉南极洲：等距圆柱投影会把它拉成横贯底部的长条，破坏画面。
      // 球体上则**必须保留**——它是南极冠，画在球上完全正常；而且昼夜图里
      // 极昼/极夜最直观的地方就是南极圈，去掉反而丢掉了最有意思的一块。
      const flatWorld = isWorld && !dl.globe;
      if (flatWorld) {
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
        globe: isWorld && dl.globe,     // 球体仅用于世界图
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
      // 地势底图：任何平面视图都用全国底图铺满视口，省界之外不再露白底。
      // 视图自己有成品图（省图或市图）就叠上去（sharp=true）；市图缺失时
      // 退回省图但 sharp=false——省图在市域尺度被放大 4~5 倍，只能当淡底纹。
      // meta 404 时 setTerrain(null) 即静默，只剩全国底图。
      if (!isWorld && /^[0-9]{6}$/.test(id)) {
        const own = await Store.terrainMeta(id);
        if (own) {
          MapView.setTerrain(id, own, true);
        } else {
          const provAd = provinceOf(id);
          const pmeta = provAd && provAd !== id ? await Store.terrainMeta(provAd) : null;
          MapView.setTerrain(pmeta ? provAd : null, pmeta, false);
        }
      } else {
        MapView.setTerrain(null, null);
      }
      MapView.renderTerrain && MapView.renderTerrain();

      // 昼夜控制只在「面向地球」的球体视图出现；平面图与省市图一律收起
      dlShowBar(isWorld && dl.globe);
      updateViewBtn(isWorld);
      if (isWorld && dl.globe) dlDraw(); else Daylight.clear();

      // 浮窗：显示当前区域自身的条目（若有）
      const self = indexMap.has(id) ? await Store.place(id) : null;
      PlaceView.render(self, {
        adcode: id,
        fallbackName: nameOf(id),
        children,
        // 地图上已画出下级板块，浮窗里不再重复一张「下辖区域」清单
        mapShowsChildren: true,
        knownAdcodes: indexMap,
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
   * 画出某个末端条目的父级地图，供「直接深链到末端」时定位用。
   * 例：#/429004（仙桃市）没有自己的下级边界，就画它所属的湖北省。
   */
  async function renderParentMap(id) {
    const pid = parentOf(id);
    if (!pid) return;
    let raw = null;
    try { raw = await Store.childGeo(pid); } catch (_) { raw = null; }
    if (!raw) return;
    const fc = Store.toFeatureCollection(raw);
    if (!fc || !fc.features.length) return;
    const isWorld = pid === "world";
    MapView.render(mapEl, {
      key: pid,
      fc,
      level: isWorld ? "world" : "province",
      idOf: f => {
        const p = f.properties || {};
        const rawId = p.adcode != null ? String(p.adcode) : String(f.id);
        return isWorld ? (Store.worldIdToAdcode(rawId) || rawId) : rawId;
      },
      labelOf: f => (f.properties || {}).name || "",
      activeId: id,
      hasEntryOf: (rid) => indexMap.has(rid) || (isWorld && !!Store.worldIdToAdcode(rid)),
      onSelect: (rid, f) => onRegionClick(rid, isWorld, f),
    });
    // 深链末端时画的是父级地图：地势底图跟父级走。
    // 父级是市（区县末端，如 410102 的 pid=410100）时优先用市图；
    // 市图缺失才退回省图并压低浓度。
    if (!isWorld && /^[0-9]{6}$/.test(pid)) {
      const own = await Store.terrainMeta(pid);
      if (own) {
        MapView.setTerrain(pid, own, true);
      } else {
        const provAd = provinceOf(pid);
        const pmeta = provAd && provAd !== pid ? await Store.terrainMeta(provAd) : null;
        MapView.setTerrain(pmeta ? provAd : null, pmeta, false);
      }
    } else {
      MapView.setTerrain(null, null);
    }
    MapView.renderTerrain && MapView.renderTerrain();
  }

  /**
   * 点选一块板块：先把它平滑放大充满画面（「抽出来看」），
   * 随后若有下级边界则翻页下钻，否则在侧栏展开该地详细信息。
   */
  async function onRegionClick(rid, isWorld, feature) {
    if (navigating) return;

    // rid 已由 idOf 归一化：世界地图上返回的是 adcode（中国 100000、台湾 710000）。
    const targetId = rid;

    // 是否可下钻：仅对「已建条目、且还能往下钻」者下钻。
    // 同步判断，不发请求——避免点选国家/区县时产生 404。
    const it = indexMap.get(targetId);
    const drill = Store.canDrill(targetId, it);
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

    // 球体 / 平面切换：只影响世界图，留在当前视图重绘
    const globeBtn = document.getElementById("btn-globe");
    if (globeBtn) globeBtn.addEventListener("click", async () => {
      dl.globe = !dl.globe;
      if (parseHash() === "world") await render("world");
    });

    // 地势底图开关：只影响省/市级 mercator 视图的垫图
    const terrainBtn = document.getElementById("btn-terrain");
    if (terrainBtn) terrainBtn.addEventListener("click", () => {
      const on = MapView.toggleTerrain();
      terrainBtn.setAttribute("aria-pressed", on ? "true" : "false");
      terrainBtn.classList.toggle("is-off", !on);
    });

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

    dlInit();

    await route();
  }

  boot();
})();
