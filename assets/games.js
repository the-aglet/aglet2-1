(() => {
  "use strict";
  // Local catalog adapter: no external game services or framework dependencies.
  const $ = id => document.getElementById(id);
  const rows = $("gameRows");
  const sortInput = $("gameSort");
  const genreInput = $("gameGenre");
  const searchInput = $("gameKeyword");

  const categories = [
    {id:"popular", title:"Popular", score:g=>g.playerCount},
    {id:"classics", title:"Classics", score:g=>{const t=Date.parse(g.updatedAt);return Number.isFinite(t)?-t:-Infinity;}},
    {id:"most-favorited", title:"Most Favorited", score:g=>g.favoriteCount}
  ];
  const genreValues = new Set([...genreInput.options].map(option=>option.value));
  const params = new URLSearchParams(location.search);
  const keyword = (params.get("keyword") || "").trim();
  const suppliedSort = (params.get("sortFilter") || "all").toLowerCase();
  const sort = categories.some(c=>c.id===suppliedSort) ? suppliedSort : "all";
  const suppliedGenre = (params.get("genreFilter") || "all").toLowerCase();
  const genre = genreValues.has(suppliedGenre) ? suppliedGenre : "all";
  searchInput.value = keyword;
  sortInput.value = sort;
  genreInput.value = genre;
  $("searchInput").value = keyword;

  const number = value => Math.max(0, Math.floor(Number(value) || 0));
  const text = value => typeof value === "string" ? value.trim() : "";
  const normalize = raw => {
    if (!raw || typeof raw !== "object") return null;
    const name = text(raw.name || raw.title);
    if (!name) return null;
    const image = text(raw.image);
    return {
      id: text(raw.id) || name,
      name, creator: text(raw.creator),
      genre: text(raw.genre).toLowerCase().replace(/[\s_]+/g,"-") || "other",
      image: image.startsWith("/assets/") && !image.includes("..") ? image : "",
      playerCount: number(raw.playerCount), likes: number(raw.likes),
      dislikes: number(raw.dislikes), favoriteCount: number(raw.favoriteCount),
      updatedAt: text(raw.updatedAt), recommended: raw.recommended === true
    };
  };
  const make = (tag, cls, content) => {
    const node = document.createElement(tag);
    if(cls) node.className = cls;
    if(content !== undefined) node.textContent = content;
    return node;
  };
  const catalogUrl = sortId => {
    const next = new URLSearchParams();
    if(keyword) next.set("keyword",keyword);
    if(genre !== "all") next.set("genreFilter",genre);
    if(sortId !== "all") next.set("sortFilter",sortId);
    const qs = next.toString();
    return "/games" + (qs ? "?" + qs : "");
  };
  function orderGames(list, category) {
    return list.filter(g=>!category.include || category.include(g))
      .slice().sort((a,b)=>{const x=category.score(a),y=category.score(b);return x===y ? a.name.localeCompare(b.name) : (y>x?1:-1);});
  }
  function card(game) {
    const button = make("button","game-card");
    button.type = "button";
    button.setAttribute("aria-label","View " + game.name);
    const cover = make("div","game-cover");
    if(game.image) {
      const img = make("img");
      img.alt = "";
      img.loading = "lazy";
      img.addEventListener("error",()=>{
        cover.replaceChildren(make("span","","No thumbnail"));
      },{once:true});
      img.src = game.image;
      cover.append(img);
    } else cover.append(make("span","","No thumbnail"));
    const body = make("div","game-card-body");
    body.append(make("h3","",game.name));
    if(game.creator) body.append(make("span","game-card-meta game-card-creator","By " + game.creator));
    const total = game.likes + game.dislikes;
    if(total) {
      const percentage = Math.round(game.likes / total * 100);
      body.append(make("span","game-card-meta",percentage + "% positive"));
      const bar = make("div","rating-bar");
      const fill = make("span");
      fill.style.width = percentage+"%";
      bar.setAttribute("aria-hidden","true");
      bar.append(fill); body.append(bar);
    }
    body.append(make("span","game-card-meta",game.playerCount.toLocaleString()+" playing"));
    button.append(cover,body);
    button.addEventListener("click",()=>{
      let detail = game.creator ? "Creator: " + game.creator + ". " : "";
      detail += "Genre: " + game.genre + ". " + game.playerCount.toLocaleString() + " playing. Game servers are not connected in this local demo.";
      window.showPortalSection?.(game.name,detail);
    });
    return button;
  }
  function section(title,list,category,grid=false) {
    const el = make("section","game-category");
    const header = make("div","section-header");
    header.append(make("h2","",title));
    if(category && !grid) {
      const all = make("a","see-all","See All");
      all.href = catalogUrl(category.id);
      header.append(all);
    }
    el.append(header);
    if(!list.length) {
      const wrap = make("div","game-list-wrap");
      const empty = make("div","game-row");
      wrap.append(empty);
      el.append(wrap);
      return el;
    }
    const items = make("div",grid ? "game-grid" : "game-row");
    list.forEach(game=>items.append(card(game)));
    if(grid) {
      el.append(items);
    } else {
      const wrap = make("div","game-list-wrap");
      const prev = make("button","row-arrow","‹");
      const next = make("button","row-arrow","›");
      prev.type = next.type = "button";
      prev.setAttribute("aria-label","Previous "+title+" games");
      next.setAttribute("aria-label","Next "+title+" games");
      wrap.append(prev,items,next);
      const sync = () => {
        const overflows = items.scrollWidth > items.clientWidth + 2;
        prev.hidden = next.hidden = !overflows;
        prev.disabled = items.scrollLeft <= 1;
        next.disabled = items.scrollLeft + items.clientWidth >= items.scrollWidth - 2;
      };
      prev.addEventListener("click",()=>items.scrollBy({left:-Math.max(150,items.clientWidth-80),behavior:"smooth"}));
      next.addEventListener("click",()=>items.scrollBy({left:Math.max(150,items.clientWidth-80),behavior:"smooth"}));
      items.addEventListener("scroll",sync,{passive:true});
      window.addEventListener("resize",sync);
      requestAnimationFrame(sync);
      el.append(wrap);
    }
    return el;
  }

  function render(games) {
    const term = keyword.toLowerCase();
    const filtered = games.filter(g=>
      (genre==="all" || g.genre===genre) &&
      (!term || [g.name,g.creator,g.genre].some(value=>value.toLowerCase().includes(term)))
    );
    rows.replaceChildren();
    if(sort !== "all") {
      const category = categories.find(c=>c.id===sort);
      const matches = orderGames(filtered,category);
      $("gamesCount").textContent=matches.length+" "+(matches.length===1?"game":"games");
      rows.append(section(category.title,matches,null,true));
      return;
    }
    $("gamesCount").textContent=filtered.length+" "+(filtered.length===1?"game":"games");
    if(keyword || genre !== "all") {
      const title = keyword ? "Search results" : "Games by genre";
      rows.append(section(title,filtered,null,true));
      return;
    }
    categories.forEach(category=>rows.append(section(category.title,orderGames(filtered,category),category)));
  }

  fetch("/assets/games.json",{cache:"no-cache"})
    .then(response => {
      if(!response.ok) throw new Error("Could not load catalog");
      return response.json();
    })
    .then(data => render(Array.isArray(data) ? data.map(normalize).filter(Boolean) : []))
    .catch(() => {
      $("gamesCount").textContent="Catalog unavailable";
      rows.replaceChildren(make("div","game-empty-row","Unable to load games. Check assets/games.json."));
    });
})();
