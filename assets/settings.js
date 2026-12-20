(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const api = (url, body) => fetch(url, body === undefined ? {credentials: "same-origin", cache: "no-store"} :
    {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
    .then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || "Something went wrong."); return d; });
  const fmt = t => new Date(t * 1000).toLocaleDateString(undefined, {year: "numeric", month: "long", day: "numeric"});
  const TABS = ["Account Info", "Security", "Billing"];
  let tab = TABS.includes(decodeURIComponent(location.hash.slice(1))) ? decodeURIComponent(location.hash.slice(1)) : TABS[0];
  let user = null;

  const tabs = $("setTabs"), body = $("setBody");
  TABS.forEach(t => {
    const b = el("button", "set-tab", t); b.type = "button"; b.setAttribute("role", "tab");
    b.addEventListener("click", () => { tab = t; history.replaceState(null, "", "#" + encodeURIComponent(t)); render(); });
    tabs.append(b);
  });
  const msgBox = () => { const m = el("div", "set-msg"); m.hidden = true; m.say = (t, bad) => { m.textContent = t; m.className = "set-msg" + (bad ? " bad" : ""); m.hidden = !t; }; return m; };
  const field = (form, label, type, id, autocomplete) => {
    const l = el("label", "", label); l.htmlFor = id;
    const i = el("input"); i.type = type; i.id = id; i.autocomplete = autocomplete || "off"; i.maxLength = 200;
    form.append(l, i); return i;
  };

  function accountInfo() {
    const box = el("section", "set-box"); box.append(el("h3", "set-sub", "Account Info"));
    const row = (label, value, extra) => { const r = el("div", "set-row"); r.append(el("span", "set-label", label), el("span", "set-val", value)); if (extra) r.append(extra); box.append(r); return r; };
    row("Username:", user.username);
    const pwSlot = el("div"); 
    const edit = el("button", "set-link", "Change"); edit.type = "button";
    row("Password:", "**********", edit);
    box.append(pwSlot);
    if (user.created) row("Member since:", fmt(user.created));
    edit.addEventListener("click", () => {
      if (pwSlot.firstChild) { pwSlot.replaceChildren(); return; }
      const form = el("form", "set-form"); form.autocomplete = "off";
      const cur = field(form, "Current password", "password", "pwCur", "current-password");
      const nw = field(form, "New password (8+ characters)", "password", "pwNew", "new-password");
      const again = field(form, "Confirm new password", "password", "pwAgain", "new-password");
      const m = msgBox(); const go = el("button", "btn btn-buy", "Change Password"); go.type = "submit";
      const cancel = el("button", "btn btn-cancel", "Cancel"); cancel.type = "button"; cancel.addEventListener("click", () => pwSlot.replaceChildren());
      const acts = el("div", "set-actions"); acts.append(go, cancel); form.append(m, acts);
      form.addEventListener("submit", async e => {
        e.preventDefault(); m.say("");
        if (nw.value !== again.value) { m.say("The new passwords do not match.", true); return; }
        go.disabled = true;
        try { await api("/api/settings/password", {current: cur.value, new: nw.value}); form.reset(); m.say("Password changed. Your other sessions were signed out."); }
        catch (err) { m.say(err.message, true); }
        go.disabled = false;
      });
      pwSlot.append(form); cur.focus();
    });

    const personal = el("section", "set-box"); personal.append(el("h3", "set-sub", "Personal"));
    const form = el("form", "set-form"); const l = el("label", "", "Gender"); l.htmlFor = "gender";
    const sel = el("select"); sel.id = "gender";
    [["unspecified", "Prefer not to say"], ["male", "Male"], ["female", "Female"]].forEach(([v, t]) => { const o = el("option", "", t); o.value = v; sel.append(o); });
    sel.value = user.gender || "unspecified";
    const m = msgBox(); const save = el("button", "btn btn-buy", "Save"); save.type = "submit";
    const acts = el("div", "set-actions"); acts.append(save); form.append(l, sel, m, acts);
    form.addEventListener("submit", async e => {
      e.preventDefault(); save.disabled = true; m.say("");
      try { await api("/api/settings/gender", {gender: sel.value}); user.gender = sel.value; m.say("Saved."); } catch (err) { m.say(err.message, true); }
      save.disabled = false;
    });
    personal.append(form);
    body.append(box, personal);
  }

  function security() {
    const box = el("section", "set-box"); box.append(el("h3", "set-sub", "Secure Sign Out"));
    box.append(el("p", "set-note", "Sign out of every other device and browser where you are logged in. You stay signed in here."));
    const m = msgBox(); const b = el("button", "btn btn-box", "Sign Out Of Other Sessions"); b.type = "button";
    b.addEventListener("click", async () => {
      b.disabled = true; m.say("");
      try { await api("/api/settings/signout-others", {}); m.say("Signed out of all other sessions."); } catch (err) { m.say(err.message, true); }
      b.disabled = false;
    });
    box.append(b, m); body.append(box);
  }

  async function billing() {
    const box = el("section", "set-box"); box.append(el("h3", "set-sub", "Builders Club"));
    body.append(box);
    try {
      const d = await api("/api/membership"); const mem = d.membership;
      const row = (a, v) => { const r = el("div", "set-row"); r.append(el("span", "set-label", a), el("span", "set-val", v)); box.append(r); };
      row("Membership:", mem && mem.type ? mem.name : "None (free account)");
      if (mem && mem.type) {
        row("Expires:", mem.lifetime ? "Never (lifetime)" : mem.expires ? fmt(mem.expires) : "-");
        const plan = d.plans[String(mem.type)]; if (plan) row("Daily Robux:", plan.daily + " R$");
      }
      row("Robux:", Number(d.robux || 0).toLocaleString());
      const a = el("a", "btn btn-buy", mem && mem.type ? "Change or Renew Membership" : "Upgrade Now"); a.href = "/upgrades"; const wrap = el("div", "set-actions"); wrap.append(a); box.append(wrap);
    } catch (err) { box.append(el("p", "set-note", err.message)); }
  }

  function render() {
    [...tabs.children].forEach(b => { const on = b.textContent === tab; b.classList.toggle("active", on); b.setAttribute("aria-selected", String(on)); });
    body.replaceChildren();
    if (tab === "Account Info") accountInfo(); else if (tab === "Security") security(); else billing();
  }

  fetch("/api/me", {credentials: "same-origin"}).then(r => r.json()).then(d => {
    user = d.user;
    if (!user) { location.href = "/"; return; }
    if (user.guest) { body.append(el("p", "set-note", "Sign up for a free account to use settings.")); return; }
    render();
  }).catch(() => body.append(el("p", "set-note", "Could not load your settings.")));
})();
