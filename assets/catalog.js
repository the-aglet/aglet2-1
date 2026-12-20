(() => {
  "use strict";
  // Catalog page logic (category tree, filters, sort, paging) over assets/catalog.json.
  // Item record fields (all optional except id and name):
  //   id, name, category, subCategory, genres[], creatorName, creatorType ("User"|"Group"),
  //   price (Robux), priceTickets, isForSale, isOnSale, createdAt (ISO), imageUrl (/assets/...),
  //   itemRestrictions ["Limited"|"LimitedUnique"], unitsAvailableForConsumption, lowestPrice,
  //   recentAveragePrice, saleCount, featured, owned
  const $ = id => document.getElementById(id);
  const LIMIT = 30;

  const CATEGORIES = [
    { name: "Featured", subs: [] },
    { name: "All", subs: [] },
    { name: "Collectibles", subs: ["Collect. Accessories", "Faces", "Gear"] },
    { name: "Clothing", subs: ["Shirts", "T-Shirts", "Pants", "Packages"] },
    { name: "Accessories", subs: ["Hats", "Hair", "Face", "Neck", "Shoulder", "Front", "Back", "Waist"] },
    { name: "Body Parts", subs: ["Heads", "Faces", "Torsos", "Left Arms", "Right Arms", "Left Legs", "Right Legs"] },
    { name: "Gear", subs: ["Building", "Explosive", "Melee", "Musical", "Navigation", "Powerup", "Ranged", "Social", "Transport"] },
    { name: "Animations", subs: ["Walk", "Run", "Fall", "Jump", "Swim", "Climb", "Idle", "Emotes"] }
  ];
  const GENRES = ["Adventure", "Building", "Comedy", "Fighting", "FPS", "Horror", "Medieval", "Military", "Naval", "RPG", "Sci-Fi", "Sports", "Town and City", "Western"];
  const SORTS = [
    ["relevance", "Relevance"], ["updated", "Recently Updated"],
    ["priceAsc", "Price (Low to High)"], ["priceDesc", "Price (High to Low)"],
    ["rapAsc", "RAP (Low to High)"], ["rapDesc", "RAP (High to Low)"]
  ];
  const norm = v => String(v ?? "").toLowerCase().replace(/[^a-z0-9]+/g, "");
  const findCat = v => CATEGORIES.find(c => norm(c.name) === norm(v));
  const findSub = (cat, v) => cat?.subs.find(s => norm(s) === norm(v));

  const params = new URLSearchParams(location.search);
  const state = {
    category: findCat(params.get("category"))?.name || "All",
    sub: "",
    keyword: (params.get("keyword") || "").trim(),
    genres: new Set(),
    creator: "all",       // all | aglet | name
    creatorName: "",
    creatorType: "",      // "" | User | Group
    currency: "any",      // any | robux | tickets
    priceMode: "any",     // any | range
    min: "", max: "",
    sort: "relevance",
    page: 1
  };
  state.sub = findSub(findCat(state.category), params.get("subCategory")) || "";
  let items = [];
  let openCat = state.category;

  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };
  const fmt = n => Number(n || 0).toLocaleString();
  const abbr = n => {
    n = Number(n || 0);
    if (n >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, "") + "B";
    if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M";
    if (n >= 1e4) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "K";
    return fmt(n);
  };
  const isLimited = i => (i.itemRestrictions || []).some(r => r === "Limited" || r === "LimitedUnique");

  /* ---------- filtering ---------- */
  function visible() {
    const kw = state.keyword.toLowerCase();
    let list = items.filter(i => {
      if (state.category === "Featured") { if (!i.featured) return false; }
      else if (state.category !== "All" && norm(i.category) !== norm(state.category)) return false;
      if (state.sub && norm(i.subCategory) !== norm(state.sub)) return false;
      if (kw && !String(i.name || "").toLowerCase().includes(kw)) return false;
      if (state.genres.size && !(i.genres || []).some(g => [...state.genres].some(x => norm(x) === norm(g)))) return false;
      const by = String(i.creatorName || "").toLowerCase();
      if (state.creator === "aglet" && by && by !== "aglet") return false;
      if (state.creator === "name" && state.creatorName && by !== state.creatorName.toLowerCase()) return false;
      if (state.creatorType && String(i.creatorType || "").toLowerCase() !== state.creatorType.toLowerCase()) return false;
      const rb = i.price ?? i.lowestPrice, tx = i.priceTickets;
      if (state.currency === "robux" && !(rb > 0)) return false;
      if (state.currency === "tickets" && !(tx > 0)) return false;
      if (state.priceMode === "range") {
        const p = state.currency === "tickets" ? tx : rb;
        if (p == null) return false;
        if (state.min !== "" && p < Number(state.min)) return false;
        if (state.max !== "" && p > Number(state.max)) return false;
      }
      return true;
    });
    const price = i => i.price ?? i.lowestPrice ?? Infinity;
    const rap = i => i.recentAveragePrice ?? 0;
    const sorters = {
      relevance: null,
      updated: (a, b) => new Date(b.createdAt || 0) - new Date(a.createdAt || 0),
      priceAsc: (a, b) => price(a) - price(b),
      priceDesc: (a, b) => (price(b) === Infinity ? -1 : price(b)) - (price(a) === Infinity ? -1 : price(a)),
      rapAsc: (a, b) => rap(a) - rap(b),
      rapDesc: (a, b) => rap(b) - rap(a)
    };
    if (sorters[state.sort]) list = [...list].sort(sorters[state.sort]);
    return list;
  }

  /* ---------- rendering ---------- */
  function renderNav() {
    const host = $("catNav"); host.replaceChildren();
    CATEGORIES.forEach(cat => {
      const wrap = el("div", "cat-item" + (openCat === cat.name ? " open" : ""));
      const b = el("button", "cat-link" + (state.category === cat.name && !state.sub ? " current" : "") + (openCat === cat.name ? " open" : ""));
      b.type = "button";
      b.append(el("span", "", cat.name));
      if (cat.subs.length) b.append(el("span", "pm", openCat === cat.name ? "\u2212" : "+"));
      b.addEventListener("click", () => {
        if (!cat.subs.length) { state.category = cat.name; state.sub = ""; openCat = cat.name; state.page = 1; closeNavMobile(); update(); return; }
        if (openCat === cat.name && state.category !== cat.name) { openCat = ""; }
        else { openCat = cat.name; state.category = cat.name; state.sub = ""; state.page = 1; }
        update();
      });
      wrap.append(b);
      if (cat.subs.length) {
        const list = el("div", "sub-list");
        cat.subs.forEach(sub => {
          const sb = el("button", "sub-link" + (state.category === cat.name && state.sub === sub ? " current" : ""), sub);
          sb.type = "button";
          sb.addEventListener("click", () => { state.category = cat.name; state.sub = sub; openCat = cat.name; state.page = 1; closeNavMobile(); update(); });
          list.append(sb);
        });
        wrap.append(list);
      }
      host.append(wrap);
    });
  }

  function renderFilters() {
    const host = $("genreList"); host.replaceChildren();
    GENRES.forEach(g => {
      const row = el("div", "genre-opt");
      const cb = el("input"); cb.type = "checkbox"; cb.id = "genre-" + norm(g); cb.checked = state.genres.has(g);
      cb.addEventListener("change", () => { cb.checked ? state.genres.add(g) : state.genres.delete(g); state.page = 1; update(false); });
      const lb = el("label", "", g); lb.htmlFor = cb.id;
      row.append(cb, lb); host.append(row);
    });
  }

  function priceNode(i) {
    const box = el("div", "item-price");
    const cur = (kind, val) => {
      box.classList.add(kind);
      const ic = el("span", "cur"); ic.style.setProperty("--icon", `url(/assets/icons/${kind}.svg)`);
      box.append(ic, el("span", "", abbr(val)));
    };
    if (i.isOnSale) { box.append(el("span", "sales-k", "Sales"), el("span", "", abbr(i.saleCount || 0))); return box; }
    if (i.isForSale === false && !isLimited(i)) { box.append(el("span", "off", "Offsale")); return box; }
    const rb = i.lowestPrice && !isLimited(i) ? i.lowestPrice : (i.price ?? i.lowestPrice);
    if (rb) cur("robux", rb);
    else if (i.priceTickets) cur("tix", i.priceTickets);
    else box.append(el("span", "free", "Free"));
    return box;
  }

  function card(i) {
    const wrap = el("div", "item-card-wrap");
    const a = el("a", "item-card");
    a.href = `/catalog/${encodeURIComponent(i.num ?? i.id)}/${encodeURIComponent(i.name || "")}`;
    const th = el("div", "item-thumb");
    if (i.imageUrl) { const img = el("img"); img.src = i.imageUrl; img.alt = i.name || ""; img.loading = "lazy"; img.onerror = () => img.remove(); th.append(img); }
    const badges = el("div", "item-badges");
    if (i.isOnSale) badges.append(el("div", "badge-sale", "Sale"));
    if (i.createdAt && Date.now() - new Date(i.createdAt) < 3 * 864e5) badges.append(el("div", "badge-new", "New"));
    if (badges.childElementCount) th.append(badges);
    const limitedIcon = (i.itemRestrictions || []).includes("LimitedUnique") ? "limited-unique" : (i.itemRestrictions || []).includes("Limited") ? "limited" : "";
    if (limitedIcon) { const ic = el("img", "badge-limited"); ic.src = `/assets/icons/${limitedIcon}.svg`; ic.alt = limitedIcon === "limited" ? "Limited" : "Limited Unique"; th.append(ic); }
    a.append(th);

    const by = String(i.creatorName || "");
    const plainCreator = !by || ["aglet", "roblox", "ugc"].includes(by.toLowerCase());
    const long = !(i.unitsAvailableForConsumption > 0) && plainCreator && !i.lowestPrice;
    const nm = el("span", "item-name" + (long ? " long" : ""), i.name || ""); nm.title = i.name || "";
    a.append(nm);
    if (!long) {
      const sub = el("div", "item-sub");
      if (!plainCreator) { sub.append(el("span", "by", "By"), el("span", "creator", by)); }
      else if (i.unitsAvailableForConsumption > 0) sub.append(el("span", "remaining", fmt(i.unitsAvailableForConsumption) + " remaining"));
      else if (i.lowestPrice) sub.append(el("span", "was", "Was " + abbr(i.price)));
      a.append(sub);
    }
    a.append(priceNode(i));
    if (i.owned) a.append(el("div", "item-owned"));
    wrap.append(a);
    return wrap;
  }

  function renderResults() {
    const list = visible();
    const pages = Math.max(1, Math.ceil(list.length / LIMIT));
    if (state.page > pages) state.page = pages;
    const slice = list.slice((state.page - 1) * LIMIT, state.page * LIMIT);

    const path = $("crumbPath"); path.replaceChildren();
    path.append(el("span", "", state.keyword ? `Search results for \u201c${state.keyword}\u201d` : state.category));
    if (!state.keyword) { path.append(el("span", "", ">"), el("span", "", state.sub || "All")); }
    const from = list.length ? (state.page - 1) * LIMIT + 1 : 0;
    $("crumbCount").textContent = list.length ? `Showing ${fmt(from)} - ${fmt(from + slice.length - 1)} of ${fmt(list.length)} Results` : "Showing 0 of 0 Results";

    const grid = $("catalogGrid"); grid.replaceChildren();
    if (!slice.length) {
      grid.append(el("div", "catalog-empty-box", items.length ? "No results found" : "No results found. Catalog items will appear here once real item data is added to assets/catalog.json."));
    } else slice.forEach(i => grid.append(card(i)));

    const pager = $("catalogPager");
    pager.hidden = pages <= 1;
    $("pgPrev").disabled = state.page <= 1;
    $("pgNext").disabled = state.page >= pages;
    $("pgText").textContent = `Page ${state.page} of ${pages}`;
  }

  function syncUrl() {
    const q = new URLSearchParams();
    if (state.category !== "All") q.set("category", state.category);
    if (state.sub) q.set("subCategory", state.sub);
    if (state.keyword) q.set("keyword", state.keyword);
    history.replaceState(null, "", location.pathname + (q.toString() ? "?" + q : ""));
  }
  function update(rebuildNav = true) {
    if (rebuildNav) renderNav();
    renderResults(); syncUrl();
  }

  /* ---------- wiring ---------- */
  function closeNavMobile() { $("catOptions").classList.remove("visible"); }

  function init() {
    const sel = $("catalogCategory");
    CATEGORIES.forEach(c => { const o = el("option", "", c.name === "All" ? "All Categories" : c.name); o.value = c.name; sel.append(o); });
    sel.value = state.category;
    $("catalogSearchInput").value = state.keyword;
    $("catalogSearch").addEventListener("submit", e => {
      e.preventDefault();
      state.keyword = $("catalogSearchInput").value.trim();
      const c = findCat(sel.value); state.category = c.name; state.sub = ""; openCat = c.name; state.page = 1;
      update();
    });
    sel.addEventListener("change", () => { sel.dataset.touched = "1"; });

    const sort = $("catalogSort");
    SORTS.forEach(([v, t]) => { const o = el("option", "", t); o.value = v; sort.append(o); });
    sort.addEventListener("change", () => { state.sort = sort.value; state.page = 1; update(false); });

    renderFilters();
    $("allGenres").addEventListener("click", () => { state.genres.clear(); renderFilters(); state.page = 1; update(false); });

    document.querySelectorAll('input[name="creator"]').forEach(r => r.addEventListener("change", () => {
      state.creator = r.value; if (r.value !== "name") { state.creatorName = ""; $("creatorName").value = ""; } state.page = 1; update(false);
    }));
    $("creatorName").addEventListener("focus", () => { $("creator-name").checked = true; state.creator = "name"; });
    $("creatorGo").addEventListener("click", () => { state.creator = "name"; $("creator-name").checked = true; state.creatorName = $("creatorName").value.trim(); state.page = 1; update(false); });
    document.querySelectorAll('input[name="ctype"]').forEach(r => r.addEventListener("change", () => { state.creatorType = r.value; state.page = 1; update(false); }));
    document.querySelectorAll('input[name="currency"]').forEach(r => r.addEventListener("change", () => { state.currency = r.value; state.page = 1; update(false); }));
    document.querySelectorAll('input[name="price"]').forEach(r => r.addEventListener("change", () => {
      state.priceMode = r.value; if (r.value === "any") { state.min = state.max = ""; $("priceMin").value = $("priceMax").value = ""; } state.page = 1; update(false);
    }));
    ["priceMin", "priceMax"].forEach(id => $(id).addEventListener("focus", () => { $("price-range").checked = true; state.priceMode = "range"; }));
    $("priceGo").addEventListener("click", () => {
      state.priceMode = "range"; $("price-range").checked = true;
      state.min = $("priceMin").value.trim(); state.max = $("priceMax").value.trim(); state.page = 1; update(false);
    });

    $("pgPrev").addEventListener("click", () => { state.page--; update(false); window.scrollTo({ top: 0 }); });
    $("pgNext").addEventListener("click", () => { state.page++; update(false); window.scrollTo({ top: 0 }); });
    $("catNavToggle").addEventListener("click", () => $("catOptions").classList.toggle("visible"));

    update();
  }

  fetch("/assets/catalog.json", { cache: "no-store" })
    .then(r => r.ok ? r.json() : [])
    .then(d => { items = Array.isArray(d) ? d : (Array.isArray(d?.data) ? d.data : []); })
    .catch(() => { items = []; })
    .finally(init);
})();
