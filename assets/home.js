(() => {
  "use strict";
  // Supplied icons are already present in the HTML. Optional replacements
  // can be added here, e.g. home: "/assets/icons/new-home.svg".
  const iconSources = {};

  const sidebar = document.getElementById("sidebar");
  const toggle = document.getElementById("toggleSidebar");
  const backdrop = document.getElementById("mobileBackdrop");
  const dialog = document.getElementById("sectionDialog");
  const title = document.getElementById("dialogTitle");
  const message = document.getElementById("dialogText");
  const logout = document.getElementById("logout");

  const layout = document.querySelector(".layout");
  const isMobile = () => window.innerWidth <= 760;
  let desktopCollapsed = false;

  function setSidebar(open) {
    if (isMobile()) {
      sidebar.classList.toggle("open", open);
      backdrop.hidden = !open;
    } else {
      desktopCollapsed = !open;
      layout.classList.toggle("sidebar-collapsed", desktopCollapsed);
      sidebar.classList.remove("open");
      backdrop.hidden = true;
    }
    toggle.setAttribute("aria-expanded", String(open));
  }
  function syncSidebar() {
    if (isMobile()) {
      sidebar.classList.remove("open");
      backdrop.hidden = true;
      toggle.setAttribute("aria-expanded", "false");
    } else {
      setSidebar(!desktopCollapsed);
    }
  }
  toggle.addEventListener("click", () => {
    const open = isMobile() ? sidebar.classList.contains("open") : !desktopCollapsed;
    setSidebar(!open);
  });
  backdrop.addEventListener("click", () => { if (isMobile()) setSidebar(false); });
  window.matchMedia("(max-width: 760px)").addEventListener("change", syncSidebar);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && isMobile() && sidebar.classList.contains("open")) setSidebar(false);
  });
  syncSidebar();

  function showSection(section, detail) {
    if (isMobile()) setSidebar(false);
    title.textContent = section;
    logout.hidden = section !== "Settings";
    const emptyStates = {
      Friends: "You don't have any friends yet.",
      "Recently Played": "No games found.",
      "My Favorites": "No games found.",
      Robux: "Robux balance: 0",
      Tix: "Tix balance: 0",
      Settings: "Settings and account controls will be connected later."
    };
    message.textContent = detail ?? emptyStates[section] ?? "This section is not connected yet.";
    if (!dialog.open) dialog.showModal();
  }
  window.showPortalSection = showSection;
  const sideItems = [...document.querySelectorAll(".side-nav .nav-item")];
  const iconExists = name => `/assets/icons/${name}.svg`;
  function setIcon(item, highlighted) {
    const image = item.querySelector(".nav-icon img");
    if (!image) return;
    const base = image.dataset.defaultSrc || image.getAttribute("src");
    image.dataset.defaultSrc = base;
    const stem = base.replace(/\.svg$/i, "");
    image.onerror = () => {
      image.onerror = null;
      image.src = base;
    };
    image.src = highlighted ? `${stem}-highlight.svg` : base;
  }
  function setActiveSideItem(item) {
    sideItems.forEach(entry => {
      const active = entry === item;
      entry.classList.toggle("active", active);
      if (active) entry.setAttribute("aria-current", "page");
      else entry.removeAttribute("aria-current");
      setIcon(entry, active);
    });
  }
  const currentPath = location.pathname.replace(/\/+$/, "") || "/";
  sideItems.forEach(item => {
    const link = item.matches('a[href]') ? new URL(item.href, location.origin).pathname.replace(/\/+$/, "") || "/" : "";
    if (link && (link === currentPath || (link !== "/" && currentPath.startsWith(link + "/")))) item.classList.add("active");
    const image = item.querySelector(".nav-icon img");
    if (image) image.dataset.defaultSrc = image.getAttribute("src");
    item.addEventListener("mouseenter", () => setIcon(item, true));
    item.addEventListener("mouseleave", () => setIcon(item, item.classList.contains("active")));
  });
  const initialActive = document.querySelector(".side-nav .nav-item.active");
  if (initialActive) setActiveSideItem(initialActive);
  /* ---------- gear menu: Log Out / Settings / Show my Balance ---------- */
  const BAL_KEY = "aglet-show-balance";
  let showBalance = true;
  try { showBalance = localStorage.getItem(BAL_KEY) !== "0"; } catch {}
  const applyBalance = () => document.documentElement.classList.toggle("hide-balance", !showBalance);
  applyBalance();
  document.addEventListener("aglet:user", e => {
    const u = e.detail;
    if (u && typeof u.show_balance === "boolean") {
      showBalance = u.show_balance; applyBalance();
      try { localStorage.setItem(BAL_KEY, showBalance ? "1" : "0"); } catch {}
    }
  });
  async function doLogout() {
    try { await fetch("/api/logout", {method: "POST", credentials: "same-origin"}); } catch {}
    try {
      sessionStorage.removeItem("aglet-user");
      sessionStorage.removeItem("portal-demo-profile");
      sessionStorage.removeItem("portal-demo-favorites");
    } catch {}
    location.assign("/");
  }
  let gearMenu = null;
  const closeGear = () => { if (gearMenu) { gearMenu.remove(); gearMenu = null; } };
  function openGear(btn) {
    if (gearMenu) { closeGear(); return; }
    const menu = document.createElement("div"); menu.className = "gear-menu"; menu.setAttribute("role", "menu");
    const item = (label, fn, extra) => {
      const b = document.createElement("button"); b.type = "button"; b.className = "gear-item"; b.setAttribute("role", "menuitem");
      const t = document.createElement("span"); t.textContent = label; b.append(t);
      if (extra) b.append(extra);
      b.addEventListener("click", fn); menu.append(b); return b;
    };
    item("Log Out", () => { closeGear(); doLogout(); });
    item("Settings", () => { location.assign("/settings"); });
    const check = document.createElement("span"); check.className = "gear-check";
    const paint = () => { check.textContent = showBalance ? "\u2713" : ""; };
    paint();
    item("Show my Balance", () => {
      showBalance = !showBalance; applyBalance(); paint();
      try { localStorage.setItem(BAL_KEY, showBalance ? "1" : "0"); } catch {}
      fetch("/api/settings/show-balance", {method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"}, body: JSON.stringify({on: showBalance})}).catch(() => {});
    }, check);
    document.body.append(menu); gearMenu = menu;
    const r = btn.getBoundingClientRect();
    menu.style.top = Math.round(r.bottom + window.scrollY) + "px";
    menu.style.right = Math.max(8, Math.round(document.documentElement.clientWidth - r.right)) + "px";
  }
  document.addEventListener("click", e => { if (gearMenu && !gearMenu.contains(e.target) && !e.target.closest(".settings-button")) closeGear(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape") closeGear(); });
  document.querySelectorAll(".settings-button").forEach(btn => {
    btn.removeAttribute("data-section");
    btn.setAttribute("aria-haspopup", "menu");
    btn.addEventListener("click", () => openGear(btn));
  });

  document.querySelectorAll("[data-section]").forEach((button) => {
    button.addEventListener("click", () => {
      if (button.dataset.section === "Upgrade") { location.assign("/upgrades"); return; }
      showSection(button.dataset.section, button.dataset.detail);
    });
  });
  document.getElementById("closeDialog").addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
  logout.addEventListener("click", doLogout);
  document.getElementById("searchForm").addEventListener("submit", (event) => {
    event.preventDefault();
    const query = document.getElementById("searchInput").value.trim();
    if (query) location.assign("/games?keyword=" + encodeURIComponent(query));
  });

  // Ready for RCC: call window.setAvatarRender("/assets/render.png") (or the
  // URL supplied by the eventual RCC integration). The same image fills both circles.
  // setAvatarRender fills the full body slots (avatar editor, profile render); setAvatarHead fills the
  // headshot slots (sidebar, home page, profile headshot).
  const fillAvatarSlots = (selector, source) => {
    document.querySelectorAll(selector).forEach((image) => {
      image.hidden = true;
      if (!source) {
        image.removeAttribute("src");
        return;
      }
      image.onload = () => {
        image.hidden = false;
        const slot = image.closest("[data-render-slot]") || image.parentElement;
        if (slot && slot.hasAttribute("aria-label")) slot.setAttribute("aria-label", "Avatar render");
      };
      image.onerror = () => { image.hidden = true; };
      image.src = source;
    });
  };
  window.setAvatarRender = (source) => fillAvatarSlots("[data-avatar-render]", source);
  window.setAvatarHead = (source) => fillAvatarSlots("[data-avatar-head]", source);

  // Drop-in replacement for the temporary icon slots. The text/empty slot
  // stays visible if an image cannot be loaded.
  window.setPortalIcon = (key, source) => {
    document.querySelectorAll("[data-icon]").forEach((slot) => {
      if (slot.dataset.icon !== key || !source) return;
      const image = new Image();
      image.alt = "";
      image.onload = () => {
        slot.replaceChildren(image);
        slot.classList.add("has-asset");
      };
      image.src = source;
    });
  };
  Object.entries(iconSources).forEach(([key, source]) => window.setPortalIcon(key, source));
})();
