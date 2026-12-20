(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const page = document.querySelector("[data-page]")?.dataset.page;
  // Wire a simple folder/tab list. Data is empty until real accounts are connected.
  const make = (host, labels, onPick, cls) => {
    let current = labels[0][0];
    const draw = () => {
      host.replaceChildren();
      labels.forEach(([name]) => {
        const b = document.createElement("button");
        b.type = "button"; b.textContent = name;
        b.classList.toggle("active", name === current);
        if (cls) b.setAttribute("role", "tab");
        if (cls) b.setAttribute("aria-selected", String(name === current));
        b.addEventListener("click", () => { current = name; draw(); onPick(name); });
        host.append(b);
      });
    };
    draw(); onPick(current);
  };
  if (page === "messages") {
    const empties = {Inbox:"You have no messages in your inbox.", Sent:"You have not sent any messages.", Notifications:"You have no notifications.", Archive:"Your archive is empty."};
    make($("msgTabs"), Object.keys(empties).map(k => [k]), name => {
      $("msgTitle").textContent = name; $("msgEmpty").textContent = empties[name];
    });
  }
  if (page === "friends") {
    const empties = {"Friend Requests":"You have no friend requests.", Friends:"You don't have any friends yet.", Followers:"You don't have any followers yet.", Followings:"You aren't following anyone yet."};
    make($("friendTabs"), Object.keys(empties).map(k => [k]), name => {
      $("friendTitle").textContent = name + " (0)"; $("friendEmpty").textContent = empties[name];
    }, true);
    $("friendTabs").querySelectorAll("button");
  }
  if (page === "profile") {
    const tabs = [...document.querySelectorAll(".hub-tabs button")];
    tabs.forEach(t => t.addEventListener("click", () => {
      tabs.forEach(x => { const on = x === t; x.classList.toggle("active", on); x.setAttribute("aria-selected", String(on)); });
      document.querySelectorAll(".tab-pane").forEach(p => p.hidden = p.id !== "tab-" + t.dataset.tab);
    }));
    const menu = $("pMenu"), mbtn = $("pMenuBtn");
    const closeMenu = () => { menu.hidden = true; mbtn.setAttribute("aria-expanded", "false"); };
    mbtn.addEventListener("click", e => { e.stopPropagation(); menu.hidden = !menu.hidden; mbtn.setAttribute("aria-expanded", String(!menu.hidden)); });
    document.addEventListener("click", closeMenu);
    $("pUpdateStatus").addEventListener("click", () => { closeMenu(); $("pStatusForm").hidden = false; $("pStatusInput").focus(); });
    $("pStatusForm").addEventListener("submit", e => {
      e.preventDefault();
      $("pStatus").textContent = $("pStatusInput").value.trim() || "\u00a0";
      $("pStatusForm").hidden = true;
    });
    document.querySelectorAll(".dim-toggle button").forEach(b => b.addEventListener("click", () => {
      document.querySelectorAll(".dim-toggle button").forEach(x => x.classList.toggle("active", x === b));
    }));
    document.querySelectorAll("[data-section]").forEach(b => b.addEventListener("click", () => { closeMenu(); window.showPortalSection?.(b.dataset.section, b.dataset.detail); }));
  }
})();
