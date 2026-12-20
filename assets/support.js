(() => {
  "use strict";
  // Support hub + article pages. The article text below is a first draft written from what the
  // site itself shows; edit it freely. Each article body is a list of blocks:
  //   ["p", "text"] paragraph   ["ol", [..]] numbered steps   ["ul", [..]] bullets   ["note", "text"]
  const TOPICS = {
    install: {
      name: "Playing AGLET", description: "I'm having trouble playing AGLET",
      articles: [
        { id: "play", name: "How to Install and Play AGLET", body: [
          ["p", "Games are listed on the Games page. To start playing:"],
          ["ol", ["Log in to your AGLET account.", "Open Games and choose a game, or use the search box at the top of any page.", "Press Play on the game page and, if your browser asks, allow it to open AGLET.", "Wait for the game to load. The first launch can take a little longer."]],
          ["note", "If a game does not start, see the other articles in this section, then try again."]] },
        { id: "trojan", name: "AGLET detected as a trojan/virus", body: [
          ["p", "Security software sometimes flags programs it has not seen often, even when they are safe. This is called a false positive."],
          ["ul", ["Only download AGLET from the official AGLET site, never from a link someone sent you.", "If your antivirus quarantined a file, restore it and add the AGLET folder to the antivirus exclusion list.", "Run the installer again after restoring it."]],
          ["p", "If you are not sure where a file came from, do not run it."]] },
        { id: "msvcp140", name: "The code execution could not proceed because...", body: [
          ["p", "This message (for example \u201cMSVCP140.dll was not found\u201d) means a Windows runtime library is missing."],
          ["ol", ["Download the Microsoft Visual C++ Redistributable (both the x86 and x64 versions) from Microsoft's website.", "Install them, then restart your computer.", "Start AGLET again."]]] },
        { id: "error6", name: "An error occurred while starting AGLET, Error Code: 6", body: [
          ["p", "Error code 6 usually means AGLET could not finish connecting while it was starting."],
          ["ul", ["Check that your internet connection is working and try again.", "Allow AGLET through your firewall and temporarily pause any VPN or proxy.", "If it keeps happening, reinstall AGLET and restart your computer."]]] }
      ]
    },
    create: {
      name: "Creating on AGLET", description: "I'm having trouble creating on AGLET",
      articles: [
        { id: "create", name: "How to Create a Game on AGLET", body: [
          ["ol", ["Open Create from the top bar.", "Under My Creations, press Create New Game.", "Choose a template, then fill in the basic settings: name, description, comments and genre.", "Under Access, choose the devices your game supports, the maximum number of players and the client year.", "Review the advanced settings and save your game."]],
          ["p", "You can come back to Create at any time to see and manage everything you have made."]] }
      ]
    },
    account: {
      name: "AGLET Account", description: "I need help with my AGLET account",
      articles: [
        { id: "signup", name: "How to Create an AGLET Account", body: [
          ["ol", ["Go to the AGLET start page.", "In the sign-up card, choose a username (3\u201324 characters).", "Enter a password of at least eight characters and repeat it to confirm.", "Press Sign Up to finish."]],
          ["note", "Keep your password private. Staff will never ask you for it."]] },
        { id: "trade", name: "How do I trade?", body: [
          ["p", "Trades are managed on the Trades page, reachable from the sidebar."],
          ["ul", ["Inbound trades are offers other players have sent you. You can Accept, Counter or Decline them.", "Outbound trades are offers you have sent. You can Cancel them while they are still open.", "Completed and Inactive show trades that have already finished or been closed."]],
          ["p", "Each offer shows the items on both sides, their value in Robux and a total, so you can compare before you accept."]] }
      ]
    },
    earn: {
      name: "Earning Robux or Tickets", description: "I need help figuring out how to make Robux and Tickets",
      articles: [
        { id: "earn", name: "How to Earn Robux/Tickets", body: [
          ["p", "Robux and Tickets are shown at the top of every page, next to your username."],
          ["ul", ["Supporting AGLET on the Donate page includes a Robux bonus that matches the tier you choose.", "More ways to earn Robux and Tickets will be listed here as they are added."]]] }
      ]
    }
  };

  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  const page = document.querySelector("[data-page]")?.dataset.page;

  if (page === "support") {
    const host = document.getElementById("supportCards");
    Object.entries(TOPICS).forEach(([key, t]) => {
      const li = el("li", "support-card"); const a = el("a"); a.href = "/support/" + key;
      a.append(el("span", "t", t.name), el("span", "d", t.description));
      li.append(a); host.append(li);
    });
  }

  if (page === "support-article") {
    const key = location.pathname.replace(/\/+$/, "").split("/").pop();
    const topic = TOPICS[key];
    const root = document.getElementById("saRoot");
    if (!topic) { root.append(el("p", "", "This help topic was not found. "), Object.assign(el("a", "", "Back to Support"), { href: "/support" })); return; }
    let cur = topic.articles.find(a => a.id === location.hash.slice(1)) || topic.articles[0];

    const draw = () => {
      document.title = cur.name + " | AGLET Support";
      const crumbs = document.getElementById("saCrumbs"); crumbs.replaceChildren();
      [["Support", "/support"], [topic.name, "/support/" + key], [cur.name, null]].forEach(([t, h]) => {
        const li = el("li"); if (h) { const a = el("a", "", t); a.href = h; li.append(a); } else li.textContent = t; crumbs.append(li);
      });
      const opts = document.getElementById("saOpts"); opts.replaceChildren();
      topic.articles.forEach(a => {
        const b = el("button", "sa-opt" + (a === cur ? " selected" : ""), a.name); b.type = "button";
        b.addEventListener("click", () => { cur = a; history.replaceState(null, "", "#" + a.id); draw(); });
        opts.append(b);
      });
      const txt = document.getElementById("saText"); txt.replaceChildren(el("h1", "", cur.name));
      cur.body.forEach(([kind, val]) => {
        if (kind === "p") txt.append(el("p", "", val));
        else if (kind === "note") txt.append(el("p", "sa-note", val));
        else { const l = el(kind); val.forEach(v => l.append(el("li", "", v))); txt.append(l); }
      });
    };
    draw();
  }
})();
