(() => {
  "use strict";
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const api = (url, body) => fetch(url, body === undefined ? {credentials: "same-origin", cache: "no-store"} :
    {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
    .then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || "Something went wrong."); return d; });
  const fmt = n => Number(n || 0).toLocaleString();
  const page = location.pathname.replace(/\/$/, "");

  /* ---------- the /perks page ---------- */
  const body = document.getElementById("perksBody");
  if (body) {
    let S = null;
    const act = async (url, data, box) => {
      try { S = await api(url, data || {}); render(); } catch (e) { const m = box.querySelector(".perk-msg") || box.appendChild(el("div", "perk-msg")); m.className = "perk-msg bad"; m.textContent = e.message; }
    };
    const rowOf = (items) => { const r = el("div", "perk-row"); items.forEach(i => r.append(i)); return r; };
    const input = (ph, type, w) => { const i = el("input", "inputTextStyle"); i.placeholder = ph; if (type) i.type = type; if (w) i.style.width = w; return i; };
    const btn = (t, fn) => { const b = el("button", "btn btn-continue", t); b.type = "button"; b.addEventListener("click", fn); return b; };
    const small = (t, fn) => { const b = el("button", "btn btn-cancel", t); b.type = "button"; b.addEventListener("click", fn); return b; };
    const box = (title, ok, why) => { const b = el("section", "perk-box" + (ok ? "" : " locked")); b.append(el("h3", "", title)); if (!ok) b.append(el("p", "perk-lock", why + " Locked on your tier.")); b.append(el("div", "perk-msg")); return b; };
    const list = (rows, label, del) => { const l = el("div", "perk-list"); rows.forEach(r => { const d = el("div"); d.append(el("span", "", label(r))); if (del) d.append(del(r)); l.append(d); }); return l; };

    function render() {
      body.replaceChildren();
      const t = S.tier, cfg = S.cfg, names = ["Free Account", "Builders Club", "Turbo Builders Club", "Outrageous Builders Club"];
      body.append(el("p", "", "Your tier: " + names[t] + ". Robux: " + fmt(S.robux) + ". You get everything in your column; locked tools below tell you what to upgrade for."));
      const yn = v => v ? "Yes" : "No";
      const rows = [
        ["Active Places", k => k.places], ["Daily ROBUX", k => k.daily ? k.daily + " R$" : "None"], ["Paid Access Revenue", k => k.cut + "%"],
        ["Sell Stuff", k => yn(k.sell)], ["See Ads", k => yn(k.ads)], ["Virtual Hat", k => k.hat ? "Yes" : "None"], ["Bonus Gear Item", k => yn(k.gear)],
        ["Create Badges", k => yn(k.badges)], ["BC Beta Features", k => yn(k.beta)], ["Personal Servers", k => yn(k.servers)],
        ["Trade System", k => yn(k.trade)], ["Mega Places", k => yn(k.mega)]];
      const tbl = el("table", "perks-grid"), head = el("tr"); head.append(el("th", "", "Benefits"));
      names.forEach((n, i) => head.append(el("th", i === t ? "mine" : "", n))); tbl.append(head);
      rows.forEach(([label, f]) => { const tr = el("tr"); tr.append(el("td", "", label)); [0, 1, 2, 3].forEach(i => tr.append(el("td", i === t ? "mine" : "", String(f(S.tiers[i]))))); tbl.append(tr); });
      body.append(tbl);

      // Active places + paid access + mega
      let b = box("Places (" + S.places.length + " / " + cfg.places + ")", true);
      const pn = input("Place name"), pp = input("Paid Access price (R$, optional)", "number"), mg = el("input"); mg.type = "checkbox";
      const ml = el("label", "", " Mega Place"); ml.prepend(mg);
      if (!cfg.mega) { mg.disabled = true; ml.title = "Mega Places need Builders Club"; ml.append(" (BC+)"); }
      b.append(rowOf([pn, pp, ml, btn("Create place", () => act("/api/perks/place", {name: pn.value, price: pp.value, mega: mg.checked}, b))]));
      b.append(el("p", "", "Paid Access: you keep " + cfg.cut + "% of each sale."));
      b.append(list(S.places, p => p.name + (p.mega ? " [Mega]" : "") + (p.access_price ? " - " + fmt(p.access_price) + " R$" : ""), p => small("Delete", () => act("/api/perks/delete-places", {id: p.id}, b))));
      body.append(b);

      if (S.storePlaces.length) {
        b = box("Buy Paid Access", true);
        b.append(list(S.storePlaces, p => p.name + " by " + p.owner + " - " + fmt(p.access_price) + " R$",
          p => S.owned.includes(p.id) ? el("span", "", "Owned") : small("Buy", () => act("/api/perks/access", {place: p.id}, b))));
        body.append(b);
      }

      b = box("Sell Stuff", cfg.sell, "Only Builders Club members can sell.");
      b.append(el("p", "", cfg.sell ? "Open Create and upload a shirt, pants or T-shirt with a price." : "Free accounts can upload items but cannot put a price on them."));
      const lnk = el("a", "btn btn-continue", "Go to Create"); lnk.href = "/create?View=11"; b.append(lnk); body.append(b);

      b = box("Virtual Hat and Bonus Gear", cfg.hat, "The hat is a membership gift.");
      [["hat", "Builders Club Hat", cfg.hat, "Needs Builders Club."], ["gear", "Bonus Gear Item", cfg.gear, "Needs Turbo Builders Club."]].forEach(([k, n, ok, why]) => {
        const r = el("div", "perk-row"); r.append(el("span", "", n + ": "));
        if (S.claimed.includes(k)) r.append(el("span", "", "In your inventory"));
        else if (!ok) r.append(el("span", "perk-lock", why));
        else r.append(btn("Claim", () => act("/api/perks/claim", {perk: k}, b)));
        b.append(r);
      });
      body.append(b);

      b = box("Badges", cfg.badges, "Only Builders Club members can create badges.");
      if (cfg.badges) { const bn = input("Badge name"); b.append(rowOf([bn, btn("Create badge", () => act("/api/perks/badge", {name: bn.value}, b))])); }
      b.append(list(S.badges, x => x.name, x => small("Delete", () => act("/api/perks/delete-badges", {id: x.id}, b)))); body.append(b);

      b = box("Personal Servers", cfg.servers, "Personal Servers are for Builders Club members.");
      if (cfg.servers) { const sel = el("select", "inputTextStyle"); S.places.forEach(p => sel.append(new Option(p.name, p.id))); const sn = input("Server name");
        b.append(rowOf([sel, sn, btn("Create server", () => act("/api/perks/server", {place: sel.value, name: sn.value}, b))])); }
      b.append(list(S.servers, x => x.name + " (" + x.place + ")", x => small("Delete", () => act("/api/perks/delete-servers", {id: x.id}, b)))); body.append(b);

      b = box("BC Beta Features", cfg.beta, "Beta features are for Builders Club members.");
      S.beta.forEach(f => { const l = el("label", "", " " + f), c = el("input"); c.type = "checkbox"; c.checked = S.betaOn.includes(f); c.disabled = !cfg.beta;
        c.addEventListener("change", () => act("/api/perks/beta", {feature: f}, b)); l.prepend(c); b.append(el("div", "", "")); b.lastChild.append(l); });
      body.append(b);

      b = box("Trade System", cfg.trade, "Only Builders Club members can trade.");
      if (cfg.trade) { const to = input("Username"), g = input("You give (R$)", "number"), a = input("You ask (R$)", "number");
        b.append(rowOf([to, g, a, btn("Send trade", () => act("/api/perks/trade", {to: to.value, give: g.value, ask: a.value}, b))])); }
      b.append(list(S.trades, x => "#" + x.id + " " + x.from_name + " gives " + fmt(x.give) + ", asks " + fmt(x.ask) + " from " + x.to_name + " [" + x.status + "]",
        x => { const w = el("span"); if (x.status === "open" && cfg.trade) { if (x.to_name === (window.currentUser || {}).username) { w.append(small("Accept", () => act("/api/perks/trade-reply", {id: x.id, action: "accept"}, b)), small("Decline", () => act("/api/perks/trade-reply", {id: x.id, action: "decline"}, b))); } else w.append(small("Cancel", () => act("/api/perks/trade-reply", {id: x.id, action: "cancel"}, b))); } return w; }));
      body.append(b);

      b = box("Groups", true); b.append(el("p", "", "Create up to " + ({0: 0, 1: 10, 2: 20, 3: 100})[t] + " groups, join up to " + ({0: 5, 1: 10, 2: 20, 3: 100})[t] + "."));
      const g = el("a", "btn btn-continue", "Go to Groups"); g.href = "/groups"; b.append(g); body.append(b);
    }
    api("/api/perks").then(d => { S = d; render(); }).catch(e => body.append(el("p", "perk-msg bad", e.message)));
    api("/api/me").then(d => { window.currentUser = d.user; if (S) render(); }).catch(() => {});
  }
})();
