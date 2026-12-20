(() => {
  "use strict";
  // Trades page. Data lives in assets/trades.json (empty until real data is connected):
  //   { id, type: "inbound"|"outbound"|"completed"|"inactive", status, created (ISO), expiration (ISO),
  //     user: { name, displayName, imageUrl },
  //     give:    { items: [{ id, name, imageUrl, serialNumber, recentAveragePrice, originalPrice }], robux },
  //     receive: { items: [...], robux } }
  // Accept / Decline / Cancel only change this page's in-memory list; nothing is sent anywhere.
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const fmt = n => Number(n || 0).toLocaleString();
  const date = iso => { const d = new Date(iso); return isNaN(d) ? "" : `${d.getMonth() + 1}/${d.getDate()}/${String(d.getFullYear()).slice(-2)}`; };
  const itemValue = i => Number(i?.recentAveragePrice || i?.originalPrice || 0);
  const offerValue = o => (o?.items || []).reduce((s, i) => s + itemValue(i), 0) + Number(o?.robux || 0);

  let trades = [];
  let type = "inbound";
  let selectedId = null;
  let message = "";

  const rows = () => trades.filter(t => t.type === type);
  const selected = () => trades.find(t => t.id === selectedId) || null;
  const open = t => t && (t.status === "Open" || t.status === "Countered");

  function rb(value, total) { return el("span", "rb" + (total ? " total" : ""), fmt(value)); }

  function renderList() {
    const host = $("tradeList"); host.replaceChildren();
    const list = rows();
    if (!list.length) host.append(el("div", "trade-empty", "No trades found."));
    list.forEach(t => {
      const b = el("button", "trade-row" + (t.id === selectedId ? " selected" : "")); b.type = "button";
      const av = el("span", "trade-avatar");
      if (t.user?.imageUrl) { const img = el("img"); img.src = t.user.imageUrl; img.alt = ""; img.onerror = () => img.remove(); av.append(img); }
      else av.textContent = (t.user?.displayName || t.user?.name || "?").charAt(0).toUpperCase();
      const mid = el("span"); mid.append(el("span", "trade-row-name", t.user?.displayName || t.user?.name || "Unknown"), el("span", "trade-row-status", t.status || "Open"));
      b.append(av, mid, el("span", "trade-row-date", date(t.created)));
      b.addEventListener("click", () => { selectedId = t.id; message = ""; render(); });
      host.append(b);
    });
  }

  function offerSection(title, offer, divider) {
    const s = el("section", "trade-section" + (divider ? " divider" : ""));
    s.append(el("h2", "", title));
    const grid = el("div", "trade-items");
    (offer?.items || []).forEach(i => {
      const c = el("div", "trade-item");
      const th = el("div", "trade-thumb");
      if (i.imageUrl) { const img = el("img"); img.src = i.imageUrl; img.alt = i.name || ""; img.onerror = () => img.remove(); th.append(img); }
      if (i.serialNumber || i.serial) th.append(el("span", "trade-serial", "#" + (i.serialNumber || i.serial)));
      const v = el("div", "trade-item-value"); v.append(rb(itemValue(i)));
      c.append(th, el("div", "trade-item-name", i.name || ""), v);
      grid.append(c);
    });
    if (Number(offer?.robux) > 0) grid.append(el("div", "trade-robux-line", "Robux: " + fmt(offer.robux)));
    s.append(grid);
    const tot = el("div", "trade-total"); const tv = el("span"); tv.append(rb(offerValue(offer), true));
    tot.append(el("span", "", "Total Value:"), tv);
    s.append(tot);
    return s;
  }

  function renderDetails() {
    const host = $("tradeDetails"); host.replaceChildren();
    const t = selected();
    const partner = t?.user;
    host.append(el("h1", "trade-detail-title", partner ? "Trade with " + (partner.displayName || partner.name) : "Trade Details"));
    if (!t) { host.append(el("div", "trade-empty", rows().length ? "Select a trade to view its details." : "Select a trade type.")); return; }
    if (t.expiration) host.append(el("p", "trade-expires", "Expires on " + date(t.expiration)));
    host.append(offerSection("Items you will give", t.give), offerSection("Items you will receive", t.receive, true));
    const canAccept = open(t) && t.type === "inbound";
    const canEnd = open(t);
    if (canAccept || canEnd) {
      const act = el("div", "trade-actions");
      if (canAccept) {
        const a = el("button", "btn btn-continue", "Accept"); a.type = "button"; a.addEventListener("click", () => $("acceptDlg").showModal());
        const c = el("button", "btn btn-cancel", "Counter"); c.type = "button";
        c.addEventListener("click", () => window.showPortalSection?.("Counter Trade", "Counter offers are not connected in this local demo."));
        act.append(a, c);
      }
      const d = el("button", "btn btn-cancel", canAccept ? "Decline" : "Cancel"); d.type = "button";
      d.addEventListener("click", () => canAccept ? $("declineDlg").showModal() : finish("inactive", "Cancelled", "Trade cancelled."));
      act.append(d); host.append(act);
    }
    if (message) host.append(el("div", "trade-feedback", message));
  }

  function finish(newType, status, text) {
    const t = selected(); if (!t) return;
    t.type = newType; t.status = status;
    selectedId = null; message = text; render();
  }
  function render() { renderList(); renderDetails(); }

  function init() {
    const sel = $("tradeType");
    sel.addEventListener("change", () => { type = sel.value; selectedId = null; message = ""; const r = rows(); if (r.length) selectedId = r[0].id; render(); });
    $("acceptYes").addEventListener("click", () => { $("acceptDlg").close(); finish("completed", "Completed", "Successfully accepted. (Local demo: nothing was sent to a server.)"); });
    $("acceptNo").addEventListener("click", () => $("acceptDlg").close());
    $("declineYes").addEventListener("click", () => { $("declineDlg").close(); finish("inactive", "Declined", "Successfully declined trade."); });
    $("declineNo").addEventListener("click", () => $("declineDlg").close());
    const first = rows()[0]; if (first) selectedId = first.id;
    render();
  }

  fetch("/assets/trades.json", { cache: "no-store" })
    .then(r => r.ok ? r.json() : [])
    .then(d => { trades = (Array.isArray(d) ? d : (Array.isArray(d?.data) ? d.data : [])).map(t => ({ type: "inbound", status: "Open", ...t })); })
    .catch(() => { trades = []; })
    .finally(init);
})();
