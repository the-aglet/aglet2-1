LOCAL WEBSITE DEMO

1. Extract the entire ZIP into a folder.
2. Open that folder in a terminal.
3. Run: python server.py
   On Windows you can also run: py server.py
4. Open http://localhost:8000/ in a browser.

Windows shortcut: if Python is installed, double-click start-windows.bat,
then open http://localhost:8000/ in your browser.

ROUTES
  /      Landing page with login and registration
  /home  Home dashboard with placeholder username, empty avatar circle,
         zero balances, navigation, empty activity and news sections
  /games Games catalog with category rows, sorting, genre filter and search
  /catalog  Item catalog (category tree, filters, sort, paging)
  /avatar   Avatar editor
  /trades   Trades (also /trade)
  /support  Support hub; /support/install, /support/create, /support/account,
            /support/earn are article pages (also served under /help/...)

No ASP.NET, .aspx, or .ashx files are used. The bundled Python server serves
the exact extensionless routes /home and /games. Styles, scripts,
icons and the two supplied fonts work offline.

STYLING
  assets/globals.css is the adapted shared theme, loaded by all three routes.
  The source palette, typography, field borders, panel colors and common
  utilities drive assets/style.css (login), assets/home.css (shared navigation)
  and assets/games.css (catalog).
  The invalid hexadecimal rgba() use was corrected using RGB channels.
  Framework-specific rules and missing /img asset dependencies were
  intentionally not imported; native radio/checkbox controls are retained.
  Darkened action colors keep white button text legible.

COMPONENT LAYOUTS
  The provided components.zip was reviewed as a visual reference only.
  loginPage inspired the main side-by-side login and signup cards, which
  stack on mobile. myDashboard inspired the responsive greeting and
  section spacing. The gamesPage, gameRow and newGameCard components
  inspired the catalog filters, category rows and thumbnail cards.
  The existing navigation and empty panels remain.
  Component source code, framework dependencies, external authentication,
  account-cookie handling and remote feed iframes were not imported.
  The supplied Aglet logo is also displayed on the landing page.

HOME PAGE
  Username: OnlyTwentyCharacters (a fixed placeholder until real accounts
  are connected).
  Robux 0; Tix 0.
  Sidebar excludes Download, Panel and the verified check.
  Games and search open /games. Other navigation entries and home
  See All buttons show local placeholder dialogs. No online services
  are connected.

  ICONS:
  The supplied Aglet logo and navigation sprite icons are bundled and
  mapped to their home-page positions. See assets/icons/README.txt for
  the mapping. Support uses the supplied megaphone symbol. The menu
  button toggles the sidebar on desktop and mobile.

  RCC AVATAR RENDER:
  The home and sidebar circles intentionally contain no avatar artwork.
  In the browser, call window.setAvatarRender("/assets/render.png") or
  pass the URL of the eventual RCC render. Both circles update when the
  image loads. RCC itself is not integrated.

  FONTS:
  /home and /games use the supplied GothamSSmMedium.woff2.
  / uses the supplied SourceSansPro-Light.ttf.

DEMO LOGIN
Use any made-up username (3–24 characters) and the password playdemo.
Registration accepts a made-up password of at least eight characters with
matching confirmation; no password is stored or transmitted. This is not
production authentication. Only the demo username and optional gender selection
are stored in browser session storage. Log out from Settings to clear them.
The home page retains the requested fixed placeholder name for now.

GAMES CATALOG
  The initial list is intentionally empty. Edit assets/games.json to add
  local records, then reload /games. The array accepts record fields:
    id, name, creator, genre, image (a local /assets/... URL),
    playerCount, likes, dislikes, favoriteCount, updatedAt (ISO date),
    recommended (true or false).
  Only provide real title, count and rating data. Game cards provide a
  local preview; actual game servers, launching and online data are not
  yet connected.

OWNER-SUPPLIED LANDING ART
  Keep or place your replacement images in assets/ under these filenames:
    islands.webp
    park.webp
    fortress.webp
    village.webp
    RobloxOnYourDevice.png (1621 x 587)
  These five files are intentionally OMITTED from this ZIP. Extract this
  ZIP over your existing site (or copy your art into the assets/ folder).
  Missing optional images are hidden, and the scenic sections use a
  fallback background color until the images are available.

  The WHAT IS AGLET? and AGLET ON YOUR DEVICE text is the supplied draft.
  The large-platform and ranking claims have not been independently
  verified for Aglet; verify or revise before public deployment.

The visual design is independent, not a reproduction of the Roblox
interface. The server is for local testing.

CATALOG (restyled to the supplied CatalogPage component)
  Layout: title + search/category box; a 160px column with the Category tree
  (expandable sub-categories) and Filters (Genre, Creator, Creator Type,
  Currency, Price); results column with breadcrumb, result count, sort box,
  150px item cards and paging (30 per page). Selected links use --primary-color.
  Items come from assets/catalog.json (empty array by default). Item fields:
    id, name, category, subCategory, genres[], creatorName, creatorType
    ("User"|"Group"), price, priceTickets, isForSale, isOnSale, createdAt (ISO),
    imageUrl (/assets/...), itemRestrictions ["Limited"|"LimitedUnique"],
    unitsAvailableForConsumption, lowestPrice, recentAveragePrice, saleCount,
    featured, owned.
  URL parameters: ?category=Clothing&subCategory=Shirts&keyword=cap
  Item detail pages (/catalog/<id>/<name>) are not built yet.

TRADES (from tradesPage)
  Trade list with Inbound / Outbound / Completed / Inactive, details with
  "Items you will give / receive", total value, Accept / Counter / Decline /
  Cancel and the accept and decline confirmation dialogs. Data comes from
  assets/trades.json (empty by default; field list at the top of
  assets/trades.js). Actions only change the page's in-memory list. Sending a
  new trade (newTradePage) is not built because inventories are empty.

AVATAR (from AvatarEditorPage)
  Preview with R6/R15 and 2D/3D, Scaling sliders (R15 only), tab strip
  (Recent, Clothing, Body, Animations, Outfits) with submenus, skin tones and
  the Advanced per-part colour dialog, outfits (create / wear / delete) and the
  Refetch / Redraw rows. Wardrobe items come from assets/wardrobe.json (empty
  by default; field list at the top of assets/avatar.js). Editor state is kept
  in sessionStorage. The preview is a plain mannequin until a real render is
  supplied with window.setAvatarRender(url), which hides it.

SUPPORT (from the help components)
  Hub of four topic cards and article pages with breadcrumbs and an
  "Articles in this section" list. The article text is a first draft kept in
  assets/support.js (TOPICS) - edit it there. The component's markdown article
  files were not in the supplied zip.

Sidebar: Avatar, Trade and Support are now real links on every page.


ACCOUNTS (SQLite)
  server.py creates aglet.db next to itself on first start. Tables: users,
  sessions. Passwords are stored as salted PBKDF2-SHA256 hashes. Login uses an
  HttpOnly cookie (aglet_session, 30 days); only a hash of the token is stored.
  API: POST /api/register, POST /api/login, POST /api/logout, GET /api/me.
  Login/register are limited to 10 attempts per 5 minutes per IP.
  To reset all accounts, stop the server and delete aglet.db (plus aglet.db-wal
  and aglet.db-shm if present). Back up aglet.db to keep your accounts.
  The old demo password (playdemo) no longer works.


USING aglets.com ON THIS PC
  1. As Administrator, add this line to C:\Windows\System32\drivers\etc\hosts:
         127.0.0.1 aglets.com www.aglets.com
  2. Run start-aglets.bat (it listens on port 80), then open http://aglets.com/
  Use http:// (not https://). The site only works on this computer.
  Cookies do not name a host, so logins work on localhost and aglets.com alike,
  but each host keeps its own login.


ADMIN (/admin)
  Only users with is_admin = 1 can open /admin (others get the 403 page, logged-out
  visitors go to the sign up form). The column is added to aglet.db automatically.
  Make someone an admin (stop nothing, run in a second terminal):
      python server.py makeadmin <username>
      python server.py removeadmin <username>
  Admins also get an Admin link at the bottom of the sidebar.
  Copy Item from Roblox: paste a roblox.com/catalog/<id>/... link. The server (which
  needs internet) reads the item from Roblox, downloads its picture to assets/items/
  and appends it to assets/catalog.json, so it shows in /catalog straight away.
  Supported: hats, hair, face/neck/etc accessories, shirts, T-shirts, pants, packages,
  heads, faces, torsos, arms, legs, gear and animations. More admin tools come later.

  Edit Items (/admin): pick an item and set For sale, Robux price, Tix price, Release
  time, and Limited / Limited Unique (with an optional copies count). Items with a
  release time in the future are hidden from /assets/catalog.json (the public catalog)
  until that time; admins still see them. The catalog shows assets/icons/limited.svg
  and limited-unique.svg (cut from icon_labels.svg) on limited items.

ITEM PAGE (/catalog/<id>/<name>)
  Shows the picture, Limited / Limited Unique label, price or Offsale, copies remaining,
  details and description for an item in assets/catalog.json. Unreleased items show
  "does not exist". The Buy button is a placeholder until purchasing exists.

WHERE ADMIN DATA IS SAVED
  Items (including admin edits) are saved in assets/catalog.json, NOT aglet.db.
  Pictures are saved in assets/items/. aglet.db only holds accounts (users.is_admin),
  sessions and avatars. Back up assets/catalog.json and assets/items/ with aglet.db.


BUYING AND WEARING
- Everyone starts with 1000 Robux and 1000 Tix (change with AGLET_START_ROBUX / AGLET_START_TIX before the first run).
  Give more:  python server.py give <username> <robux> [tix]
- Item page: Buy (Robux and/or Tix buttons, or "Get" if free). Limited Unique stock goes down and each copy gets a serial.
  After buying, the page shows Wear / Take Off, which saves the avatar and re-renders it with RCC.
- Owned items are stored in the inventory table of aglet.db. The Avatar editor wardrobe and /inventory list only owned items.
- One shirt, pants, T-shirt, face, head, torso, arm/leg, package, gear or animation at a time; up to 10 accessories.
- RCC files: copying an item from /admin (or wearing one) downloads its model plus meshes/textures into RCCAssets/.
  They are served to RCC through the local avatar feed with references rewritten. Items copied earlier are downloaded
  the first time they are worn. Back up RCCAssets/ with catalog.json and aglet.db.

- Worn items are copied into RCCService/RCC2017/content/aglet/ before each render and loaded by RCC straight from disk
  (rbxasset://aglet/...), because RCC was not reaching the local avatar feed. If a worn item still does not show, run
  `python rbxassets.py <item id>` to see what was downloaded, and read the "[assets]" / "[rcc]" lines in the server window.

CREATE PAGE UPLOADS
- /create -> Shirts, T-Shirts, Pants or Audio: upload a file, name it, optionally set a Robux price (empty = off sale).
  Shirts and pants must be 585 x 559 PNG/JPG, T-shirts any PNG/JPG up to 2048 px, audio MP3/OGG/WAV up to 5 MB.
- The creator owns the upload automatically and can wear it right away. Uploads are listed in the catalog under
  Clothing (audio shows under "All") and can be deleted from the Create page.
- Files go to assets/items/ (images), assets/audio/ (sound) and RCCAssets/ (the model RCC wears). Back them up too.

ASSET MODERATION
- Uploads from /create start as "waiting for review": hidden from the catalog, item page, inventory and wardrobe, and
  they can't be bought, worn or played (their files return 404 to everyone except the uploader and admins).
  Uploads by admins are approved automatically.
- /admin -> Asset Moderation lists everything waiting, no ids needed: OK (publishes it), Delete, or Delete & Ban
  (also bans the uploader and removes their other waiting uploads). Admins can't be banned.
- Banned accounts are logged out and can't log in. By hand:  python server.py ban <username> / unban <username>

WHAT YOU ARE WEARING
- Worn items are saved on your account the moment you wear or take off something (item page or Avatar editor) and are kept
  across logins. Only /api/wear and /api/wear-set change it, so an old editor tab can no longer wipe it.
- The Avatar editor has a "Currently Wearing" tab and refreshes from your account whenever you return to the page.

MEMBERSHIP PERKS (tiers.py, /perks page)
  Every tier gets what the benefits table says. Edit the numbers at the top of tiers.py.
  Free: 1 place, 10% Paid Access cut, no selling, sees ads, no hat/gear/badges/beta/servers/trades/mega places.
  BC / TBC / OBC: 10 / 25 / 100 places, 70% cut, selling, no ads, hat, badges, beta, servers, trades, mega places.
  TBC and OBC also claim the bonus gear item. Daily Robux, signing bonus and group limits were already in server.py.

3D AVATAR VIEW
  The "3D" button in the Avatar editor and the 3D toggle on the profile open a rotatable viewer
  (assets/viewer3d.js, three.js is bundled in assets/vendor/three, no internet needed).
  It asks RCC for an OBJ model (POST /api/render3d -> renders\<id>_3d.json). If RCC does not hand back
  a model, a plain blocky 3D figure in the avatar's body colors is shown instead and the RCC console
  prints why. RCC's raw answer is then saved in renders\3d_raw.txt.
  Gear: the arm now raises when a gear item is worn (items are put on the character before the
  thumbnail script's pose check).


PLACES FROM TEMPLATES (places.py)
- Put the template .rbxl files in assets/templatePlaces/ (Baseplate, StarterPlace, TeamFFA Arena, ClassicRacing, ...; names are
  matched ignoring case and spaces, see TEMPLATES at the top of places.py). The Create Game page greys out templates whose file is
  missing (there is no Combat.rbxl in your folder, so Combat is greyed out).
- /create/game -> pick a template -> Create Game copies the template to PlaceFiles/<placeId>.rbxl and adds a row to the places table.
  Limits come from tiers.py (Free = 1 place, BC 10, TBC 25, OBC 100; Mega Places up to 200 players).
- /create?View=0 lists your games: Hide/Show, Replace file (upload your own .rbxl) and Delete.
- Created places also appear on /games (the server merges them into /assets/games.json).
- API: GET /api/places/templates, /api/places/mine, /api/places/public, /api/places/<id>;
  POST /api/places/create | update | upload | delete.   Back up PlaceFiles/ together with aglet.db.

GAME SERVERS + JOIN PIPELINE (gameservers.py) - backend only, the client is built separately
  1. POST /api/join {"placeId": N}   (logged-in cookie)  -> status, message, launchToken, placeLauncherUrl
  2. GET  /game/PlaceLauncher.ashx?request=RequestGame&placeId=N&auth=<launchToken>   (no cookie needed, poll this)
        status 1 = server loading (poll again), 2 = ready (joinScriptUrl is set), 4 = error (see message),
        6 = all servers full, 8 = not allowed to play (hidden / paid access not bought / log in first)
  3. GET  <joinScriptUrl> = /game/join.ashx?ticket=...   single use, 2 minutes. Returns the join script JSON
        (MachineAddress, ServerPort, UserName, UserId, PlaceId, GameId, CharacterAppearance, MembershipType, BaseUrl, ...).
  4. The client connects to MachineAddress:ServerPort (UDP), which is an RCC job started by gameservers.py.
  Also: /asset/CharacterFetch.ashx?userId=N, /asset/BodyColors.ashx?userId=N, /asset/?id=N (worn item files),
  /asset/place.ashx?id=N (place file: game server, owner, admins, or anyone if the place is uncopylocked).
- Game servers run in their own RCCService on SOAP port 64991 (started automatically, like the avatar RCC). Set AGLET_GAME_RCC_PORT=64989
  to use the avatar RCC instead. Servers start on demand, hold players up to the place's Maximum players, and close after 5 empty minutes.
- Test without a client (from the aglet2 folder, with the site running):  py gameservers.py check   then   py gameservers.py run <placeId>
  Admins can see servers at GET /api/servers. All settings (ports, host, idle time) are listed at the top of gameservers.py.
- Not done yet (client stage): the join script is unsigned and ClientTicket is empty, so the game server trusts whatever UserId the
  client sends. Add signing / ticket validation when the client is ready.
