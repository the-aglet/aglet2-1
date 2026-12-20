(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  // Placeholder tiers: names, amounts and rewards are examples only.
  const tiers = [
    {amount:10, name:"Supporter", robux:1100, art:"\u2605"},
    {amount:15, name:"Patron", robux:1750, art:"\u2606"},
    {amount:25, name:"Champion", robux:3100, art:"\u265B", popular:true},
    {amount:50, name:"Legend", robux:6000, art:"\u2655", bundle:true}
  ];
  let selected = tiers.find(t => t.popular);
  const grid = $("tierGrid");
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
  function renderPay() {
    const box = $("payBox"); box.replaceChildren();
    box.append(el("p", "", "Selected tier: " + selected.name + " ($" + selected.amount + ", " + selected.robux.toLocaleString() + " Robux)."));
    box.append(el("p", "", "No payment methods are connected yet. When they are, they will be listed here."));
  }
  function render() {
    grid.replaceChildren();
    tiers.forEach(t => {
      const b = el("button", "tier"); b.type = "button";
      b.setAttribute("aria-pressed", String(t === selected));
      if (t.popular || t.bundle) b.append(el("span", "tag", t.popular ? "Popular" : "Bundle"));
      b.append(el("span", "art", t.art), el("span", "amount", "$" + t.amount), el("span", "tname", t.name),
        el("span", "robux", t.robux.toLocaleString() + " Robux"), el("span", "cta", t === selected ? "Selected" : "Select"));
      b.addEventListener("click", () => {
        selected = t; render(); renderPay();
        $("payment-methods").scrollIntoView({behavior:"smooth", block:"start"});
      });
      grid.append(b);
    });
  }
  render(); renderPay();
})();
