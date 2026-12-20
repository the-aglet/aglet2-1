(() => {
  'use strict';
  // Replaces the placeholder name on every page with the signed-in username
  // (or "Guest"). The name is cached in sessionStorage so there is no flash.
  const PLACEHOLDER = 'OnlyTwentyCharacters';
  const slots = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (node.nodeValue.includes(PLACEHOLDER)) {
      slots.push({node, template: node.nodeValue.split(PLACEHOLDER).join('\u0000')});
    }
  }
  // Badge icons (assets/icons/Admin.png and Verified.png) go right after a name.
  const BADGES = [['admin', '/assets/icons/Admin.png', 'Administrator'], ['verified', '/assets/icons/Verified.png', 'Verified']];
  const badgeIcons = info => BADGES.filter(b => info && info[b[0]]).map(b => {
    const img = document.createElement('img');
    img.className = 'name-badge'; img.src = b[1]; img.alt = b[2]; img.title = b[2];
    img.onerror = () => img.remove();
    return img;
  });
  let myBadges = null;
  const render = name => slots.forEach(s => {
    s.node.nodeValue = s.template.split('\u0000').join(name);
    const p = s.node.parentNode;
    if (!p) return;
    p.querySelectorAll(':scope > .name-badge').forEach(n => n.remove());
    // Only a name shown on its own gets icons, not text such as "Hello, name!".
    if (s.template.trim() === '\u0000' && myBadges) s.node.after(...badgeIcons(myBadges));
  });
  // Adds the badge icons of any user to a container, e.g. the creator on an item page.
  const cache = {};
  window.decorateName = (container, name) => {
    const key = String(name || '').toLowerCase();
    if (!key) return;
    (cache[key] = cache[key] || fetch('/api/badges?names=' + encodeURIComponent(key), {credentials: 'same-origin'})
      .then(r => r.json()).then(d => (d.badges || {})[key] || null).catch(() => null))
      .then(info => container.append(...badgeIcons(info)));
  };

  const nf = n => Number(n || 0).toLocaleString();
  window.setBalances = u => {
    if (!u) return;
    document.querySelectorAll('.balance').forEach(b => {
      const kind = b.dataset.section === 'Tix' ? 'tix' : 'robux';
      const label = b.querySelector('span:last-child'); if (label) label.textContent = nf(u[kind]);
      b.setAttribute('aria-label', b.dataset.section + ' balance: ' + nf(u[kind]));
      b.dataset.detail = b.dataset.section + ' balance: ' + nf(u[kind]);
    });
  };
  // Profile page: "Aglet Badges" (Administrator, Verified, Builders Club) and the Join Date.
  // A badge uses its picture in assets/icons if the file exists, otherwise a built-in drawing.
  const svg = (bg, inner) => 'data:image/svg+xml;utf8,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46" fill="' + bg + '" stroke="#0003" stroke-width="3"/>' + inner + '</svg>');
  const word = (t, size) => '<text x="50" y="' + (50 + size * 0.36) + '" font-family="Arial,sans-serif" font-weight="700" font-size="' + size + '" text-anchor="middle" fill="#fff">' + t + '</text>';
  const BADGE_ART = {
    admin: ['/assets/icons/administratorBadge.png', svg('#c0392b', '<path d="M50 20l24 9v17c0 16-10 27-24 33-14-6-24-17-24-33V29z" fill="#fff"/><path d="M50 30l15 5v11c0 10-6 17-15 22-9-5-15-12-15-22V35z" fill="#c0392b"/>')],
    verified: ['/assets/icons/verifiedBadge.png', svg('#1e90ff', '<path d="M28 52l15 15 30-32" fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>')],
    BC: ['/assets/icons/bcBadge.png', svg('#b87333', word('BC', 34))],
    TBC: ['/assets/icons/tbcBadge.png', svg('#8a97a3', word('TBC', 28))],
    OBC: ['/assets/icons/obcBadge.png', svg('#d4a017', word('OBC', 28))]
  };
  const showProfileBadges = user => {
    const list = document.getElementById('aglBadgeList'); if (!list) return;
    const have = [];
    if (user && user.is_admin) have.push(['admin', 'Administrator']);
    if (user && user.verified) have.push(['verified', 'Verified']);
    if (user && user.bc) have.push([user.bc, {BC: 'Builders Club', TBC: 'Turbo Builders Club', OBC: 'Outrageous Builders Club'}[user.bc] || 'Builders Club']);
    document.getElementById('aglBadgeCount').textContent = have.length;
    if (!have.length) return;
    list.replaceChildren();
    list.style.cssText = 'display:flex;flex-wrap:wrap;gap:14px';
    have.forEach(([key, label]) => {
      const art = BADGE_ART[key] || BADGE_ART.verified;
      const box = document.createElement('div'); box.className = 'agl-badge'; box.title = label;
      const img = document.createElement('img'); img.alt = label; img.src = art[0];
      img.onerror = () => { img.onerror = null; img.src = art[1]; };
      const t = document.createElement('span'); t.textContent = label;
      box.append(img, t); list.append(box);
    });
  };
  const showJoinDate = user => {
    if (!user || !user.created) return;
    document.querySelectorAll('.stats dt').forEach(dt => {
      if (dt.textContent.trim() !== 'Join Date') return;
      const dd = dt.nextElementSibling; if (dd) dd.textContent = new Date(user.created * 1000).toLocaleDateString(undefined, {year: 'numeric', month: 'short', day: 'numeric'});
    });
  };
  let cached = null;
  try { cached = sessionStorage.getItem('aglet-user'); } catch {}
  if (cached) render(cached);

  fetch('/api/me', {credentials: 'same-origin'})
    .then(r => r.json())
    .then(data => {
      const user = data.user || null;
      window.currentUser = user;
      window.setBalances(user);
      try {
        if (user) sessionStorage.setItem('aglet-user', user.username);
        else sessionStorage.removeItem('aglet-user');
      } catch {}
      myBadges = user && !user.guest ? {admin: !!user.is_admin, verified: !!user.verified} : null;
      render(user ? user.username : 'Guest');
      showProfileBadges(user);
      showJoinDate(user);
      if (user && user.render && window.setAvatarRender) window.setAvatarRender(user.render);
      if (user && user.head && window.setAvatarHead) window.setAvatarHead(user.head);
      // A new account has no render yet: the server makes one in the background, so check back a few times.
      if (user && (!user.render || !user.head) && !user.guest) {
        let tries = 0;
        const timer = setInterval(() => {
          if (++tries > 12) return clearInterval(timer);
          fetch('/api/me', {credentials: 'same-origin'}).then(r => r.json()).then(d => {
            if (d.user && d.user.render && d.user.head) {
              clearInterval(timer);
              window.currentUser = d.user;
              if (window.setAvatarRender) window.setAvatarRender(d.user.render);
              if (window.setAvatarHead) window.setAvatarHead(d.user.head);
            }
          }).catch(() => {});
        }, 5000);
      }
      // Admins get an extra sidebar link.
      if (user && user.is_admin) {
        const nav = document.querySelector('.side-nav');
        if (nav && !nav.querySelector('[href="/admin"]')) {
          const a = document.createElement('a');
          a.className = 'nav-item'; a.href = '/admin';
          const icon = document.createElement('span'); icon.className = 'nav-icon has-asset'; icon.setAttribute('aria-hidden', 'true');
          const img = document.createElement('img'); img.src = '/assets/icons/settings.svg'; img.alt = ''; icon.append(img);
          const label = document.createElement('span'); label.textContent = 'Admin';
          a.append(icon, label); nav.append(a);
        }
      }
      document.dispatchEvent(new CustomEvent('aglet:user', {detail: user}));
    })
    .catch(() => {});
})();

// Membership perks: ads for free accounts and per-page tier rules.
(() => { if (!document.querySelector('script[src="/assets/perksfx.js"]')) { const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/assets/perks.css'; document.head.append(l); const s = document.createElement('script'); s.src = '/assets/perksfx.js'; document.body.append(s); } })();
