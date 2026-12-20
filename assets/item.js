(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const fmt = n => Number(n || 0).toLocaleString();
  const id = (location.pathname.match(/^\/catalog\/(\d+)/) || [])[1];

  function show(it) {
    document.title = it.name + " | AGLET";
    $("itemName").textContent = it.name;
    const crumbs = $("itemCrumbs");
    if (it.category) { const s = el("span"); const a = el("a", "", it.category); a.href = "/catalog?category=" + encodeURIComponent(it.category); s.append(a); crumbs.append(s); }
    if (it.subCategory) { const s = el("span"); const a = el("a", "", it.subCategory); a.href = "/catalog?category=" + encodeURIComponent(it.category) + "&subCategory=" + encodeURIComponent(it.subCategory); s.append(a); crumbs.append(s); }
    const by = $("itemBy"); by.append("By ");
    by.append(it.creatorName || "AGLET");
    if (window.decorateName) window.decorateName(by, it.creatorName);

    if (it.imageUrl) { const img = $("itemImage"); img.src = it.imageUrl; img.alt = it.name; img.hidden = false; img.onerror = () => { img.hidden = true; }; }
    const r = (it.itemRestrictions || []).includes("LimitedUnique") ? "limited-unique" : (it.itemRestrictions || []).includes("Limited") ? "limited" : "";
    if (r) { const ic = $("itemLimited"); ic.src = "/assets/icons/" + r + ".svg"; ic.alt = r === "limited" ? "Limited" : "Limited Unique"; ic.hidden = false; }

    const box = $("itemPriceBox");
    const buy = $("itemBuy"), row = buy.parentNode;
    const robux = it.price || 0, tix = it.priceTickets || 0;
    const post = (url, body) => fetch(url, {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
      .then(async res => { const d = await res.json().catch(() => ({})); if (!res.ok) throw new Error(d.error || "Request failed."); return d; });
    const notice = el("div", "item-notice"); notice.hidden = true; row.after(notice);
    const say = (text, bad) => { notice.textContent = text; notice.className = "item-notice" + (bad ? " bad" : ""); notice.hidden = !text; };
    const priceLine = (kind, val) => { const line = el("div", "price-line " + kind); const ic = el("span", "cur"); ic.style.setProperty("--icon", "url(/assets/icons/" + kind + ".svg)"); line.append(ic, el("span", "", fmt(val))); box.append(line); };
    box.classList.add("multi");
    const forSale = it.isForSale !== false;
    if (!forSale) box.append(el("span", "off", "Offsale"));
    else if (robux || tix) { if (robux) priceLine("robux", robux); if (tix) priceLine("tix", tix); }
    else box.append(el("span", "free", "Free"));

    const buttons = [];
    const mkBuy = (label, currency, cost) => {
      const b = buttons.length ? el("button", "btn btn-buy item-buy") : buy; b.type = "button"; b.textContent = label; b.hidden = false;
      b.addEventListener("click", async () => {
        if (!window.currentUser) { location.href = "/"; return; }
        const what = cost ? fmt(cost) + (currency === "tix" ? " Tix" : " Robux") : "free";
        if (!confirm("Buy " + it.name + " for " + what + "?")) return;
        b.disabled = true; say("");
        try {
          const d = await post("/api/buy", {id: it.id, currency});
          if (window.currentUser) { window.currentUser.robux = d.robux; window.currentUser.tix = d.tix; window.setBalances(window.currentUser); }
          owned = {serial: d.serial};
          if (d.remaining != null) { const rem = $("itemRemaining"); rem.textContent = fmt(d.remaining) + " remaining"; rem.hidden = false; }
          say("You now own this item" + (d.serial ? " (serial #" + d.serial + ")" : "") + ".");
          showOwned();
        } catch (e) { say(e.message, true); b.disabled = false; }
      });
      if (buttons.length) row.append(b); buttons.push(b);
    };
    if (!forSale) buy.hidden = true;
    else if (!robux && !tix) mkBuy("Get", "robux", 0);
    else { if (robux) mkBuy(tix ? "Buy with Robux" : "Buy", "robux", robux); if (tix) mkBuy(robux ? "Buy with Tix" : "Buy", "tix", tix); }

    let owned = null, wearBtn = null;
    const refreshWear = async () => {
      const d = await fetch("/api/avatar", {credentials: "same-origin"}).then(r => r.ok ? r.json() : {}).catch(() => ({}));
      const worn = d.state && (d.state.worn || []).map(Number).includes(Number(it.id));
      wearBtn.textContent = worn ? "Take Off" : "Wear"; wearBtn.dataset.worn = worn ? "1" : "";
    };
    function showOwned() {
      buttons.forEach(b => { b.hidden = true; });
      if (wearBtn || it.category === "Audio") return;
      wearBtn = el("button", "btn btn-buy item-buy", "Wear"); wearBtn.type = "button"; row.append(wearBtn);
      wearBtn.addEventListener("click", async () => {
        const putOn = !wearBtn.dataset.worn; wearBtn.disabled = true; say("");
        try {
          await post("/api/wear", {id: it.id, wear: putOn});
          say("Updating your avatar...");
          const d = await post("/api/render", {});
          if (window.setAvatarRender) { window.setAvatarRender(""); window.setAvatarRender(d.render); }
          if (window.setAvatarHead && d.head) { window.setAvatarHead(""); window.setAvatarHead(d.head); }
          say(putOn ? "Now wearing this item." : "Removed from your avatar.");
        } catch (e) { say(e.message, true); }
        await refreshWear(); wearBtn.disabled = false;
      });
      refreshWear();
    }
    const onUser = u => {
      if (!u || u.guest) return;
      fetch("/api/inventory", {credentials: "same-origin"}).then(r => r.ok ? r.json() : {items: []}).then(d => {
        const mine = (d.items || []).find(x => x.id === it.id);
        if (mine) { owned = mine; say("You own this item" + (mine.serial ? " (serial #" + mine.serial + ")" : "") + "."); showOwned(); }
      }).catch(() => {});
    };
    if (window.currentUser) onUser(window.currentUser); else document.addEventListener("aglet:user", e => onUser(e.detail), {once: true});

    if (r === "limited-unique" && it.unitsAvailableForConsumption != null) {
      const rem = $("itemRemaining"); rem.textContent = fmt(it.unitsAvailableForConsumption) + " remaining"; rem.hidden = false;
    }

    const rows = [["Item #", it.num != null ? String(it.num) : ""], ["Type", [it.category, it.subCategory].filter(Boolean).join(" > ")],
      ["Genres", (it.genres || []).length ? it.genres.join(", ") : "All genres"],
      ["Created", it.createdAt ? new Date(it.createdAt).toLocaleDateString() : ""],
      ["Sales", it.saleCount != null ? fmt(it.saleCount) : ""]];
    if (it.priceTickets && it.price) rows.splice(1, 0, ["Tix price", fmt(it.priceTickets)]);
    const body = $("itemDetails");
    rows.filter(x => x[1]).forEach(([k, v]) => { const tr = el("tr"); tr.append(el("td", "", k), el("td", "", v)); body.append(tr); });
    if (it.audioUrl) { const au = el("audio"); au.controls = true; au.src = it.audioUrl; au.style.cssText = "display:block;margin:10px 0;max-width:100%"; $("itemRemaining").after(au); }
    $("itemDesc").textContent = it.description || "No description.";
    $("itemMain").hidden = false;
  }

  fetch("/assets/catalog.json", {cache: "no-store"})
    .then(r => r.json())
    .then(list => { const it = Array.isArray(list) && list.find(i => String(i.num) === id) || list.find(i => String(i.id) === id); if (it) show(it); else $("itemMissing").hidden = false; })
    .catch(() => { $("itemMissing").hidden = false; });
})();
