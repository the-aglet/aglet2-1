(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const api = (url, body) => fetch(url, body === undefined ? {credentials: "same-origin", cache: "no-store"} :
    {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
    .then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) { const e = new Error(d.error || "Something went wrong."); e.status = r.status; throw e; } return d; });
  const main = $("gMain");
  const path = location.pathname.replace(/\/+$/, "");
  const groupId = (path.match(/^\/groups\/(\d+)$/) || [])[1];
  const fmtDate = t => new Date(t * 1000).toLocaleDateString(undefined, {year: "numeric", month: "short", day: "numeric"});
  const plural = (n, w) => n + " " + w + (n === 1 ? "" : "s");

  // Verified check next to a group name: Verified.png if the site has it, otherwise a built-in blue check.
  const FALLBACK_CHECK = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><circle cx="8" cy="8" r="8" fill="#1e90ff"/><path d="M4.2 8.3l2.5 2.5 5-5.2" fill="none" stroke="#fff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>');
  function verifiedBadge() {
    const i = el("img", "name-badge"); i.src = "/assets/icons/Verified.png"; i.alt = "Verified group"; i.title = "Verified group";
    i.onerror = () => { i.onerror = null; i.src = FALLBACK_CHECK; };
    return i;
  }
  function emblem(name, size, icon) {
    if (icon) {
      const img = el("img", "g-emblem g-emblem-img"); img.src = icon; img.alt = name || "";
      if (size) { img.style.width = img.style.height = size + "px"; }
      return img;
    }
    const e = el("span", "g-emblem", (name || "?").trim().charAt(0).toUpperCase());
    let h = 0; for (const c of name || "") h = (h * 31 + c.charCodeAt(0)) % 360;
    e.style.background = "hsl(" + h + ",45%,48%)"; if (size) { e.style.width = e.style.height = size + "px"; e.style.fontSize = Math.round(size * 0.5) + "px"; }
    return e;
  }
  const note = (text, cls) => { main.replaceChildren(el("p", cls || "center-note", text)); };
  const refreshBalance = () => fetch("/api/me", {credentials: "same-origin"}).then(r => r.json()).then(d => d.user && window.setBalances && window.setBalances(d.user)).catch(() => {});

  /* ---------- left column: my groups ---------- */
  let mine = null;
  async function loadSide() {
    const host = $("gSideList"); host.replaceChildren();
    try {
      mine = await api("/api/groups/mine");
      if (!mine.groups.length) host.append(el("p", "empty-note", "You are not in any groups."));
      mine.groups.forEach(g => {
        const a = el("a", "g-side-row" + (String(g.id) === groupId ? " active" : "")); a.href = "/groups/" + g.id;
        const t = el("span", "g-side-name", g.name); t.title = g.name;
        if (g.verified) t.append(verifiedBadge());
        a.append(emblem(g.name, 28, g.icon), t); host.append(a);
      });
    } catch (e) { host.append(el("p", "empty-note", e.status === 401 ? "Log in to see your groups." : "Could not load your groups.")); }
  }

  /* ---------- group lists ---------- */
  function listView(groups, empty) {
    main.replaceChildren();
    if (!groups.length) { main.append(el("p", "center-note", empty)); return; }
    const list = el("div", "g-list");
    groups.forEach(g => {
      const a = el("a", "g-row"); a.href = "/groups/" + g.id;
      const info = el("div", "g-row-info");
      const title = el("b", "", g.name); if (g.verified) title.append(verifiedBadge());
      info.append(title, el("div", "g-sub", plural(g.members, "member") + " \u00B7 Owner: " + g.owner));
      if (g.description) info.append(el("div", "g-desc", g.description.length > 140 ? g.description.slice(0, 140) + "\u2026" : g.description));
      a.append(emblem(g.name, 56, g.icon), info); list.append(a);
    });
    main.append(list);
  }
  async function search(q) {
    try {
      const d = await api("/api/groups/search?q=" + encodeURIComponent(q));
      listView(d.groups, q ? "No groups found for \u201C" + q + "\u201D." : "No groups exist yet. Be the first to create one!");
      main.prepend(el("h3", "g-head", q ? "Results for \u201C" + q + "\u201D" : "Newest Groups"));
    } catch (e) { note(e.message); }
  }

  /* ---------- one group ---------- */
  async function groupView(id) {
    let g;
    try { g = (await api("/api/groups/" + id)).group; } catch (e) { note(e.message); return; }
    document.title = g.name + " | AGLET";
    main.replaceChildren();
    const head = el("div", "g-page-head");
    const info = el("div", "g-page-info");
    const h2 = el("h2", "g-page-title", g.name); if (g.verified) { const v = verifiedBadge(); v.style.width = v.style.height = "24px"; h2.append(v); }
    info.append(h2, el("div", "g-sub", "Owned by " + g.owner + " \u00B7 Created " + fmtDate(g.created)), el("div", "g-sub", plural(g.members, "member")));
    head.append(emblem(g.name, 96, g.icon), info);
    main.append(head);
    const msg = el("div", "g-msg"); msg.hidden = true;
    const say = (t, bad) => { msg.textContent = t; msg.className = "g-msg" + (bad ? " bad" : ""); msg.hidden = !t; };
    const acts = el("div", "g-actions");
    const act = (label, cls, fn) => { const b = el("button", "btn " + cls, label); b.type = "button"; b.addEventListener("click", async () => { b.disabled = true; try { await fn(); } catch (e) { say(e.message, true); b.disabled = false; } }); acts.append(b); };
    if (!g.me.member) act("Join Group", "btn-buy", async () => {
      if (!window.currentUser) { location.href = "/"; return; }
      await api("/api/groups/join", {id: g.id}); await loadSide(); groupView(id);
    });
    else if (g.me.role !== "Owner") act("Leave Group", "btn-box", async () => { await api("/api/groups/leave", {id: g.id}); await loadSide(); groupView(id); });
    if (g.me.canDelete) act("Delete Group", "btn-cancel", async () => {
      if (!confirm("Delete \u201C" + g.name + "\u201D? This removes the group for everyone.")) throw new Error("");
      await api("/api/groups/delete", {id: g.id}); location.href = "/groups";
    });
    main.append(acts, msg);
    if (g.iconPending && g.me.role === "Owner") main.append(el("div", "g-msg", "Your group icon is waiting for admin approval. It will show once it is approved."));
    const about = el("section", "g-section"); about.append(el("h3", "g-head", "About"), el("p", "g-about", g.description || "This group has no description."));
    const members = el("section", "g-section"); members.append(el("h3", "g-head", "Members (" + g.members + ")"));
    const grid = el("div", "g-members");
    g.membersList.forEach(m => { const c = el("div", "g-member"); c.append(el("b", "", m.username), el("span", "g-sub", m.role)); grid.append(c); });
    members.append(grid);
    main.append(about, members);
  }

  /* ---------- create form ---------- */
  async function createView() {
    document.title = "Create Group | AGLET";
    main.replaceChildren();
    main.append(el("h2", "g-page-title", "Create a Group"));
    let info;
    try { info = await api("/api/groups/mine"); }
    catch (e) { main.append(el("p", "center-note", e.status === 401 ? "Log in to create a group." : e.message)); return; }
    if (window.currentUser && window.currentUser.guest) { main.append(el("p", "center-note", "Sign up for a free account to create a group.")); return; }
    if (!info.tier) {
      const box = el("div", "g-msg bad"); box.append("You need Builders Club to create groups. ");
      const a = el("a", "", "Upgrade now"); a.href = "/upgrades"; box.append(a, "."); main.append(box); return;
    }
    const owned = info.groups.filter(g => g.role === "Owner").length;
    main.append(el("p", "g-sub", (info.cost ? "Creating a group costs " + info.cost + " Robux. " : "Creating a group is free for members. ") + "You own " + owned + " of " + info.createLimit + " groups your membership allows."));
    const form = el("form", "g-form"); form.autocomplete = "off";
    const nameIn = el("input", "inputTextStyle g-input"); nameIn.maxLength = 50; nameIn.required = true; nameIn.placeholder = "Group name"; nameIn.id = "gName";
    const descIn = el("textarea", "inputTextStyle g-input g-textarea"); descIn.maxLength = 1000; descIn.rows = 6; descIn.placeholder = "Description (optional)"; descIn.id = "gDesc";
    // Group icon: PNG or JPG up to 1 MB, previewed before buying.
    const iconIn = el("input", "g-file"); iconIn.type = "file"; iconIn.accept = "image/png,image/jpeg"; iconIn.id = "gIcon";
    const preview = el("div", "g-icon-preview"); preview.append(emblem("?", 96)); 
    const iconHint = el("div", "g-sub", "Optional. PNG or JPG, up to 1 MB. An admin has to approve it before it shows.");
    let iconData = "";
    iconIn.addEventListener("change", () => {
      iconData = ""; msg.hidden = true;
      const f = iconIn.files[0];
      if (!f) { preview.replaceChildren(emblem("?", 96)); return; }
      if (!/^image\/(png|jpeg)$/.test(f.type)) { iconIn.value = ""; preview.replaceChildren(emblem("?", 96)); msg.textContent = "The group icon must be a PNG or JPG image."; msg.className = "g-msg bad"; msg.hidden = false; return; }
      if (f.size > 1024 * 1024) { iconIn.value = ""; preview.replaceChildren(emblem("?", 96)); msg.textContent = "Group icons can be up to 1 MB."; msg.className = "g-msg bad"; msg.hidden = false; return; }
      const reader = new FileReader();
      reader.onload = () => { const url = String(reader.result); iconData = url.slice(url.indexOf(",") + 1); preview.replaceChildren(emblem(nameIn.value || "?", 96, url)); };
      reader.readAsDataURL(f);
    });
    const lab = (t, f) => { const l = el("label", "g-label", t); l.htmlFor = f; return l; };
    const msg = el("div", "g-msg"); msg.hidden = true;
    const row = el("div", "g-actions");
    const go = el("button", "btn btn-buy", (info.cost ? "Buy for " + info.cost + " Robux" : "Create group")); go.type = "submit";
    const cancel = el("a", "btn btn-cancel", "Cancel"); cancel.href = "/groups";
    row.append(go, cancel);
    form.append(lab("Name", "gName"), nameIn, lab("Description", "gDesc"), descIn, lab("Group Icon", "gIcon"), preview, iconIn, iconHint, msg, row);
    form.addEventListener("submit", async e => {
      e.preventDefault(); go.disabled = true; msg.hidden = true;
      try {
        const d = await api("/api/groups/create", {name: nameIn.value, description: descIn.value, icon: iconData});
        refreshBalance(); location.href = "/groups/" + d.id;
      } catch (err) { msg.textContent = err.message; msg.className = "g-msg bad"; msg.hidden = false; go.disabled = false; }
    });
    main.append(form);
  }

  $("gSearch").addEventListener("submit", e => { e.preventDefault(); if (path !== "/groups") { location.href = "/groups?q=" + encodeURIComponent($("gQuery").value.trim()); return; } search($("gQuery").value.trim()); });
  loadSide();
  if (path === "/groups/create") createView();
  else if (groupId) groupView(groupId);
  else { const q = new URLSearchParams(location.search).get("q") || ""; $("gQuery").value = q; search(q); }
})();
