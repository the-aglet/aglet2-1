(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const page = document.querySelector("[data-page]")?.dataset.page;
  const tabs = (host, names, onPick, extra) => {
    let cur = names[0];
    const draw = () => {
      host.replaceChildren();
      names.forEach(n => {
        const b = document.createElement("button");
        b.type = "button"; b.setAttribute("role", "tab");
        b.append(n);
        if (extra && extra(n) !== undefined) { const c = document.createElement("span"); c.className = "count"; c.textContent = extra(n); b.append(" ", c); }
        b.classList.toggle("active", n === cur); b.setAttribute("aria-selected", String(n === cur));
        b.addEventListener("click", () => { cur = n; draw(); onPick(n); });
        host.append(b);
      });
    };
    draw(); onPick(cur);
  };
  if (page === "inventory") {
    const cats = [["Heads",["Body Parts","Heads"]],["Faces",["Body Parts","Faces"]],["Gears",["Gear",""]],["Hats",["Accessories","Hats"]],["Hair",["Accessories","Hair"]],["T-Shirts",["Clothing","T-Shirts"]],["Shirts",["Clothing","Shirts"]],["Pants",["Clothing","Pants"]],["Packages",["Clothing","Packages"]],["Accessories",["Accessories"]],["Animations",["Animations"]],["Torsos",["Body Parts","Torsos"]],["Decals",null],["Models",null],["Plugins",null],["Places",null],["Game Passes",null],["Audio",["Audio"]],["Badges",null]];
    let cur = "Hats", owned = [];
    const draw = () => {
      const host = $("catList"); host.replaceChildren();
      cats.forEach(([c]) => {
        const b = document.createElement("button"); b.type = "button"; b.textContent = c;
        b.classList.toggle("selected", c === cur);
        b.addEventListener("click", () => { cur = c; draw(); });
        host.append(b);
      });
      $("catName").textContent = cur.toUpperCase();
      const rule = (cats.find(x => x[0] === cur) || [])[1];
      const list = rule ? owned.filter(i => i.category === rule[0] && (rule.length < 2 || i.subCategory === rule[1])) : [];
      const main = document.querySelector(".inv-main");
      main.querySelectorAll(".inv-grid").forEach(n => n.remove());
      $("showing").textContent = list.length ? "Showing 1 - " + list.length + " of " + list.length + " items" : "";
      $("invEmpty").hidden = !!list.length;
      if (list.length) {
        const grid = document.createElement("div"); grid.className = "inv-grid";
        list.forEach(i => {
          const a = document.createElement("a"); a.className = "inv-item"; a.href = "/catalog/" + (i.num ?? i.id) + "/" + encodeURIComponent(i.name);
          if (i.imageUrl) { const im = document.createElement("img"); im.src = i.imageUrl; im.alt = ""; a.append(im); }
          const n = document.createElement("div"); n.className = "inv-name"; n.textContent = i.name; a.append(n);
          if (i.serial) { const sr = document.createElement("div"); sr.className = "inv-serial"; sr.textContent = "Serial #" + i.serial; a.append(sr); }
          grid.append(a);
        });
        main.append(grid);
      }
    };
    draw();
    fetch("/api/inventory", {credentials: "same-origin"}).then(r => r.ok ? r.json() : {items: []}).then(d => { owned = d.items || []; draw(); }).catch(() => {});
  }
  if (page === "friends2") {
    const e = {"Friend Requests":"You have no friend requests.", Friends:"You don't have any friends yet.", Followers:"You don't have any followers yet.", Followings:"You aren't following anyone yet."};
    tabs($("friendTabs"), Object.keys(e), n => { $("friendTitle").textContent = n + " (0)"; $("friendEmpty").textContent = e[n]; });
    $("friendTabs").className = "tabs2016";
  }
  if (page === "messages2") {
    const e = {Inbox:"No messages.", Sent:"You have not sent any messages.", Notifications:"You have no notifications.", Archive:"Your archive is empty."};
    tabs($("msgTabs"), Object.keys(e), n => { $("msgEmpty").textContent = e[n]; $("msgArchive").textContent = n === "Archive" ? "Unarchive" : "Archive"; }, n => n === "Notifications" ? 0 : undefined);
    $("msgAll").addEventListener("change", () => {});
  }
})();
