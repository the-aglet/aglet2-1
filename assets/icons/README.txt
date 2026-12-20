AGLET ICON ASSETS

aglet-logo.png is the supplied logo PNG, displayed using a centered CSS slot
that hides its wide transparent margins.

nav-light.svg is the supplied icon sprite, retained for reference. Each named
SVG is a standalone 28x28 view of the corresponding icon group in that sheet.
The shapes and colors are taken directly from the supplied vector artwork.

Mapped:
logo (aglet-logo.png), menu, search, settings, robux, tix, home, profile,
messages, friends, avatar, inventory, trade, groups, forums, support.

The Support slot uses the supplied megaphone (blog) symbol, matching the
megaphone in the reference screenshot.

Icons are loaded directly in home/index.html; data-icon permits later
replacement via window.setPortalIcon(key, url).
