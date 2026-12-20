(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const say = (id, text, kind) => { const m = $(id); m.textContent = text; m.className = "admin-msg " + (kind || ""); m.hidden = !text; };
  const ICONS = {Limited: "/assets/icons/limited.svg", LimitedUnique: "/assets/icons/limited-unique.svg"};
  const restrictionOf = it => (it.itemRestrictions || []).includes("LimitedUnique") ? "LimitedUnique" : (it.itemRestrictions || []).includes("Limited") ? "Limited" : "none";
  let items = [], editing = null;

  const post = async (url, body) => {
    const res = await fetch(url, {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Something went wrong.");
    return data;
  };

  // Server also enforces this; the check only avoids showing the page to non-admins.
  document.addEventListener("aglet:user", e => { if (!e.detail || !e.detail.is_admin) location.replace("/home"); });

  /* ---------- copy from Roblox ---------- */
  $("copyForm").addEventListener("submit", async e => {
    e.preventDefault();
    const btn = $("copyBtn"), box = $("copyResult");
    btn.disabled = true; box.hidden = true; say("copyMsg", "Copying...");
    try {
      const it = (await post("/api/admin/copy-item", {url: $("copyUrl").value.trim(), force: $("copyForce").checked})).item;
      say("copyMsg", "Item copied as item #" + it.num + ".", "ok");
      box.replaceChildren();
      if (it.imageUrl) { const img = document.createElement("img"); img.src = it.imageUrl + "?v=" + Date.now(); img.alt = ""; box.append(img); }
      const info = document.createElement("div");
      const name = document.createElement("b"); name.textContent = it.name;
      const meta = document.createElement("div"); meta.textContent = it.category + (it.subCategory ? " > " + it.subCategory : "") + " - " + (it.price ? it.price + " Robux" : "Not for sale");
      const a = document.createElement("a"); a.href = "/catalog?category=" + encodeURIComponent(it.category) + "&keyword=" + encodeURIComponent(it.name); a.textContent = "View in catalog";
      info.append(name, meta, a); box.append(info); box.hidden = false;
      $("copyUrl").value = ""; $("copyForce").checked = false;
      loadItems();
    } catch (err) { say("copyMsg", err.message, "err"); }
    btn.disabled = false;
  });


  /* ---------- asset moderation ---------- */
  const KIND = {shirt: "Shirt", pants: "Pants", tshirt: "T-Shirt", audio: "Sound"};
  async function loadMod() {
    const list = $("modList");
    try {
      const res = await fetch("/api/admin/moderation", {credentials: "same-origin", cache: "no-store"});
      if (!res.ok) return;
      const queue = (await res.json()).items || [];
      let icons = [];
      try { const ir = await fetch("/api/admin/group-icons", {credentials: "same-origin", cache: "no-store"}); if (ir.ok) icons = (await ir.json()).groups || []; } catch {}
      const total = queue.length + icons.length;
      $("modCount").textContent = total ? "(" + total + " waiting)" : "";
      list.replaceChildren();
      icons.forEach(g => {
        const row = document.createElement("div"); row.className = "mod-item";
        const media = document.createElement("div"); media.className = "mod-media";
        const im = document.createElement("img"); im.src = "/api/admin/group-icon/" + g.id + "?t=" + Date.now(); im.alt = ""; media.append(im);
        const info = document.createElement("div"); info.className = "mod-info";
        const nm = document.createElement("b"); nm.textContent = g.name;
        const meta = document.createElement("div"); meta.className = "sub"; meta.textContent = "Group icon by " + g.owner;
        info.append(nm, meta);
        const acts = document.createElement("div"); acts.className = "mod-actions";
        const act = (label, cls, action, ask) => {
          const b = document.createElement("button"); b.type = "button"; b.className = "btn " + cls; b.textContent = label;
          b.addEventListener("click", async () => {
            if (ask && !confirm(ask)) return;
            acts.querySelectorAll("button").forEach(x => x.disabled = true);
            try {
              const r = await post("/api/admin/group-icon-moderate", {id: g.id, action});
              say("modMsg", action === "approve" ? "Approved the icon of " + g.name + "." : action === "ban" ? "Deleted the icon and banned " + (r.banned || g.owner) + "." : "Deleted the icon of " + g.name + ".", "ok");
              loadMod(); loadGroups();
            } catch (err) { say("modMsg", err.message, "err"); acts.querySelectorAll("button").forEach(x => x.disabled = false); }
          });
          acts.append(b);
        };
        act("OK", "btn-buy", "approve");
        act("Delete", "btn-box", "delete");
        act("Delete & Ban", "btn-cancel", "ban", "Delete this icon and ban " + g.owner + "?");
        row.append(media, info, acts); list.append(row);
      });
      if (!total) { const e = document.createElement("div"); e.className = "mod-empty"; e.textContent = "Nothing is waiting for review."; list.append(e); return; }
      queue.forEach(it => {
        const row = document.createElement("div"); row.className = "mod-item";
        const media = document.createElement("div"); media.className = "mod-media";
        if (it.audioUrl) { const a = document.createElement("audio"); a.controls = true; a.preload = "none"; a.src = it.audioUrl; media.append(a); }
        else if (it.imageUrl) { const im = document.createElement("img"); im.src = it.imageUrl; im.alt = ""; media.append(im); }
        const info = document.createElement("div"); info.className = "mod-info";
        const nm = document.createElement("b"); nm.textContent = it.name;
        const meta = document.createElement("div"); meta.className = "sub"; meta.textContent = (KIND[it.uploadKind] || "Item") + " by " + it.creatorName + " - " + (it.price ? it.price + " Robux" : "off sale");
        info.append(nm, meta);
        if (it.description) { const d = document.createElement("div"); d.className = "sub"; d.textContent = it.description; info.append(d); }
        const acts = document.createElement("div"); acts.className = "mod-actions";
        const act = (label, cls, action, ask) => {
          const b = document.createElement("button"); b.type = "button"; b.className = "btn " + cls; b.textContent = label;
          b.addEventListener("click", async () => {
            if (ask && !confirm(ask)) return;
            acts.querySelectorAll("button").forEach(x => x.disabled = true);
            try {
              const r = await post("/api/admin/moderate", {id: it.id, action});
              say("modMsg", action === "approve" ? "Approved " + it.name + "." : action === "ban" ? "Deleted and banned " + (r.banned || it.creatorName) + "." : "Deleted " + it.name + ".", "ok");
              loadMod(); loadItems();
            } catch (err) { say("modMsg", err.message, "err"); acts.querySelectorAll("button").forEach(x => x.disabled = false); }
          });
          acts.append(b);
        };
        act("OK", "btn-buy", "approve");
        act("Delete", "btn-box", "delete");
        act("Delete & Ban", "btn-cancel", "ban", "Delete this upload and ban " + it.creatorName + "? Their other waiting uploads are removed too.");
        row.append(media, info, acts); list.append(row);
      });
    } catch {}
  }
  loadMod(); setInterval(loadMod, 20000);

  /* ---------- item list ---------- */
  const statusText = it => {
    const rel = it.releaseAt && new Date(it.releaseAt) > new Date() ? "Releases " + new Date(it.releaseAt).toLocaleString() : "";
    const parts = [it.isForSale ? "For sale" : "Offsale"];
    if (it.price != null) parts.push(it.price + " R$");
    if (it.priceTickets != null) parts.push(it.priceTickets + " Tix");
    if (rel) parts.push(rel);
    return parts.join(" - ");
  };

  function renderList() {
    const q = $("itemSearch").value.trim().toLowerCase();
    const list = $("itemList"); list.replaceChildren();
    items.filter(i => !q || String(i.name || "").toLowerCase().includes(q) || String(i.id) === q || String(i.num) === q.replace("#", "")).slice(0, 50).forEach(it => {
      const row = document.createElement("div"); row.className = "admin-item";
      if (it.imageUrl) { const t = document.createElement("img"); t.className = "thumb"; t.src = it.imageUrl; t.alt = ""; t.onerror = () => t.remove(); row.append(t); }
      const meta = document.createElement("div"); meta.className = "meta";
      const name = document.createElement("div"); name.className = "name"; name.textContent = it.name;
      const sub = document.createElement("div"); sub.className = "sub"; sub.textContent = "#" + it.num + " - " + statusText(it);
      meta.append(name, sub); row.append(meta);
      const r = restrictionOf(it);
      if (ICONS[r]) { const tag = document.createElement("img"); tag.className = "tag"; tag.src = ICONS[r]; tag.alt = r; row.append(tag); }
      const btn = document.createElement("button"); btn.type = "button"; btn.className = "btn btn-box"; btn.textContent = "Edit";
      btn.addEventListener("click", () => openEdit(it));
      const rm = document.createElement("button"); rm.type = "button"; rm.className = "btn btn-cancel"; rm.textContent = "Remove";
      rm.addEventListener("click", async () => {
        if (!confirm("Remove " + it.name + " (#" + it.num + ") from the catalog and everyone's inventory?")) return;
        try { await post("/api/admin/item-remove", {id: it.id}); if (editing && editing.id === it.id) { editing = null; $("editForm").hidden = true; } items = items.filter(x => x.id !== it.id); renderList(); }
        catch (err) { say("editMsg", err.message, "err"); }
      });
      row.append(btn, rm); list.append(row);
    });
  }

  $("addForm").addEventListener("submit", async e => {
    e.preventDefault();
    say("addMsg", "Adding...");
    try {
      const f = $("addFile").files[0];
      const file = f ? await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1] || ""); r.onerror = no; r.readAsDataURL(f); }) : "";
      const it = (await post("/api/admin/item-add", {name: $("addName").value, description: $("addDesc").value, type: $("addType").value, price: $("addPrice").value, file})).item;
      say("addMsg", "Added as item #" + (await (await fetch("/api/admin/items", {credentials: "same-origin"})).json()).items.find(x => x.id === it.id).num + ".", "ok");
      $("addForm").reset(); loadItems();
    } catch (err) { say("addMsg", err.message, "err"); }
  });

  $("giveItemForm").addEventListener("submit", async e => {
    e.preventDefault();
    say("giveItemMsg", "Giving...");
    try {
      const r = await post("/api/admin/give-item", {username: $("giveItemUser").value.trim(), item: $("giveItemNum").value});
      say("giveItemMsg", "Gave " + r.item + " (#" + r.num + ") to " + r.username + ".", "ok");
      $("giveItemNum").value = "";
    } catch (err) { say("giveItemMsg", err.message, "err"); }
  });

  async function loadItems() {
    try {
      const res = await fetch("/api/admin/items", {credentials: "same-origin"});
      if (!res.ok) return;
      items = (await res.json()).items || [];
      renderList();
    } catch {}
  }
  $("itemSearch").addEventListener("input", renderList);

  /* ---------- edit form ---------- */
  const toLocalInput = iso => {
    if (!iso) return "";
    const d = new Date(iso); if (isNaN(d)) return "";
    const p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  };
  const syncLimited = () => {
    const v = $("editLimited").value, icon = $("editLimitedIcon");
    icon.hidden = !ICONS[v]; if (ICONS[v]) { icon.src = ICONS[v]; icon.alt = v; }
    $("copiesWrap").hidden = v !== "LimitedUnique";
  };
  $("editLimited").addEventListener("change", syncLimited);
  $("editReleaseClear").addEventListener("click", () => { $("editRelease").value = ""; });
  $("editCancel").addEventListener("click", () => { editing = null; $("editForm").hidden = true; });

  function openEdit(it) {
    editing = it; say("editMsg", "");
    $("editTitle").textContent = 'Editing "' + it.name + '" (#' + it.num + ")";
    $("editSale").checked = !!it.isForSale;
    $("editRobux").value = it.price ?? "";
    $("editTix").value = it.priceTickets ?? "";
    $("editRelease").value = toLocalInput(it.releaseAt);
    $("editLimited").value = restrictionOf(it);
    $("editCopies").value = it.unitsAvailableForConsumption ?? "";
    syncLimited();
    $("editForm").hidden = false;
    $("editForm").scrollIntoView({behavior: "smooth", block: "nearest"});
  }

  $("editForm").addEventListener("submit", async e => {
    e.preventDefault();
    if (!editing) return;
    const btn = $("editSave"); btn.disabled = true; say("editMsg", "Saving...");
    try {
      const rel = $("editRelease").value;
      const saved = (await post("/api/admin/item", {
        id: editing.id, isForSale: $("editSale").checked,
        price: $("editRobux").value, priceTickets: $("editTix").value,
        releaseAt: rel ? new Date(rel).toISOString() : null,
        restriction: $("editLimited").value, copies: $("editCopies").value
      })).item;
      items = items.map(i => i.id === saved.id ? saved : i);
      editing = saved; renderList();
      say("editMsg", "Saved.", "ok");
    } catch (err) { say("editMsg", err.message, "err"); }
    btn.disabled = false;
  });

  /* ---------- users & badges ---------- */
  let userTimer = 0;
  async function loadUsers() {
    const list = $("userList");
    try {
      const res = await fetch("/api/admin/users?q=" + encodeURIComponent($("userSearch").value.trim()), {credentials: "same-origin", cache: "no-store"});
      if (!res.ok) return;
      const users = (await res.json()).users || [];
      list.replaceChildren();
      if (!users.length) { const e = document.createElement("div"); e.className = "mod-empty"; e.textContent = "No users found."; list.append(e); return; }
      users.forEach(u => {
        const row = document.createElement("div"); row.className = "user-row";
        const name = document.createElement("span"); name.className = "user-name"; name.textContent = u.username;
        if (u.admin) { const i = document.createElement("img"); i.className = "name-badge"; i.src = "/assets/icons/Admin.png"; i.alt = "Administrator"; i.onerror = () => i.remove(); name.append(i); }
        if (u.verified) { const i = document.createElement("img"); i.className = "name-badge"; i.src = "/assets/icons/Verified.png"; i.alt = "Verified"; i.onerror = () => i.remove(); name.append(i); }
        if (u.banned) { const b = document.createElement("span"); b.className = "user-banned"; b.textContent = "banned"; name.append(b); }
        const acts = document.createElement("div"); acts.className = "user-actions";
        const mk = (label, badge, on, cls) => {
          const b = document.createElement("button"); b.type = "button"; b.className = "btn " + cls; b.textContent = label;
          b.addEventListener("click", async () => {
            if (badge === "administrator" && !on && !confirm("Remove Administrator from " + u.username + "?")) return;
            b.disabled = true;
            try { await post("/api/admin/user-badge", {username: u.username, badge, on}); say("userMsg", ""); loadUsers(); }
            catch (err) { say("userMsg", err.message, "err"); b.disabled = false; }
          });
          return b;
        };
        acts.append(mk(u.verified ? "Unverify" : "Verify", "verified", !u.verified, u.verified ? "btn-cancel" : "btn-buy"),
                    mk(u.admin ? "Remove Administrator" : "Make Administrator", "administrator", !u.admin, u.admin ? "btn-cancel" : "btn-box"));
        row.append(name, acts); list.append(row);
      });
    } catch {}
  }
  $("userSearch").addEventListener("input", () => { clearTimeout(userTimer); userTimer = setTimeout(loadUsers, 250); });
  loadUsers();

  /* ---------- give robux & tix ---------- */
  $("giveForm").addEventListener("submit", async e => {
    e.preventDefault();
    const btn = $("giveBtn"); btn.disabled = true; say("giveMsg", "Giving...");
    try {
      const r = await post("/api/admin/give", {username: $("giveUser").value.trim(), robux: $("giveRobux").value, tix: $("giveTix").value});
      const parts = []; if (r.gaveRobux) parts.push(r.gaveRobux.toLocaleString() + " Robux"); if (r.gaveTix) parts.push(r.gaveTix.toLocaleString() + " Tix");
      say("giveMsg", "Gave " + parts.join(" and ") + " to " + r.username + ". They now have " + r.robux.toLocaleString() + " Robux and " + r.tix.toLocaleString() + " Tix.", "ok");
      $("giveRobux").value = ""; $("giveTix").value = "";
      const me = window.currentUser; if (me && me.username.toLowerCase() === r.username.toLowerCase() && window.setBalances) window.setBalances(r);
    } catch (err) { say("giveMsg", err.message, "err"); }
    btn.disabled = false;
  });

  /* ---------- groups ---------- */
  let groupTimer = 0;
  const CHECK = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="8" fill="#1e90ff"/><path d="M4.2 8.3l2.5 2.5 5-5.2" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>');
  async function loadGroups() {
    const list = $("groupList");
    try {
      const res = await fetch("/api/admin/groups?q=" + encodeURIComponent($("groupSearch").value.trim()), {credentials: "same-origin", cache: "no-store"});
      if (!res.ok) return;
      const groups = (await res.json()).groups || [];
      list.replaceChildren();
      if (!groups.length) { const e = document.createElement("div"); e.className = "mod-empty"; e.textContent = "No groups found."; list.append(e); return; }
      groups.forEach(g => {
        const row = document.createElement("div"); row.className = "user-row";
        const name = document.createElement("span"); name.className = "user-name";
        const link = document.createElement("a"); link.href = "/groups/" + g.id; link.textContent = g.name; name.append(link);
        if (g.verified) { const i = document.createElement("img"); i.className = "name-badge"; i.src = "/assets/icons/Verified.png"; i.alt = "Verified"; i.onerror = () => { i.onerror = null; i.src = CHECK; }; name.append(i); }
        const sub = document.createElement("span"); sub.className = "user-banned"; sub.style.background = "none"; sub.style.color = "inherit"; sub.textContent = " by " + g.owner + " \u00B7 " + g.members + (g.members === 1 ? " member" : " members"); name.append(sub);
        const acts = document.createElement("div"); acts.className = "user-actions";
        const b = document.createElement("button"); b.type = "button"; b.className = "btn " + (g.verified ? "btn-cancel" : "btn-buy"); b.textContent = g.verified ? "Unverify" : "Verify";
        b.addEventListener("click", async () => {
          b.disabled = true;
          try { await post("/api/admin/group-verify", {id: g.id, on: !g.verified}); say("groupMsg", ""); loadGroups(); }
          catch (err) { say("groupMsg", err.message, "err"); b.disabled = false; }
        });
        acts.append(b); row.append(name, acts); list.append(row);
      });
    } catch {}
  }
  $("groupSearch").addEventListener("input", () => { clearTimeout(groupTimer); groupTimer = setTimeout(loadGroups, 250); });
  loadGroups();

  loadItems();
})();
