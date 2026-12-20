(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  // [label, key]: key is the thumbnail name and the template id the server expects (see places.py TEMPLATES)
  const templates = [
    ["Starting Place","StartingPlace"],["Combat","Combat"],["Western","Western"],["Suburban","Suburban"],
    ["Line Runner","LineRunner"],["Team/FFA Arena","TeamFFAArena"],["Capture the Flag","CaptureTheFlag"],["City","City"],
    ["Flat Terrain","FlatTerrain"],["Castle","Castle"],["Pirate Island","PirateIsland"],["Racing","Racing"],["Baseplate","Baseplate"]
  ];
  let template = templates[0][1];
  const buttons = {};
  templates.forEach(([name, key]) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "template"; b.setAttribute("aria-pressed", String(key === template));
    b.innerHTML = '<span class="thumb"></span><span class="tname"></span>';
    b.querySelector(".tname").textContent = name;
    const img = document.createElement("img");
    img.alt = ""; img.width = 768; img.height = 430; img.loading = "lazy";
    img.addEventListener("error", () => img.remove(), {once:true});
    img.src = "/assets/templates/" + key + ".webp";
    b.querySelector(".thumb").append(img);
    b.addEventListener("click", () => {
      if (b.disabled) return;
      template = key;
      $("templateGrid").querySelectorAll(".template").forEach(x => x.setAttribute("aria-pressed", String(x === b)));
    });
    buttons[key] = b;
    $("templateGrid").append(b);
  });
  // grey out templates whose .rbxl is missing from assets/templatePlaces on the server
  fetch("/api/places/templates", {credentials: "same-origin"}).then(r => r.json()).then(d => {
    (d.templates || []).forEach(t => {
      const b = buttons[t.key]; if (!b || t.available) return;
      b.disabled = true; b.style.opacity = "0.45"; b.title = "Not installed on this server";
    });
    if (buttons[template] && buttons[template].disabled) {
      const first = (d.templates || []).find(t => t.available);
      if (first) buttons[first.key].click();
    }
  }).catch(() => {});
  for (let i = 1; i <= 50; i++) $("maxPlayers").append(new Option(i, i, false, i === 10));
  const tabs = [...document.querySelectorAll(".create-tabs button")];
  tabs.forEach(t => t.addEventListener("click", () => {
    tabs.forEach(x => { const on = x === t; x.classList.toggle("active", on); x.setAttribute("aria-selected", String(on)); });
    document.querySelectorAll(".tab-panel").forEach(p => p.hidden = p.id !== "tab-" + t.dataset.tab);
  }));
  const desc = $("gameDescription");
  desc.addEventListener("input", () => $("descCount").textContent = desc.value.length + " / 1000");
  let busy = false;
  $("createForm").addEventListener("submit", async e => {
    e.preventDefault();
    if (busy) return;
    const name = $("gameName").value.trim();
    const err = $("createError"); err.textContent = "";
    if (name.length < 3 || name.length > 100) { err.textContent = "Game name must be between 3 and 100 characters."; return; }
    if (desc.value.length > 1000) { err.textContent = "Description must be 1000 characters or fewer."; return; }
    const devices = [...document.querySelectorAll('input[name="device"]:checked')].map(x => x.value);
    if (!devices.length) { err.textContent = "Pick at least one playable device."; return; }
    const submit = $("createForm").querySelector('button[type="submit"]');
    busy = true; submit.disabled = true;
    try {
      const res = await fetch("/api/places/create", {
        method: "POST", credentials: "same-origin", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          name, description: desc.value, template, genre: $("gameGenre").value, comments: $("gameComments").value === "true",
          devices, maxPlayers: Number($("maxPlayers").value), clientYear: Number($("gameYear").value),
          access: $("gameAccess").value === "Everyone" ? "Everyone" : "OwnerOnly", uncopylocked: $("uncopylocked").checked
        })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || "The game could not be created.");
      location.href = "/create?View=0";
    } catch (ex) {
      err.textContent = ex.message;
      busy = false; submit.disabled = false;
    }
  });
})();
