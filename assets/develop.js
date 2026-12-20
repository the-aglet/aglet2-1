(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  // Mirrors the developerPages list from the supplied develop component.
  const types = [
    {id:0,name:"Games",singular:"games"},{id:9,name:"Places",disabled:true},{id:10,name:"Models",singular:"models"},
    {id:13,name:"Decals",disabled:true},{id:102,name:"Images",singular:"images"},{id:21,name:"Badges",singular:"badges"},
    {id:34,name:"Game Passes",singular:"game passes"},{id:62,name:"Videos",singular:"videos"},{id:3,name:"Audio",singular:"audio"},
    {id:24,name:"Animations",singular:"animations"},{id:4,name:"Meshes",singular:"meshes"},{id:40,name:"Mesh Parts",singular:"mesh parts"},
    {id:101,name:"User Ads",singular:"user ads"},{id:11,name:"Shirts",singular:"shirts"},{id:2,name:"T-Shirts",singular:"T-shirts"},
    {id:12,name:"Pants",singular:"pants"},{id:38,name:"Plugins",disabled:true}
  ];
  const view = Number(new URLSearchParams(location.search).get("View"));
  let current = types.find(t => t.id === view && !t.disabled) || types[0];
  function renderType() {
    const list = $("typeList"); list.replaceChildren();
    types.forEach(t => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = t.name; b.disabled = !!t.disabled;
      b.classList.toggle("active", t === current);
      b.addEventListener("click", () => {
        current = t; renderType();
        history.replaceState(null, "", "/create?View=" + t.id);
      });
      list.append(b);
    });
    $("typeTitle").textContent = current.name;
    $("typeEmpty").textContent = "You haven't created any " + current.singular + ".";
    $("createNew").hidden = current.id !== 0;
    renderUpload();
    renderGames();
  }
  /* ---------- uploads: shirts, T-shirts, pants and audio ---------- */
  const UPLOADS = {
    11: {kind: "shirt", label: "Shirt", hint: "PNG or JPG, exactly 585 x 559 pixels (the Roblox shirt template).", accept: "image/png,image/jpeg"},
    12: {kind: "pants", label: "Pants", hint: "PNG or JPG, exactly 585 x 559 pixels (the Roblox pants template).", accept: "image/png,image/jpeg"},
    2: {kind: "tshirt", label: "T-Shirt", hint: "PNG or JPG image, up to 2048 x 2048 pixels and 2 MB.", accept: "image/png,image/jpeg"},
    3: {kind: "audio", label: "Audio", hint: "MP3, OGG or WAV, up to 5 MB.", accept: "audio/mpeg,audio/ogg,audio/wav,.mp3,.ogg,.wav"}
  };
  const mk = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const api = (url, body) => fetch(url, {method: body ? "POST" : "GET", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: body ? JSON.stringify(body) : undefined})
    .then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || "Request failed."); return d; });
  const toBase64 = file => new Promise((resolve, reject) => { const r = new FileReader(); r.onload = () => resolve(String(r.result).split(",")[1] || ""); r.onerror = () => reject(new Error("The file could not be read.")); r.readAsDataURL(file); });
  function renderUpload() {
    const host = $("uploadHost") || (() => { const h = mk("div"); h.id = "uploadHost"; $("typeEmpty").after(h); return h; })();
    host.replaceChildren();
    const cfg = UPLOADS[current.id];
    $("typeEmpty").hidden = !!cfg;
    if (!cfg) return;
    const form = mk("form", "upload-form");
    const field = (label, input) => { const row = mk("label", "upload-row"); row.append(mk("span", "", label), input); form.append(row); return input; };
    const name = field("Name", mk("input", "inputTextStyle")); name.maxLength = 50; name.required = true;
    const desc = field("Description", mk("textarea", "inputTextStyle")); desc.maxLength = 1000; desc.rows = 3;
    const file = field(cfg.label === "Audio" ? "Sound file" : "Image", mk("input")); file.type = "file"; file.accept = cfg.accept; file.required = true;
    const price = field("Price in Robux (optional)", mk("input", "inputTextStyle")); price.type = "number"; price.min = 0; price.step = 1; price.placeholder = "Leave empty to keep it off sale";
    form.append(mk("p", "empty-note", cfg.hint));
    const btn = mk("button", "btn btn-continue", "Upload " + cfg.label); btn.type = "submit";
    const msg = mk("div", "upload-msg"); form.append(btn, msg);
    const preview = mk("div", "upload-preview"); file.after(preview);
    file.addEventListener("change", () => {
      preview.replaceChildren(); const f = file.files[0]; if (!f) return;
      const url = URL.createObjectURL(f);
      if (cfg.kind === "audio") { const a = mk("audio"); a.controls = true; a.src = url; preview.append(a); }
      else { const im = mk("img"); im.src = url; im.alt = ""; preview.append(im); }
    });
    form.addEventListener("submit", async e => {
      e.preventDefault(); msg.className = "upload-msg"; msg.textContent = "";
      const f = file.files[0]; if (!f) return;
      btn.disabled = true; btn.textContent = "Uploading...";
      try {
        const d = await api("/api/create/upload", {kind: cfg.kind, name: name.value, description: desc.value, price: price.value, file: await toBase64(f)});
        msg.textContent = d.item.moderation === "pending" ? "Uploaded! \u201c" + d.item.name + "\u201d is waiting for review. It will show up on the site once it is approved." : "Uploaded and approved. You own it, so you can wear it from the Avatar page.";
        form.reset(); preview.replaceChildren(); loadMine(cfg, list);
      } catch (err) { msg.className = "upload-msg bad"; msg.textContent = err.message; }
      btn.disabled = false; btn.textContent = "Upload " + cfg.label;
    });
    const list = mk("div", "upload-list");
    host.append(mk("h3", "", "Upload a new " + cfg.label.toLowerCase()), form, mk("h3", "", "Your " + current.name.toLowerCase()), list);
    loadMine(cfg, list);
  }
  /* ---------- games (places): list, hide/show, replace the file, delete ---------- */
  function renderGames() {
    const host = $("gamesHost") || (() => { const h = mk("div", "upload-list"); h.id = "gamesHost"; $("typeEmpty").after(h); return h; })();
    host.replaceChildren();
    if (current.id !== 0) return;
    api("/api/places/mine").then(d => {
      if (current.id !== 0) return;
      $("typeEmpty").hidden = d.places.length > 0;
      host.append(mk("p", "empty-note", d.places.length + " of " + d.limit + " places used (" + d.tier + ")."));
      d.places.forEach(p => {
        const card = mk("div", "upload-card");
        const top = mk("div");
        if (p.image) { const im = mk("img"); im.src = p.image; im.alt = ""; im.addEventListener("error", () => im.remove(), {once: true}); top.append(im); }
        top.append(mk("div", "nm", p.name));
        const info = mk("div", "pr", (p.active ? "Public" : "Hidden") + " \u00b7 up to " + p.maxPlayers + " players \u00b7 " + p.playing + " playing" + (p.hasFile ? "" : " \u00b7 NO FILE"));
        const toggle = mk("button", "btn btn-cancel", p.active ? "Hide" : "Show"); toggle.type = "button";
        toggle.addEventListener("click", () => api("/api/places/update", {id: p.id, active: !p.active}).then(renderGames).catch(e => alert(e.message)));
        const file = mk("input"); file.type = "file"; file.accept = ".rbxl"; file.hidden = true;
        const upBtn = mk("button", "btn btn-cancel", "Replace file"); upBtn.type = "button";
        upBtn.addEventListener("click", () => file.click());
        file.addEventListener("change", async () => {
          const f = file.files[0]; if (!f) return;
          upBtn.disabled = true; upBtn.textContent = "Uploading...";
          try { await api("/api/places/upload", {id: p.id, file: await toBase64(f)}); renderGames(); } catch (e) { alert(e.message); upBtn.disabled = false; upBtn.textContent = "Replace file"; }
        });
        const del = mk("button", "btn btn-cancel", "Delete"); del.type = "button";
        del.addEventListener("click", () => { if (confirm("Delete " + p.name + "? This cannot be undone.")) api("/api/places/delete", {id: p.id}).then(renderGames).catch(e => alert(e.message)); });
        card.append(top, info, toggle, upBtn, file, del); host.append(card);
      });
    }).catch(err => { host.append(mk("p", "empty-note", err.message === "Log in first." ? "Log in to see your games." : err.message)); });
  }
  function loadMine(cfg, list) {
    api("/api/create/mine").then(d => {
      list.replaceChildren();
      const mine = (d.items || []).filter(i => i.uploadKind === cfg.kind);
      if (!mine.length) { list.append(mk("p", "empty-note", "You haven't uploaded any " + current.singular + " yet.")); return; }
      mine.forEach(i => {
        const card = mk("div", "upload-card");
        const pending = i.moderation === "pending";
        const a = mk(pending ? "div" : "a", "", ""); if (!pending) a.href = "/catalog/" + (i.num ?? i.id) + "/" + encodeURIComponent(i.name);
        if (i.imageUrl) { const im = mk("img"); im.src = i.imageUrl; im.alt = ""; a.append(im); }
        a.append(mk("div", "nm", i.name));
        const price = mk("div", "pr", pending ? "Waiting for review" : i.isForSale && i.price ? i.price.toLocaleString() + " Robux" : "Off sale");
        const del = mk("button", "btn btn-cancel", "Delete"); del.type = "button";
        del.addEventListener("click", async () => {
          if (!confirm("Delete " + i.name + "? It is removed for everyone who owns it.")) return;
          try { await api("/api/create/delete", {id: i.id}); loadMine(cfg, list); } catch (err) { alert(err.message); }
        });
        card.append(a, price, del); list.append(card);
      });
    }).catch(err => { list.replaceChildren(mk("p", "empty-note", err.message === "Log in first." ? "Log in to upload." : err.message)); });
  }
  renderType();
  const tabs = [...document.querySelectorAll(".hub-tabs button")];
  tabs.forEach(t => t.addEventListener("click", () => {
    tabs.forEach(x => { const on = x === t; x.classList.toggle("active", on); x.setAttribute("aria-selected", String(on)); });
    document.querySelectorAll(".hub-panel").forEach(p => p.hidden = p.id !== "hub-" + t.dataset.hub);
  }));
  $("libraryForm").addEventListener("submit", e => {
    e.preventDefault();
    const q = $("libraryInput").value.trim();
    $("libraryEmpty").textContent = q ? "No library items match \u201c" + q + "\u201d." : "No library items to display. Library items will appear here when real item data is connected.";
  });
})();
