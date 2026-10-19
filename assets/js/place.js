/* place.js — 地点条目渲染（丰富版） */

const PlaceView = (() => {

  const LEVEL_CN = {
    world: "世界", country: "国家", province: "省", city: "市", county: "区县",
  };
  const STATUS_CLASS = { "待补充": "s-stub", "草稿": "s-draft", "已核实": "s-verified" };

  /**
   * 层级的中文标签。台湾 22 县市与香港 18 区、澳门 8 堂区都落在 `city` 这一层
   * （数据层是刻意如此，见 tools/build_taiwan.py 的文件头），照 level 表直译
   * 会把「宜兰县」标成「市」。通名比层级表更准：名字以「县」结尾就标「县」。
   */
  function levelCn(place) {
    if (place.level === "city" && /县$/.test(place.name || "")) return "县";
    return LEVEL_CN[place.level] || place.level;
  }

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function safeUrl(u) {
    return /^https?:\/\//i.test(u || "") ? u : "#";
  }
  function para(text) {
    if (!text) return `<p class="blank">待补充</p>`;
    return String(text).split(/\n{2,}/).map(p => `<p>${esc(p)}</p>`).join("");
  }

  function render(place, ctx = {}) {
    const body = document.getElementById("panel-body");
    const title = document.getElementById("panel-title");
    const chip = document.getElementById("panel-status");

    const name = place ? place.name : (ctx.fallbackName || "未知区域");
    title.textContent = name;
    chip.className = "status-chip" + (place && place.status ? " " + (STATUS_CLASS[place.status] || "") : "");
    chip.textContent = place ? (place.status || "") : "";

    let html = "";

    // 元信息
    if (place) {
      if (place.alias) html += `<p class="alias">${esc(place.alias)}</p>`;
      const bits = [];
      if (place.level) bits.push(`<span>${esc(levelCn(place))}</span>`);
      if (place.adcode) bits.push(`<span>代码 <code>${esc(place.adcode)}</code></span>`);
      if (place.updated) bits.push(`<span>更新 ${esc(place.updated)}</span>`);
      html += `<div class="meta-row">${bits.join("")}</div>`;

      // 关键数据
      if (place.stats && Object.keys(place.stats).length) {
        html += `<div class="stat-grid">` + Object.entries(place.stats).map(([k, v]) =>
          `<div class="stat"><span class="stat-k">${esc(k)}</span><span class="stat-v">${esc(v)}</span></div>`
        ).join("") + `</div>`;
      }
    } else {
      html += `<div class="meta-row"><span>代码 <code>${esc(ctx.adcode || "—")}</code></span></div>`;
    }

    // 下级导航。仅当这级地图没画出来（如直接深链到某个市/省）时才列清单——
    // 否则与下面「行政区划」一节完全重复。
    if (ctx.children && ctx.children.length && !ctx.mapShowsChildren) {
      html += `<div class="section"><h3>下辖区域 <span class="cnt">${ctx.children.length}</span></h3><div class="child-grid">`;
      html += ctx.children.map(c =>
        `<a class="child-chip" href="#/${esc(c.adcode)}" data-adcode="${esc(c.adcode)}">${esc(c.name)}</a>`
      ).join("");
      html += `</div></div>`;
    }

    // 骨架条目（status 待补充，且无任何实质内容）：只显示标题与一条说明，
    // 不要铺满「历史文化 / 城市布局 / 风土人情 / 名胜」四段「待补充」噪声。
    const bare = place && place.status === "待补充"
      && !place.summary && !place.history && !place.layout && !place.customs
      && !(place.sights || []).length && !(place.timeline || []).length
      && !Object.keys(place.stats || {}).length && !Object.keys(place.climate || {}).length;

    if (!bare) {
      // 概况
      if (place && (place.summary || place.admin)) {
        html += `<div class="section"><h3>概况</h3>`;
        html += para(place.summary);
        if (place.admin) html += `<p class="admin-line"><span class="lbl">行政区划</span>${esc(place.admin)}</p>`;
        html += `</div>`;
      }

      // 气候
      if (place && place.climate && Object.keys(place.climate).length) {
        html += `<div class="section"><h3>气候</h3><div class="stat-grid">` +
          Object.entries(place.climate).map(([k, v]) =>
            `<div class="stat"><span class="stat-k">${esc(k)}</span><span class="stat-v">${esc(v)}</span></div>`
          ).join("") + `</div></div>`;
      }

      // 历史文化（综述）
      html += `<div class="section"><h3>历史文化</h3>${para(place && place.history)}</div>`;

      // 历史变迁时间轴
      if (place && (place.timeline || []).length) {
        html += `<div class="section"><h3>历史变迁</h3><ol class="timeline">` +
          place.timeline.map(t => `
            <li>
              <span class="tl-period">${esc(t.period || "")}</span>
              <span class="tl-event">${esc(t.event || "")}</span>
              ${t.source ? `<a class="tl-src" href="${esc(safeUrl(t.source))}" target="_blank" rel="noopener">源</a>` : ""}
            </li>`).join("") + `</ol></div>`;
      }

      // 城市布局 / 风土人情
      for (const [label, key] of [["城市布局", "layout"], ["风土人情", "customs"]]) {
        html += `<div class="section"><h3>${label}</h3>${para(place && place[key])}</div>`;
      }

      // 名胜
      html += `<div class="section"><h3>名胜 <span class="cnt">${(place && place.sights || []).length || ""}</span></h3>`;
      if (place && (place.sights || []).length) {
        html += `<ul class="sight-list">` + place.sights.map(s => `
          <li>
            <div class="sight-head">
              <span class="sight-name">${esc(s.name)}</span>
              ${s.level ? `<span class="badge">${esc(s.level)}</span>` : ""}
            </div>
            ${s.where ? `<span class="sight-where">${esc(s.where)}</span>` : ""}
            ${s.desc ? `<p class="sight-desc">${esc(s.desc)}</p>` : ""}
            ${s.source ? `<p class="sight-src"><a href="${esc(safeUrl(s.source))}" target="_blank" rel="noopener">来源</a></p>` : ""}
          </li>`).join("") + `</ul>`;
      } else {
        html += `<p class="blank">待补充</p>`;
      }
      html += `</div>`;
    }

    // 名人
    if (place && (place.people || []).length) {
      html += `<div class="section"><h3>历史名人</h3><ul class="kv-list">` +
        place.people.map(p => `<li><span class="kv-k">${esc(p.name)}</span>${p.era ? `<span class="kv-era">${esc(p.era)}</span>` : ""}<span class="kv-note">${esc(p.note || "")}</span>${p.source ? `<a class="tl-src" href="${esc(safeUrl(p.source))}" target="_blank" rel="noopener">来源</a>` : ""}</li>`).join("") +
        `</ul></div>`;
    }

    // 非遗
    if (place && (place.heritage || []).length) {
      html += `<div class="section"><h3>非物质文化遗产</h3><ul class="kv-list">` +
        place.heritage.map(h => `<li><span class="kv-k">${esc(h.name)}</span>${h.level ? `<span class="kv-era">${esc(h.level)}</span>` : ""}<span class="kv-note">${esc(h.note || "")}</span>${h.source ? `<a class="tl-src" href="${esc(safeUrl(h.source))}" target="_blank" rel="noopener">来源</a>` : ""}</li>`).join("") +
        `</ul></div>`;
    }

    // 饮食
    if (place && (place.foods || []).length) {
      html += `<div class="section"><h3>特色饮食</h3><ul class="kv-list">` +
        place.foods.map(f => `<li><span class="kv-k">${esc(f.name)}</span><span class="kv-note">${esc(f.note || "")}</span></li>`).join("") +
        `</ul></div>`;
    }

    // 行政区划（结构化）。地图上已有可点板块时，这里就是唯一的清单；
    // 有对应条目的项做成可点，直接跳转。
    if (place && (place.districts || []).length) {
      html += `<div class="section"><h3>行政区划 <span class="cnt">${place.districts.length}</span></h3><div class="child-grid">` +
        place.districts.map(d => {
          const clickable = ctx.knownAdcodes && ctx.knownAdcodes.has(String(d.adcode));
          return clickable
            ? `<a class="child-chip" href="#/${esc(d.adcode)}" data-adcode="${esc(d.adcode)}">${esc(d.name)}</a>`
            : `<span class="child-chip static">${esc(d.name)}</span>`;
        }).join("") +
        `</div></div>`;
    }

    // 实物图
    if (place && (place.images || []).length) {
      html += `<div class="section"><h3>实物图</h3><div class="gallery">` +
        place.images.map(im => `
          <figure class="fig">
            <img src="${esc(im.src)}" alt="${esc(im.caption || "")}" loading="lazy">
            <figcaption>
              ${im.caption ? `<span class="fig-cap">${esc(im.caption)}</span>` : ""}
              ${im.credit ? `<span class="fig-credit">© ${esc(im.credit)}</span>` : ""}
              ${im.license ? `<span class="fig-lic">${esc(im.license)}</span>` : ""}
              ${im.source ? `<a class="fig-src" href="${esc(safeUrl(im.source))}" target="_blank" rel="noopener">出处</a>` : ""}
            </figcaption>
          </figure>`).join("") + `</div></div>`;
    }

    // 来源
    if (place && (place.sources || []).length) {
      html += `<div class="section"><h3>资料来源</h3><ul class="src-list">` +
        place.sources.map(s =>
          `<li><a href="${esc(safeUrl(s.url))}" target="_blank" rel="noopener">${esc(s.title || s.url)}</a>${s.tier ? ` <span class="tier">${esc(s.tier)}</span>` : ""}${s.accessed ? ` <span class="acc">${esc(s.accessed)}</span>` : ""}</li>`
        ).join("") + `</ul></div>`;

      // 许可署名。本站不少正文是对中文维基百科的改写，CC BY-SA 4.0 要求署名
      // 并「以相同方式共享」，这一句就是那项义务的可见形式——上面的来源列表
      // 给出具体条目，这里给出协议。
      //
      // 判据是 sources 里**确实出现**了维基百科，而不是「有条目就写」：给一个
      // 并不来自维基的条目挂上维基署名，等于伪造出处，比不署名更糟。
      const fromWiki = place.sources.some(s => /\/\/zh\.wikipedia\.org\//.test(String(s.url || "")));
      if (fromWiki) {
        html += `<p class="src-license">本条目正文整理自中文维基百科，依 ` +
          `<a href="https://creativecommons.org/licenses/by-sa/4.0/deed.zh" target="_blank" rel="noopener">CC BY-SA 4.0</a> ` +
          `使用，本站以相同方式共享。图片各自保留其在「实物图」中标注的授权。</p>`;
      }
    }

    // 占位说明
    if (!place) {
      html += `<div class="placeholder-note">此处尚未建立条目，内容待补充。</div>`;
    } else if (place.status === "待补充") {
      html += `<div class="placeholder-note">该条目为骨架，内容待补充。</div>`;
    }

    body.innerHTML = html;
    body.scrollTop = 0;

    body.querySelectorAll(".child-chip[data-adcode]").forEach(a => {
      a.addEventListener("click", () => {
        const ad = a.getAttribute("data-adcode");
        if (ctx.onNavigate) ctx.onNavigate(ad);
      });
    });
  }

  return { render };
})();
