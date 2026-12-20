(() => {
  "use strict";
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const post = (url, body) => fetch(url, {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})
    .then(async r => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(d.error || "Something went wrong."); return d; });
  const page = location.pathname.replace(/\/$/, "");
  fetch("/api/me", {credentials: "same-origin"}).then(r => r.json()).then(({user}) => {
    if (!user) return;
    const free = !user.bc;               // "" = free account (guests included)
    const content = document.querySelector(".main .content, .main") || document.body;

    // sidebar link to the perks page
    const nav = document.querySelector(".side-nav");
    if (nav && !nav.querySelector('[href="/perks"]')) { const a = el("a", "nav-item"); a.href = "/perks"; a.append(el("span", "nav-icon"), el("span", "", "Perks")); nav.append(a); }

    // Free accounts: ads.  Members: none.
    if (free && page !== "/perks") {
      const ad = el("a", "ad-banner"); ad.href = "/upgrades";
      const img = el("img"); img.src = "/assets/upgrade/BuildersClubAd-728x90v3.jpg"; img.alt = "Advertisement: Builders Club";
      ad.append(img, el("small", "", "Advertisement - Builders Club members never see ads"));
      content.prepend(ad);
    }

    // Trade page: members only
    if (page === "/trades" || page === "/trade") {
      if (free) { const n = el("div", "perk-notice", "The Trade System is for Builders Club members. "); const a = el("a", "", "Upgrade now"); a.href = "/upgrades"; n.append(a); content.prepend(n); }
      else { const n = el("div", "perk-notice", "Send and answer Robux trades on the "); const a = el("a", "", "Perks page"); a.href = "/perks"; n.append(a, "."); content.prepend(n); }
    }

    // Create Game: really creates a place and enforces the Active Places limit, Mega Places and Paid Access
    if (page === "/create/game") {
      const form = document.getElementById("createForm"), err = document.getElementById("createError");
      if (form) {
        const acc = document.getElementById("tab-access") || form;
        const price = el("input", "inputTextStyle"); price.type = "number"; price.min = 0; price.placeholder = "Paid Access price in R$ (0 = free)";
        const mega = el("input"); mega.type = "checkbox"; mega.disabled = free;
        const ml = el("label", "check", free ? " Mega Place (Builders Club only)" : " Mega Place"); ml.prepend(mega);
        acc.append(el("label", "field", "Paid Access"), price, ml);
        document.addEventListener("submit", e => {
          if (e.target !== form) return;
          e.preventDefault(); e.stopImmediatePropagation();
          const name = document.getElementById("gameName").value.trim();
          if (name.length < 3) { err.textContent = "Game name must be between 3 and 100 characters."; return; }
          post("/api/perks/place", {name, description: document.getElementById("gameDescription").value, price: price.value, mega: mega.checked})
            .then(d => { err.style.color = "#1a6b2a"; err.textContent = "Created! You have " + d.places.length + " of " + d.cfg.places + " active places."; })
            .catch(x => { err.style.color = ""; err.textContent = x.message; });
        }, true);
      }
    }

    // Upload form: free accounts cannot set a price
    if (free && page === "/create") {
      new MutationObserver(() => document.querySelectorAll('input[placeholder^="Leave empty"]').forEach(i => { i.disabled = true; i.value = ""; i.placeholder = "Selling is for Builders Club members"; }))
        .observe(document.body, {childList: true, subtree: true});
    }
  }).catch(() => {});
})();
