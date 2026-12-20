(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const fmt = n => Number(n || 0).toLocaleString();
  const TERMS = [["1", "1 Month"], ["6", "6 Months"], ["12", "12 Months"], ["life", "Lifetime"]];
  const IMG = "/assets/upgrade/";
  let data = null, pending = null;

  const post = (url, body) => fetch(url, {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
    .then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || "Something went wrong."); return d; });
  const icon = (file, alt) => { const i = el("img", "up-icon"); i.src = IMG + file; i.alt = alt || ""; i.onerror = () => i.remove(); return i; };

  /* ---------- plan buttons ---------- */
  function drawPlans() {
    const host = $("upPlans"); host.replaceChildren();
    const cur = data.membership || {type: 0};
    Object.keys(data.plans).forEach(t => {
      const tier = Number(t), plan = data.plans[t];
      const row = el("div", "up-row tier" + tier);
      row.append(el("h2", "up-title", plan.name));
      const btns = el("div", "up-btns");
      TERMS.forEach(([term, label]) => {
        const price = plan.prices[term];
        const b = el("button", "up-plan"); b.type = "button";
        const pr = el("span", "up-price", fmt(price) + " R$");
        b.append(el("span", "up-term", label), pr);
        const blocked = cur.type > tier || (cur.type === tier && cur.lifetime);
        if (blocked) { b.disabled = true; b.title = cur.type > tier ? "You already have a higher membership." : "You already have a lifetime " + plan.name + "."; }
        b.addEventListener("click", () => ask(tier, term, label));
        btns.append(b);
      });
      row.append(btns); host.append(row);
    });
  }

  function drawStatus(msg, bad) {
    const box = $("upStatus"); box.replaceChildren();
    const m = data.membership;
    if (!m) { box.append("Log in to buy Builders Club."); return; }
    if (m.type) {
      const when = m.lifetime ? "Lifetime" : "Expires " + new Date(m.expires * 1000).toLocaleDateString(undefined, {year: "numeric", month: "short", day: "numeric"});
      box.append(el("b", "", "Your membership: " + m.name), " \u00B7 " + when);
    } else box.append("You don\u2019t have a membership yet." + (data.bonusAvailable ? " Your first purchase includes a " + data.signingBonus + " Robux signing bonus!" : ""));
    box.append(el("div", "up-balance", "Your balance: " + fmt(data.robux) + " Robux"));
    if (msg) box.append(el("div", "up-msg" + (bad ? " bad" : ""), msg));
  }

  /* ---------- benefits table ---------- */
  function drawTable() {
    const P = data.plans, yes = "Yes", no = "No";
    const thead = $("upHead"); thead.replaceChildren();
    const hr = el("tr"); hr.append(el("th"), el("th", "LeftText", "Benefits"), el("th", "leftBorder", "Free Account"));
    ["1", "2", "3"].forEach((t, i) => hr.append(el("th", "leftBorder" + (i === 0 ? " BCColumn" : ""), P[t].name)));
    thead.append(hr);
    const all = v => [v, v, v];
    const per = fn => ["1", "2", "3"].map(fn);
    const rows = [
      ["maps_icon.png", "Active Places", "1", ["10", "25", "100"]],
      ["money_icon.png", "Daily ROBUX", "None", per(t => P[t].daily + " R$")],
      ["paid-games-icon.png", "Paid Access Revenue", "10%", all("70%")],
      ["shirt_icon.png", "Sell Stuff", no, all(yes)],
      ["ads_icon.png", "See Ads", yes, all(no)],
      ["bc_icon.png", "Virtual Hat", "None", [{img: "bc_icon.png"}, {img: "tbc_icon.png"}, {img: "obc_icon.png"}]],
      ["gear_icon.png", "Bonus Gear Item", no, [no, yes, yes]],
      ["money_icon.png", "Signing Bonus", "None", all(data.signingBonus + " R$ for initial purchase")],
      ["groups_icon.png", "Create Groups", no, per(t => "Yes (" + data.createLimit[t] + ")")],
      ["groups_icon.png", "Join Groups", "Yes (" + data.joinLimit[0] + ")", per(t => "Yes (" + data.joinLimit[t] + ")")],
      ["badges_icon.png", "Create Badges", no, all(yes)],
      ["beta_icon.png", "BC Beta Features", no, all(yes)],
      ["personalserver_icon.png", "Personal Servers", no, all(yes)],
      ["tradesystem_icon.png", "Trade System", no, all(yes)],
      ["MegaPlace.png", "Mega Places", no, all(yes)]
    ];
    const body = $("upBody"); body.replaceChildren();
    rows.forEach(([ic, label, free, tiers], n) => {
      const tr = el("tr", n % 2 === 0 ? "odd" : "");
      const c0 = el("td"); c0.append(icon(ic, "")); tr.append(c0, el("td", "LeftText", label), el("td", "leftBorder", free));
      tiers.forEach((v, i) => {
        const td = el("td", "leftBorder" + (i === 0 ? " BCColumn" : ""));
        if (v && typeof v === "object") { const i = icon(v.img, yes); i.onerror = () => i.replaceWith(document.createTextNode(yes)); td.append(i); } else td.append(v);
        tr.append(td);
      });
      body.append(tr);
    });
  }

  /* ---------- buying ---------- */
  function ask(tier, term, label) {
    if (!data.membership || (window.currentUser && window.currentUser.guest)) { location.href = "/"; return; }
    const plan = data.plans[tier], price = plan.prices[term];
    pending = {tier, term};
    $("upConfirmTitle").textContent = "Buy " + plan.name;
    const lines = [label + " for " + fmt(price) + " Robux. You have " + fmt(data.robux) + " Robux."];
    if (data.bonusAvailable) lines.push("Your first purchase adds a " + data.signingBonus + " Robux signing bonus.");
    if (data.membership.type && data.membership.type !== tier) lines.push("This replaces your current " + data.membership.name + ".");
    $("upConfirmText").textContent = lines.join(" ");
    $("upConfirmYes").disabled = false;
    $("upConfirm").showModal();
  }
  $("upConfirmNo").addEventListener("click", () => $("upConfirm").close());
  $("upConfirmYes").addEventListener("click", async () => {
    if (!pending) return;
    $("upConfirmYes").disabled = true;
    let msg = "", bad = false;
    try {
      const r = await post("/api/membership/buy", {type: pending.tier, term: pending.term});
      msg = "Purchase complete! You are now a " + r.membership.name + " member." + (r.bonus ? " +" + r.bonus + " Robux signing bonus." : "");
    } catch (e) { msg = e.message; bad = true; }
    $("upConfirm").close();
    await load(msg, bad);
    fetch("/api/me", {credentials: "same-origin"}).then(r => r.json()).then(d => { if (d.user) { window.currentUser = d.user; window.setBalances && window.setBalances(d.user); } }).catch(() => {});
  });

  async function load(msg, bad) {
    try { data = await fetch("/api/membership", {credentials: "same-origin", cache: "no-store"}).then(r => r.json()); }
    catch { $("upStatus").textContent = "Could not load memberships."; return; }
    drawStatus(msg, bad); drawPlans(); drawTable();
  }
  load();
})();
