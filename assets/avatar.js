(() => {
  "use strict";
  // Avatar Editor. Wardrobe items come from assets/wardrobe.json (empty until real data exists):
  //   { id, name, imageUrl, category ("Accessories"|"Clothing"|"Body"|"Animations"|"Gear"), type (e.g. "Hat", "Shirts", "Walk"), updatedAt }
  // The preview is a plain mannequin that is hidden as soon as a real render is supplied with
  // window.setAvatarRender("/assets/render.png"). Editor state is kept in sessionStorage only.
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const SVG = "http://www.w3.org/2000/svg";
  const KEY = "aglet-avatar";
  const norm = v => String(v ?? "").toLowerCase().replace(/[^a-z0-9]+/g, "").replace(/s$/, "");

  const SKINS = ["#FFE0C7", "#F5CDA6", "#EAB892", "#E0A87C", "#CC8E69", "#B87A56", "#A05F35", "#8D5524", "#7C5C46", "#5E3B28", "#3F2A20", "#F8F8F8", "#CDCDCD", "#9CA3A8", "#F5CD30", "#4B974B", "#0D69AC", "#AFDDFF", "#FFC9C9", "#B1A7FF"];
  const PARTS = [["all", "All"], ["head", "Head"], ["torso", "Torso"], ["leftArm", "Left Arm"], ["rightArm", "Right Arm"], ["leftLeg", "Left Leg"], ["rightLeg", "Right Leg"]];
  const RULES = {
    height: { label: "Height", min: 0.9, max: 1.05, step: 0.01 },
    width: { label: "Width", min: 0.7, max: 1, step: 0.01 },
    head: { label: "Head", min: 0.95, max: 1, step: 0.01 },
    proportion: { label: "Proportion", min: 0, max: 1, step: 0.01 },
    bodyType: { label: "Body Type", min: 0, max: 1, step: 0.01 }
  };
  const TABS = [
    { id: "recent", name: "Recent", menu: [{ items: ["All", "Accessories", "Clothing", "Body Parts", "Animations"] }] },
    { id: "clothing", name: "Clothing", menu: [
      { label: "Accessories", items: ["Hat", "Hair", "Face", "Neck", "Shoulders", "Front", "Back", "Waist"] },
      { label: "Clothing", items: ["Shirts", "Pants", "T-Shirts"] },
      { label: "Gear", items: ["Gear"] }] },
    { id: "body", name: "Body", menu: [{ items: ["Skin Tone", "Packages", "Face", "Head", "Torso", "Left Arms", "Right Arms", "Left Legs", "Right Legs"] }] },
    { id: "animations", name: "Animations", menu: [{ items: ["Walk", "Run", "Fall", "Jump", "Swim", "Climb", "Idle", "Emotes"] }] },
    { id: "wearing", name: "Currently Wearing", menu: null },
    { id: "outfits", name: "Outfits", menu: null }
  ];

  const def = () => ({
    rig: "R6",
    scales: { height: 1, width: 1, head: 1, proportion: 0, bodyType: 0 },
    colors: { head: SKINS[2], torso: SKINS[2], leftArm: SKINS[2], rightArm: SKINS[2], leftLeg: SKINS[2], rightLeg: SKINS[2] },
    worn: [], outfits: []
  });
  let st = def();
  try { const raw = JSON.parse(sessionStorage.getItem(KEY) || "null"); if (raw && raw.colors && raw.scales) st = { ...def(), ...raw }; } catch {}
  let syncTimer = 0, serverLoaded = false;
  const post = (url, body) => fetch(url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) })
    .then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || "Request failed."); return d; });
  async function renderNow() {
    const d = await post("/api/render");
    if (window.setAvatarRender) { window.setAvatarRender(""); window.setAvatarRender(d.render); }
    if (window.setAvatarHead && d.head) { window.setAvatarHead(""); window.setAvatarHead(d.head); }
    return d;
  }
  // Every change is saved to the account and re-rendered by RCC after a short pause.
  function scheduleSync() {
    if (!serverLoaded) return;
    clearTimeout(syncTimer);
    syncTimer = setTimeout(async () => { try { await post("/api/avatar", { state: st }); await renderNow(); } catch {} }, 1500);
  }
  const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(st)); } catch {} scheduleSync(); };

  let wardrobe = [];  // items the account owns, from /api/wardrobe
  let tab = "recent", sub = "All";
  let renderSrc = "";
  // Remember the last render URL so Refetch / Redraw can re-apply it.
  const baseSetRender = window.setAvatarRender;
  if (baseSetRender) window.setAvatarRender = src => { renderSrc = src || ""; baseSetRender(src); };

  /* ---------- mannequin ---------- */
  function mannequin(colors, scales, rig, host) {
    const u = 38, ox = 22;
    const sc = rig === "R15" ? scales : { height: 1, width: 1, head: 1, proportion: 0, bodyType: 0 };
    host.replaceChildren();
    const svg = document.createElementNS(SVG, "svg");
    svg.setAttribute("viewBox", "0 0 196 214"); svg.setAttribute("aria-hidden", "true");
    const mk = (x, y, w, h, fill, r = 3) => {
      const n = document.createElementNS(SVG, "rect");
      n.setAttribute("x", x); n.setAttribute("y", y); n.setAttribute("width", w); n.setAttribute("height", h); n.setAttribute("rx", r);
      n.setAttribute("fill", fill); n.setAttribute("stroke", "rgba(25,25,25,.28)"); n.setAttribute("stroke-width", "1"); return n;
    };
    const g = document.createElementNS(SVG, "g");
    g.setAttribute("transform", `translate(98 214) scale(${sc.width} ${sc.height}) translate(-98 -214)`);
    const headG = document.createElementNS(SVG, "g");
    headG.setAttribute("transform", `translate(98 ${u}) scale(${sc.head}) translate(-98 -${u})`);
    headG.append(mk(ox + u, 0, u * 2, u, colors.head, 10));
    g.append(headG, mk(ox + u, u, u * 2, u * 2, colors.torso), mk(ox, u, u, u * 2, colors.leftArm), mk(ox + u * 3, u, u, u * 2, colors.rightArm),
      mk(ox + u, u * 3, u, u * 2, colors.leftLeg), mk(ox + u * 2, u * 3, u, u * 2, colors.rightLeg));
    svg.append(g); host.append(svg);
  }
  function renderPreview() { mannequin(st.colors, st.scales, st.rig, $("mannequin")); }

  /* ---------- left column ---------- */
  function renderRig() {
    document.querySelectorAll("#rigPill button").forEach(b => { const on = b.dataset.rig === st.rig; b.classList.toggle("active", on); b.setAttribute("aria-pressed", String(on)); });
    $("scaling").classList.toggle("r6", st.rig === "R6");
  }
  function renderScaling() {
    const host = $("scaleList"); host.replaceChildren();
    Object.entries(RULES).forEach(([key, r]) => {
      const row = el("div", "av-scale-row"); const val = el("span", "", Math.round(st.scales[key] * 100) + "%");
      row.append(el("span", "", r.label), val);
      const inp = el("input"); inp.type = "range"; inp.min = r.min; inp.max = r.max; inp.step = r.step; inp.value = st.scales[key];
      inp.disabled = st.rig === "R6"; inp.setAttribute("aria-label", r.label);
      inp.addEventListener("input", () => { st.scales[key] = Number(inp.value); val.textContent = Math.round(st.scales[key] * 100) + "%"; renderPreview(); });
      inp.addEventListener("change", save);
      host.append(row, inp);
    });
  }

  /* ---------- tabs ---------- */
  function renderTabs() {
    const bar = $("avTabs"); bar.replaceChildren();
    TABS.forEach(t => {
      const b = el("button", "av-tab" + (t.id === tab ? " active" : ""), t.name); b.type = "button"; b.setAttribute("role", "tab"); b.setAttribute("aria-selected", String(t.id === tab));
      if (t.menu) b.append(el("span", "caret", " \u25BE"));
      b.addEventListener("click", () => { tab = t.id; sub = t.menu ? t.menu[0].items[0] : ""; renderAll(); });
      bar.append(b);
    });
    const cur = TABS.find(t => t.id === tab); const menu = $("avSubmenu"); menu.replaceChildren();
    menu.hidden = !cur.menu;
    (cur.menu || []).forEach(group => {
      const row = el("div", "av-sub-row");
      if (group.label) row.append(el("span", "av-sub-label", group.label));
      group.items.forEach(name => {
        const b = el("button", "av-sub-btn" + (name === sub ? " active" : ""), name); b.type = "button";
        b.addEventListener("click", () => { sub = name; renderAll(); });
        row.append(b);
      });
      menu.append(row);
    });
  }

  function matches(i) {
    const cat = norm(i.category), type = norm(i.type);
    if (tab === "wearing") return st.worn.includes(i.id);
    if (tab === "recent") return sub === "All" || cat === norm(sub);
    if (tab === "clothing") return type === norm(sub) || (sub === "Gear" && cat === "gear");
    if (tab === "body" || tab === "animations") return type === norm(sub);
    return false;
  }

  function itemCard(i) {
    const w = el("div", "av-item-wrap");
    const worn = st.worn.includes(i.id);
    const b = el("button", "av-item" + (worn ? " worn" : "")); b.type = "button"; b.setAttribute("aria-pressed", String(worn));
    const th = el("div", "th");
    if (i.imageUrl) { const img = el("img"); img.src = i.imageUrl; img.alt = ""; img.loading = "lazy"; img.onerror = () => img.remove(); th.append(img); }
    b.append(th, el("div", "nm", i.name || ""));
    if (worn) b.append(el("span", "worn-tag", "Worn"));
    b.title = (worn ? "Remove " : "Wear ") + (i.name || "");
    b.addEventListener("click", async () => {
      if (b.disabled) return; b.disabled = true;
      try { const d = await post("/api/wear", { id: i.id, wear: !worn }); st.worn = d.worn; save(); }
      catch (err) { window.showPortalSection?.("Wear item", err.message); }
      renderMain();
    });
    w.append(b); return w;
  }

  function renderSkin(main) {
    main.append(el("div", "av-skin-head", "Body > Skin Tone"));
    const box = el("div", "av-skin-box"); const grid = el("div", "av-skins");
    const all = c => Object.values(st.colors).every(v => v === c);
    SKINS.forEach(c => {
      const b = el("button", "av-skin" + (all(c) ? " active" : "")); b.type = "button"; b.style.backgroundColor = c; b.setAttribute("aria-label", "Skin tone " + c);
      b.addEventListener("click", () => { Object.keys(st.colors).forEach(k => st.colors[k] = c); save(); renderPreview(); renderMain(); });
      grid.append(b);
    });
    const adv = el("button", "av-advanced", "Advanced"); adv.type = "button"; adv.addEventListener("click", openAdvanced);
    box.append(grid, adv); main.append(box);
  }

  function renderOutfits(main) {
    const bar = el("div", "av-outfit-bar"); bar.append(el("span", "", "Outfits"));
    const create = el("button", "btn btn-continue", "Create Outfit"); create.type = "button"; create.addEventListener("click", () => { $("outfitName").value = ""; $("outfitDlg").showModal(); $("outfitName").focus(); });
    bar.append(create); main.append(bar);
    const grid = el("div", "av-grid");
    if (!st.outfits.length) grid.append(el("div", "av-empty", "You don't have any outfits yet. Create one to save your current colors, scaling and worn items."));
    st.outfits.forEach(o => {
      const w = el("div", "av-item-wrap av-outfit"); const card = el("div", "av-item");
      const th = el("div", "th"); const host = el("div"); host.style.width = "100%"; host.style.display = "flex"; host.style.justifyContent = "center";
      th.append(host); mannequin(o.colors, o.scales, o.rig, host);
      const acts = el("div", "av-outfit-actions");
      const wear = el("button", "btn btn-box", "Wear"); wear.type = "button";
      wear.addEventListener("click", async () => {
        st.colors = { ...o.colors }; st.scales = { ...o.scales }; st.rig = o.rig;
        try { st.worn = (await post("/api/wear-set", { ids: o.worn || [] })).worn; } catch {}
        save(); renderAll();
      });
      const del = el("button", "btn btn-cancel", "Delete"); del.type = "button";
      del.addEventListener("click", () => { st.outfits = st.outfits.filter(x => x.id !== o.id); save(); renderMain(); });
      acts.append(wear, del); card.append(th, el("div", "nm", o.name), acts); w.append(card); grid.append(w);
    });
    main.append(grid);
  }

  function renderMain() {
    const main = $("avMain"); main.replaceChildren();
    if (tab === "outfits") return renderOutfits(main);
    if (tab === "body" && sub === "Skin Tone") return renderSkin(main);
    const cur = TABS.find(t => t.id === tab);
    main.append(el("div", "av-path", cur.name + (sub ? " > " + sub : "")));
    const list = wardrobe.filter(matches).sort((a, b) => new Date(b.updatedAt || 0) - new Date(a.updatedAt || 0));
    const grid = el("div", "av-grid");
    if (!list.length) {
      const e = el("div", "av-empty", "Nothing here yet. Explore the ");
      const a = el("a", "", "catalog"); a.href = "/catalog"; e.append(a, " to find more.");
      grid.append(e);
    } else list.forEach(i => grid.append(itemCard(i)));
    main.append(grid);
  }
  function renderAll() { renderTabs(); renderMain(); }

  /* ---------- advanced colours dialog ---------- */
  let part = "all";
  function openAdvanced() { part = "all"; drawAdvanced(); $("advDlg").showModal(); }
  function drawAdvanced() {
    const pp = $("advParts"); pp.replaceChildren();
    PARTS.forEach(([k, name]) => { const b = el("button", "av-part" + (k === part ? " active" : ""), name); b.type = "button"; b.addEventListener("click", () => { part = k; drawAdvanced(); }); pp.append(b); });
    const pal = $("advPalette"); pal.replaceChildren();
    const curColor = part === "all" ? null : st.colors[part];
    SKINS.forEach(c => {
      const b = el("button", c === curColor ? "active" : ""); b.type = "button"; b.style.backgroundColor = c; b.setAttribute("aria-label", c);
      b.addEventListener("click", () => {
        if (part === "all") Object.keys(st.colors).forEach(k => st.colors[k] = c); else st.colors[part] = c;
        save(); renderPreview(); drawAdvanced();
      });
      pal.append(b);
    });
  }

  /* ---------- wiring ---------- */
  function init() {
    document.querySelectorAll("#rigPill button").forEach(b => b.addEventListener("click", () => { st.rig = b.dataset.rig; save(); renderRig(); renderScaling(); renderPreview(); }));
    // The 3D button is handled by viewer3d.js
    const redo = msg => async e => {
      const btn = e.currentTarget, label = btn.textContent;
      btn.disabled = true; btn.textContent = "Rendering...";
      clearTimeout(syncTimer);
      try { await post("/api/avatar", { state: st }); await renderNow(); }
      catch (err) { window.showPortalSection?.(msg, err.message); }
      btn.disabled = false; btn.textContent = label;
    };
    $("refetchBtn").addEventListener("click", redo("Refetch"));
    $("redrawBtn").addEventListener("click", redo("Redraw"));
    $("advDone").addEventListener("click", () => $("advDlg").close());
    $("outfitCancel").addEventListener("click", () => $("outfitDlg").close());
    $("outfitForm").addEventListener("submit", e => {
      e.preventDefault();
      const name = $("outfitName").value.trim(); if (!name) return;
      st.outfits.push({ id: Date.now().toString(36), name, colors: { ...st.colors }, scales: { ...st.scales }, rig: st.rig, worn: [...st.worn] });
      save(); $("outfitDlg").close(); renderMain();
    });
    renderRig(); renderScaling(); renderPreview(); renderAll();
    // Load the avatar saved on the account, then show its latest render.
    fetch("/api/avatar", { credentials: "same-origin" }).then(r => r.ok ? r.json() : null).then(d => {
      if (d && d.state) {
        st = { ...def(), ...d.state };
        try { sessionStorage.setItem(KEY, JSON.stringify(st)); } catch {}
        renderRig(); renderScaling(); renderPreview(); renderAll();
      }
      if (d && d.render && window.setAvatarRender) window.setAvatarRender(d.render);
    }).catch(() => {}).finally(() => { serverLoaded = true; });
  }

  // Re-read what you are wearing (and own) from the account whenever you come back to this page or tab.
  async function resync() {
    if (!serverLoaded) return;
    try {
      const [a, w] = await Promise.all([fetch("/api/avatar", { credentials: "same-origin" }).then(r => r.ok ? r.json() : null),
                                        fetch("/api/wardrobe", { cache: "no-store", credentials: "same-origin" }).then(r => r.ok ? r.json() : null)]);
      if (w && Array.isArray(w.items)) wardrobe = w.items;
      if (a && a.state) { st.worn = a.state.worn || []; try { sessionStorage.setItem(KEY, JSON.stringify(st)); } catch {} }
      if (a && a.render && window.setAvatarRender) window.setAvatarRender(a.render);
      renderAll();
    } catch {}
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) resync(); });
  window.addEventListener("pageshow", e => { if (e.persisted) resync(); });

  fetch("/api/wardrobe", { cache: "no-store", credentials: "same-origin" })
    .then(r => r.ok ? r.json() : [])
    .then(d => { wardrobe = Array.isArray(d) ? d : (Array.isArray(d?.items) ? d.items : (Array.isArray(d?.data) ? d.data : [])); })
    .catch(() => { wardrobe = []; })
    .finally(init);
})();
