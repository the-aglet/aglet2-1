"""Local web server with real accounts (SQLite). Python 3 standard library only."""
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import urllib.request
import datetime
import urllib.error

import rcc
import rbxassets
import tiers
import places
import gameservers

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / 'aglet.db'

SESSION_COOKIE = 'aglet_session'
SESSION_SECONDS = 365 * 24 * 3600
GUEST_SESSION_SECONDS = 7 * 24 * 3600
PBKDF2_ITERATIONS = 200_000
NAME_RE = re.compile(r'^[a-zA-Z0-9_ -]{3,24}$')
GENDERS = ('male', 'female', 'unspecified')
MAX_BODY = 4096

# ---------------------------------------------------------------- database

# Builders Club plans: tier -> (name, short, daily Robux, {term: Robux price}). Edit the prices here.
BC_TERM_DAYS = {'1': 30, '6': 180, '12': 365, 'life': None}
BC_PLANS = {
    1: ('Builders Club', 'BC', 15, {'1': 300, '6': 1500, '12': 2700, 'life': 9000}),
    2: ('Turbo Builders Club', 'TBC', 35, {'1': 600, '6': 3000, '12': 5400, 'life': 18000}),
    3: ('Outrageous Builders Club', 'OBC', 60, {'1': 1000, '6': 5000, '12': 9000, 'life': 30000}),
}
BC_SIGNING_BONUS = 100
BC_LIFETIME = 32503680000            # expiry value that means "never"
GROUP_COST = 0                       # Robux to create a group (free for Builders Club members)
GROUP_CREATE_LIMIT = {0: 0, 1: 10, 2: 20, 3: 100}   # groups you may own, by membership tier
GROUP_JOIN_LIMIT = {0: 5, 1: 10, 2: 20, 3: 100}     # groups you may be in, by membership tier
GROUP_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'_!&-]{2,49}$")

START_ROBUX = int(os.environ.get('AGLET_START_ROBUX', '1000'))
START_TIX = int(os.environ.get('AGLET_START_TIX', '1000'))
DAILY_TIX = 15                       # Tix every account gets once a day (Robux stipends are for Builders Club only)

def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys = ON')
    return con

def init_db():
    with closing(db()) as con:
        con.execute('PRAGMA journal_mode = WAL')
        con.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT NOT NULL,
            username_key  TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            gender        TEXT NOT NULL DEFAULT 'unspecified',
            created_at    INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
        CREATE TABLE IF NOT EXISTS avatars (
            user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            state      TEXT NOT NULL,
            updated_at INTEGER NOT NULL
        );
        """)
        columns = [row['name'] for row in con.execute('PRAGMA table_info(users)')]
        if 'is_guest' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN is_guest INTEGER NOT NULL DEFAULT 0')
        if 'banned' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN banned INTEGER NOT NULL DEFAULT 0')
        if 'robux' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN robux INTEGER NOT NULL DEFAULT %d' % START_ROBUX)
        if 'tix' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN tix INTEGER NOT NULL DEFAULT %d' % START_TIX)
        con.execute('''CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            item_id INTEGER NOT NULL, serial INTEGER, acquired_at INTEGER NOT NULL,
            UNIQUE(user_id, item_id))''')
        if 'is_admin' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0')
        if 'verified' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN verified INTEGER NOT NULL DEFAULT 0')
        for col in ('bc_type', 'bc_expires', 'bc_bonus', 'bc_stipend_day', 'tix_day'):
            if col not in columns:
                con.execute('ALTER TABLE users ADD COLUMN %s INTEGER NOT NULL DEFAULT 0' % col)
        con.executescript("""
        CREATE TABLE IF NOT EXISTS groups (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            name_key    TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL DEFAULT '',
            owner_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at  INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS group_members (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            group_id  INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
            user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role      TEXT NOT NULL DEFAULT 'Member',
            joined_at INTEGER NOT NULL,
            UNIQUE(group_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS group_members_user ON group_members(user_id);
        """)
        group_columns = [row['name'] for row in con.execute('PRAGMA table_info(groups)')]
        if 'verified' not in group_columns:
            con.execute('ALTER TABLE groups ADD COLUMN verified INTEGER NOT NULL DEFAULT 0')
        if 'icon' not in group_columns:
            con.execute("ALTER TABLE groups ADD COLUMN icon TEXT NOT NULL DEFAULT ''")
        if 'icon_pending' not in group_columns:
            con.execute("ALTER TABLE groups ADD COLUMN icon_pending TEXT NOT NULL DEFAULT ''")
        if 'show_balance' not in columns:
            con.execute('ALTER TABLE users ADD COLUMN show_balance INTEGER NOT NULL DEFAULT 1')
        con.commit()
        tiers.init(con)
        places.init(con)
        gameservers.init(con)
        migrate_item_ids(con)

# ---------------------------------------------------------------- passwords

def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PBKDF2_ITERATIONS)
    return f'pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}'

def verify_password(password, stored):
    try:
        _, iterations, salt_hex, digest_hex = stored.split('$')
        digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'),
                                     bytes.fromhex(salt_hex), int(iterations))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except Exception:
        return False

# Used so a login for an unknown username takes as long as a real one.
DUMMY_HASH = hash_password('not-a-real-password')

# ---------------------------------------------------------------- sessions

def token_digest(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()

def create_session(con, user_id, lifetime=SESSION_SECONDS):
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    con.execute('DELETE FROM sessions WHERE expires_at < ?', (now,))
    # Guest accounts with no live session left are removed.
    con.execute('DELETE FROM users WHERE is_guest = 1 AND id != ? AND id NOT IN (SELECT user_id FROM sessions)', (user_id,))
    con.execute('INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)',
                (token_digest(token), user_id, now, now + lifetime))
    con.commit()
    return token

def cookie_header(token, max_age):
    return f'{SESSION_COOKIE}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}'

# ---------------------------------------------------------------- rate limit

_attempts = {}
_attempts_lock = threading.Lock()

def too_many_attempts(key, limit=10, window=300):
    now = time.time()
    with _attempts_lock:
        recent = [t for t in _attempts.get(key, []) if now - t < window]
        _attempts[key] = recent
        return len(recent) >= limit

def record_attempt(key):
    with _attempts_lock:
        _attempts.setdefault(key, []).append(time.time())

def render_url(user_id, head=False):
    name = f'{user_id}_head.png' if head else f'{user_id}.png'
    path = rcc.RENDER_DIR / name
    try:
        return f'/renders/{name}?v={int(path.stat().st_mtime)}'
    except OSError:
        return None

def save_renders(user_id, body, head):
    """Write a user's two renders. The headshot goes first, so the body image (whose timestamp is the
    version in the URL) only appears once the headshot is already in place."""
    rcc.RENDER_DIR.mkdir(exist_ok=True)
    for name, data in ((f'{user_id}_head.png', head), (f'{user_id}.png', body)):
        target = rcc.RENDER_DIR / name
        tmp = target.with_suffix('.tmp')
        tmp.write_bytes(data)
        os.replace(tmp, target)

# ---------------------------------------------------------------- background avatar render

_bg_render = set()          # user ids being rendered right now
_bg_failed = {}             # user id -> time of the last failed render (retry after a pause)
_bg_lock = threading.Lock()
BG_RETRY_SECONDS = 120

def render_in_background(user_id):
    """Render a user's saved avatar (or the default one) without holding up the web request."""
    if os.environ.get('AGLET_RCC_AUTORENDER') == '0':
        return
    with _bg_lock:
        if user_id in _bg_render or time.time() - _bg_failed.get(user_id, 0) < BG_RETRY_SECONDS:
            return
        _bg_render.add(user_id)

    def work():
        ok = False
        try:
            with closing(db()) as con:
                row = con.execute('SELECT state FROM avatars WHERE user_id = ?', (user_id,)).fetchone()
            state = json.loads(row['state']) if row else rcc.default_state()
            ensure_worn_assets(state)
            body, head = rcc.render_pair(state)
            save_renders(user_id, body, head)
            ok = True
        except Exception as exc:  # RccError, database or disk problems: log and retry later
            print('Background avatar render failed:', exc, flush=True)
        finally:
            with _bg_lock:
                _bg_render.discard(user_id)
                if not ok:
                    _bg_failed[user_id] = time.time()

    threading.Thread(target=work, daemon=True).start()


def public_user(row):
    return {'id': row['id'], 'username': row['username'], 'gender': row['gender'],
            'guest': bool(row['is_guest']), 'robux': row['robux'], 'tix': row['tix'], 'is_admin': bool(row['is_admin']), 'verified': bool(row['verified']), 'bc': membership_info(row)['short'], 'show_balance': bool(row['show_balance']), 'created': row['created_at'], 'render': render_url(row['id']),
            'head': render_url(row['id'], head=True)}

HEX_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
RIGS = ('R6', 'R15')
PART_KEYS = ('head', 'torso', 'leftArm', 'rightArm', 'leftLeg', 'rightLeg')
SCALE_KEYS = {'height': (0.9, 1.05), 'width': (0.7, 1.0), 'head': (0.95, 1.0), 'proportion': (0.0, 1.0), 'bodyType': (0.0, 1.0)}

def clean_avatar(data):
    """Validate the avatar editor state sent by the browser; returns a safe dict or None."""
    if not isinstance(data, dict):
        return None
    colors = data.get('colors')
    if not isinstance(colors, dict):
        return None
    out_colors = {}
    for key in PART_KEYS:
        value = colors.get(key)
        if not isinstance(value, str) or not HEX_RE.match(value):
            return None
        out_colors[key] = value.upper()
    scales = data.get('scales') if isinstance(data.get('scales'), dict) else {}
    out_scales = {}
    for key, (low, high) in SCALE_KEYS.items():
        try:
            out_scales[key] = min(high, max(low, float(scales.get(key, low if key != 'height' else 1))))
        except (TypeError, ValueError):
            out_scales[key] = 1.0
    rig = data.get('rig') if data.get('rig') in RIGS else 'R6'
    worn = []
    for x in (data.get('worn') or [])[:100]:
        if isinstance(x, (int, str)) and str(x).isdigit() and int(x) not in worn:
            worn.append(int(x))
    outfits = data.get('outfits') if isinstance(data.get('outfits'), list) else []
    state = {'rig': rig, 'colors': out_colors, 'scales': out_scales, 'worn': worn, 'outfits': outfits[:50]}
    if len(json.dumps(state)) > 60000:
        return None
    return state


# ---------------------------------------------------------------- admin: copy an item from Roblox

CATALOG_JSON = ROOT / 'assets' / 'catalog.json'
ITEM_IMG_DIR = ROOT / 'assets' / 'items'
_catalog_lock = threading.Lock()
ROBLOX_ID_RE = re.compile(r'(\d{1,15})')

# Roblox AssetTypeId -> (catalog category, sub category) as used by assets/catalog.js
ASSET_TYPES = {
    8: ('Accessories', 'Hats'), 41: ('Accessories', 'Hair'), 42: ('Accessories', 'Face'),
    43: ('Accessories', 'Neck'), 44: ('Accessories', 'Shoulder'), 45: ('Accessories', 'Front'),
    46: ('Accessories', 'Back'), 47: ('Accessories', 'Waist'),
    11: ('Clothing', 'Shirts'), 2: ('Clothing', 'T-Shirts'), 12: ('Clothing', 'Pants'), 32: ('Clothing', 'Packages'),
    17: ('Body Parts', 'Heads'), 18: ('Body Parts', 'Faces'), 27: ('Body Parts', 'Torsos'),
    29: ('Body Parts', 'Left Arms'), 28: ('Body Parts', 'Right Arms'),
    30: ('Body Parts', 'Left Legs'), 31: ('Body Parts', 'Right Legs'),
    19: ('Gear', ''),
    48: ('Animations', 'Climb'), 50: ('Animations', 'Fall'), 51: ('Animations', 'Idle'),
    52: ('Animations', 'Jump'), 53: ('Animations', 'Run'), 54: ('Animations', 'Swim'),
    55: ('Animations', 'Walk'), 61: ('Animations', 'Emotes'),
}

class CopyError(Exception):
    pass

def roblox_get(url, binary=False):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (aglet-admin)', 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read(8 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        raise CopyError(f'Roblox answered {exc.code} for that item.')
    except (urllib.error.URLError, OSError) as exc:
        raise CopyError(f'Could not reach Roblox: {exc}')
    return data if binary else json.loads(data.decode('utf-8'))

def copy_roblox_item(url_or_id, force=False):
    """Copy a catalog item (name, description, price, thumbnail) from roblox.com into assets/catalog.json."""
    match = ROBLOX_ID_RE.search(str(url_or_id))
    if not match:
        raise CopyError('Paste a Roblox catalog link, for example https://www.roblox.com/catalog/17238615/Name')
    rid = int(match.group(1))

    with _catalog_lock:
        try:
            items = json.loads(CATALOG_JSON.read_text('utf-8'))
        except (OSError, ValueError):
            items = []
        existing = next((i for i in items if i.get('robloxId') == rid), None)
        if existing and not force:
            raise CopyError(f'Already copied as item {existing["id"]}. Tick "Replace" to copy it again.')

    info = roblox_get(f'https://economy.roblox.com/v2/assets/{rid}/details')
    if not isinstance(info, dict) or not info.get('Name'):
        raise CopyError('Roblox returned no item for that id.')
    type_id = info.get('AssetTypeId')
    if type_id not in ASSET_TYPES:
        raise CopyError(f'Item type {type_id} is not supported yet (hats, hair, faces, clothing, body parts, gear and animations are).')
    category, sub = ASSET_TYPES[type_id]

    image_url = ''
    png_bytes = None
    try:
        thumb = roblox_get(f'https://thumbnails.roblox.com/v1/assets?assetIds={rid}&size=420x420&format=Png&isCircular=false')
        entry = (thumb.get('data') or [{}])[0]
        if entry.get('state') == 'Completed' and str(entry.get('imageUrl', '')).startswith('https://'):
            png_bytes = roblox_get(entry['imageUrl'], binary=True)
    except (CopyError, ValueError, OSError):
        pass  # the item is still added; the catalog hides a missing picture

    price = info.get('PriceInRobux')
    record = {
        'id': 0, 'robloxId': rid, 'name': str(info['Name'])[:100], 'description': str(info.get('Description') or '')[:1000],
        'category': category, 'subCategory': sub, 'genres': [],
        'creatorName': 'AGLET', 'creatorType': 'User',
        'price': price if isinstance(price, int) else 0, 'isForSale': bool(info.get('IsForSale')),
        'isOnSale': False, 'createdAt': info.get('Created') or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'imageUrl': image_url, 'itemRestrictions': [], 'saleCount': int(info.get('Sales') or 0),
        'featured': False, 'owned': False,
    }
    if info.get('IsLimitedUnique'):
        record['itemRestrictions'] = ['LimitedUnique']
    elif info.get('IsLimited'):
        record['itemRestrictions'] = ['Limited']

    with _catalog_lock:
        try:
            items = json.loads(CATALOG_JSON.read_text('utf-8'))
        except (OSError, ValueError):
            items = []
        old = [i for i in items if i.get('robloxId') == rid]
        if old and isinstance(old[0].get('num'), int) and old[0].get('id') == old[0]['num']:
            item_id = old[0]['num']          # replacing a copy keeps its number
        else:
            item_id = next_item_num(items)   # the item's id IS its simple number
        record['id'] = record['num'] = item_id
        if png_bytes:
            ITEM_IMG_DIR.mkdir(exist_ok=True)
            (ITEM_IMG_DIR / f'{item_id}.png').write_bytes(png_bytes)
            record['imageUrl'] = f'/assets/items/{item_id}.png'
        items = [i for i in items if i.get('robloxId') != rid]
        items.append(record)
        assign_nums(items)
        tmp = CATALOG_JSON.with_suffix('.tmp')
        tmp.write_text(json.dumps(items, indent=2), 'utf-8')
        os.replace(tmp, CATALOG_JSON)
    try:
        fetch_item_assets(rid, record['id'])   # the model/mesh/texture files RCC needs to draw it
    except Exception as exc:
        print('Asset download failed for', rid, exc, flush=True)
    return record


# ---------------------------------------------------------------- admin: edit an item

RESTRICTIONS = ('none', 'Limited', 'LimitedUnique')

def assign_nums(items):
    """Give every catalog item a simple number (1 for the first item, 2 for the second, ...). Numbers never change or get reused."""
    counter = CATALOG_JSON.with_name('catalog.num')   # highest number ever handed out, so removed numbers are never reused
    try:
        seen = int(counter.read_text().strip())
    except (OSError, ValueError):
        seen = 0
    top = max([i['num'] for i in items if isinstance(i.get('num'), int)] + [seen])
    changed = False
    for i in items:
        if not isinstance(i.get('num'), int):
            top += 1; i['num'] = top; changed = True
    if top != seen:
        try: counter.write_text(str(top))
        except OSError: pass
    return changed

def next_item_num(items):
    """The next free simple number (also used as the item's id). Never reuses a removed number."""
    assign_nums(items)
    try:
        seen = int(CATALOG_JSON.with_name('catalog.num').read_text().strip())
    except (OSError, ValueError):
        seen = 0
    return max([i['num'] for i in items if isinstance(i.get('num'), int)] + [seen]) + 1

def fetch_item_assets(rid, item_id):
    """Download a Roblox item's model, mesh and texture, then store the model under the item's own simple id for RCC."""
    rbxassets.ensure_asset(rid)
    src = rbxassets.find_file(rid)
    if src and rid != item_id and not rbxassets.find_file(item_id):
        src.replace(rbxassets.ASSET_DIR / f'{item_id}{src.suffix}')
    return rbxassets.find_file(item_id) is not None

def load_items():
    try:
        data = json.loads(CATALOG_JSON.read_text('utf-8'))
        data = data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []
    if assign_nums(data):
        save_items(data)
    return data

def save_items(items):
    assign_nums(items)
    tmp = CATALOG_JSON.with_suffix('.tmp')
    tmp.write_text(json.dumps(items, indent=2), 'utf-8')
    os.replace(tmp, CATALOG_JSON)

def parse_time(value):
    """ISO string -> aware datetime, or None."""
    try:
        dt = datetime.datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)

def is_released(item):
    if item.get('moderation') == 'pending':
        return False
    when = item.get('releaseAt')
    if not when:
        return True
    dt = parse_time(when)
    return dt is None or dt <= datetime.datetime.now(datetime.timezone.utc)

def clean_price(value, label):
    if value in (None, ''):
        return None
    if isinstance(value, bool) or not isinstance(value, (int, str)) or not str(value).strip().isdigit():
        raise CopyError(f'{label} must be a whole number of 0 or more.')
    number = int(str(value).strip())
    if number > 1_000_000_000:
        raise CopyError(f'{label} is too large.')
    return number

def add_item(data):
    """Admin: add a catalog item by hand (name, description, type, price, optional picture)."""
    import base64, binascii
    name = re.sub(r'\s+', ' ', str(data.get('name', '')).strip())
    if not 2 <= len(name) <= 100:
        raise CopyError('The name must be 2 to 100 characters.')
    try:
        category, sub = ASSET_TYPES[int(data.get('type'))]
    except (KeyError, TypeError, ValueError):
        raise CopyError('Choose a type.')
    price = clean_price(data.get('price'), 'Robux price')
    with _catalog_lock:
        items = load_items()
        item_id = next_item_num(items)
        image = ''
        if data.get('file'):
            try:
                raw = base64.b64decode(str(data['file']), validate=True)
            except (binascii.Error, ValueError):
                raise CopyError('The picture could not be read.')
            info = image_info(raw)
            if not info or len(raw) > 2 * 1024 * 1024:
                raise CopyError('The picture must be a PNG or JPG up to 2 MB.')
            ITEM_IMG_DIR.mkdir(exist_ok=True)
            (ITEM_IMG_DIR / f'{item_id}.{info[0]}').write_bytes(raw)
            image = f'/assets/items/{item_id}.{info[0]}'
        record = {'id': item_id, 'name': name, 'description': str(data.get('description', ''))[:1000], 'category': category, 'subCategory': sub,
                  'genres': [], 'creatorName': 'AGLET', 'creatorType': 'User', 'price': price or 0, 'priceTickets': None,
                  'isForSale': bool(price), 'isOnSale': False, 'createdAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                  'imageUrl': image, 'itemRestrictions': [], 'saleCount': 0, 'featured': False, 'owned': False, 'num': item_id}
        items.append(record)
        save_items(items)
    return record

def give_item(con, username, ref):
    """Admin: put a catalog item (by its number, or by its long id) into a user's inventory."""
    user = con.execute('SELECT * FROM users WHERE username_key = ? AND is_guest = 0', (str(username or '').strip().lower(),)).fetchone()
    if not user:
        raise CopyError('Could not find that user.')
    try:
        ref = int(str(ref).strip().lstrip('#'))
    except ValueError:
        raise CopyError('Enter an item number.')
    items = load_items()
    item = next((i for i in items if i.get('num') == ref), None) or next((i for i in items if i.get('id') == ref), None)
    if not item:
        raise CopyError('No catalog item has that number.')
    if con.execute('SELECT 1 FROM inventory WHERE user_id = ? AND item_id = ?', (user['id'], item['id'])).fetchone():
        raise CopyError('%s already has %s.' % (user['username'], item['name']))
    con.execute('INSERT INTO inventory (user_id, item_id, serial, acquired_at) VALUES (?,?,?,?)', (user['id'], item['id'], None, int(time.time())))
    con.commit()
    return user['username'], item

def migrate_item_ids(con):
    """Copied items made before simple ids existed: move their id (and files) to their number."""
    with _catalog_lock:
        items = load_items()
        taken = {i.get('id') for i in items}
        changed = False
        for it in items:
            old, new = it.get('id'), it.get('num')
            if not it.get('robloxId') or it.get('uploadKind') or old == new or not isinstance(new, int):
                continue
            if new in taken or rbxassets.find_file(new):
                continue                      # that simple id is already in use, keep the long one
            src = rbxassets.find_file(old)
            if src:
                src.replace(rbxassets.ASSET_DIR / f'{new}{src.suffix}')
            img = str(it.get('imageUrl') or '')
            if img.startswith('/assets/items/'):
                ext = Path(img.split('?')[0]).suffix
                p = ITEM_IMG_DIR / f'{old}{ext}'
                if p.is_file():
                    p.replace(ITEM_IMG_DIR / f'{new}{ext}')
                    it['imageUrl'] = f'/assets/items/{new}{ext}'
            con.execute('UPDATE OR IGNORE inventory SET item_id = ? WHERE item_id = ?', (new, old))
            for row in con.execute('SELECT user_id, state FROM avatars').fetchall():
                try:
                    st = json.loads(row['state'])
                except ValueError:
                    continue
                if old in [int(x) for x in st.get('worn') or []]:
                    st['worn'] = [new if int(x) == old else x for x in st['worn']]
                    con.execute('UPDATE avatars SET state = ? WHERE user_id = ?', (json.dumps(st), row['user_id']))
            taken.discard(old); taken.add(new)
            it['id'] = new
            changed = True
        con.commit()
        if changed:
            save_items(items)

def remove_item(con, item_id):
    """Admin: take an item out of the catalog and out of everyone's inventory."""
    with _catalog_lock:
        items = load_items()
        item = next((i for i in items if i.get('id') == item_id), None)
        if not item:
            raise CopyError('That item does not exist.')
        save_items([i for i in items if i is not item])
    con.execute('DELETE FROM inventory WHERE item_id = ?', (item_id,))
    con.commit()
    for p in list(ITEM_IMG_DIR.glob(f'{item_id}.*')) + (list(rbxassets.ASSET_DIR.glob(f'{item_id}.*')) if item.get('robloxId') else []):
        try: p.unlink()
        except OSError: pass

def update_item(data):
    """Apply an admin's edit (for sale, prices, release time, limited status) to one catalog item."""
    try:
        item_id = int(data.get('id'))
    except (TypeError, ValueError):
        raise CopyError('Unknown item.')
    price = clean_price(data.get('price'), 'Robux price')
    tix = clean_price(data.get('priceTickets'), 'Tix price')
    copies = clean_price(data.get('copies'), 'Copies')
    restriction = data.get('restriction', 'none')
    if restriction not in RESTRICTIONS:
        raise CopyError('Unknown limited type.')
    release = data.get('releaseAt') or None
    if release is not None:
        dt = parse_time(release)
        if dt is None:
            raise CopyError('Release time is not a valid date.')
        release = dt.astimezone(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    with _catalog_lock:
        items = load_items()
        item = next((i for i in items if i.get('id') == item_id), None)
        if not item:
            raise CopyError('Unknown item.')
        item['isForSale'] = bool(data.get('isForSale'))
        item['price'] = price
        item['priceTickets'] = tix
        item['releaseAt'] = release
        if release:
            item['createdAt'] = release
        item['itemRestrictions'] = [] if restriction == 'none' else [restriction]
        if restriction == 'LimitedUnique' and copies is not None:
            item['unitsAvailableForConsumption'] = copies
        else:
            item.pop('unitsAvailableForConsumption', None)
        save_items(items)
    return item

# ---------------------------------------------------------------- purchasing, inventory, wearing

class ShopError(Exception):
    pass

def ensure_worn_assets(state):
    catalog = {i.get('id'): i for i in load_items()}
    for wid in (state or {}).get('worn') or []:
        try:
            if not rbxassets.find_file(wid):
                rid = (catalog.get(wid) or {}).get('robloxId')
                if rid:
                    fetch_item_assets(rid, wid)
                else:
                    rbxassets.ensure_asset(wid)
            print('[assets] worn item', wid, 'ready' if rbxassets.find_file(wid) else 'COULD NOT BE DOWNLOADED (check internet / run: python rbxassets.py %s)' % wid, flush=True)
        except Exception as exc:
            print('Could not fetch worn asset', wid, exc, flush=True)

def item_prices(item):
    return {'robux': int(item.get('price') or 0), 'tix': int(item.get('priceTickets') or 0)}

def buy_item(con, user, item_id, currency):
    if user['is_guest']:
        raise ShopError('Sign up for a free account to buy items.')
    if currency not in ('robux', 'tix'):
        raise ShopError('Choose Robux or Tix.')
    with _catalog_lock:
        items = load_items()
        item = next((i for i in items if i.get('id') == item_id), None)
        if not item or not is_released(item):
            raise ShopError('This item is not available.')
        if item.get('isForSale') is False:
            raise ShopError('This item is not for sale.')
        prices = item_prices(item)
        free = not prices['robux'] and not prices['tix']
        cost = 0 if free else prices[currency]
        if not free and cost <= 0:
            raise ShopError('This item cannot be bought with ' + ('Robux' if currency == 'robux' else 'Tix') + '.')
        unique = 'LimitedUnique' in (item.get('itemRestrictions') or [])
        stock = item.get('unitsAvailableForConsumption')
        if unique and stock is not None and stock <= 0:
            raise ShopError('This item is sold out.')
        con.execute('BEGIN IMMEDIATE')
        try:
            if con.execute('SELECT 1 FROM inventory WHERE user_id = ? AND item_id = ?', (user['id'], item_id)).fetchone():
                raise ShopError('You already own this item.')
            row = con.execute('SELECT robux, tix FROM users WHERE id = ?', (user['id'],)).fetchone()
            if row[currency] < cost:
                raise ShopError('You do not have enough ' + ('Robux' if currency == 'robux' else 'Tix') + '.')
            serial = None
            if unique:
                serial = (con.execute('SELECT COALESCE(MAX(serial), 0) FROM inventory WHERE item_id = ?', (item_id,)).fetchone()[0] or 0) + 1
            con.execute(f'UPDATE users SET {currency} = {currency} - ? WHERE id = ?', (cost, user['id']))
            con.execute('INSERT INTO inventory (user_id, item_id, serial, acquired_at) VALUES (?,?,?,?)',
                        (user['id'], item_id, serial, int(time.time())))
            item['saleCount'] = int(item.get('saleCount') or 0) + 1
            if unique and stock is not None:
                item['unitsAvailableForConsumption'] = stock - 1
            save_items(items)
            con.commit()
        except BaseException:
            con.rollback()
            raise
    balances = con.execute('SELECT robux, tix FROM users WHERE id = ?', (user['id'],)).fetchone()
    return {'robux': balances['robux'], 'tix': balances['tix'], 'serial': serial, 'item': item}

def owned_items(con, user_id):
    rows = con.execute('SELECT item_id, serial, acquired_at FROM inventory WHERE user_id = ? ORDER BY acquired_at DESC, id DESC', (user_id,)).fetchall()
    catalog = {i.get('id'): i for i in load_items()}
    out = []
    for r in rows:
        it = catalog.get(r['item_id'])
        if it and it.get('moderation') != 'pending':
            out.append({'id': it['id'], 'num': it.get('num'), 'name': it.get('name', ''), 'imageUrl': it.get('imageUrl', ''),
                        'category': it.get('category', ''), 'type': it.get('subCategory', ''),
                        'subCategory': it.get('subCategory', ''), 'itemRestrictions': it.get('itemRestrictions') or [],
                        'serial': r['serial'], 'updatedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(r['acquired_at']))})
    return out

# Only one of these can be worn at a time; hats, hair, neck, etc. stack (10 accessories at most).
EXCLUSIVE_SUBS = {'Shirts', 'T-Shirts', 'Pants', 'Packages', 'Faces', 'Heads', 'Torsos', 'Left Arms', 'Right Arms',
                  'Left Legs', 'Right Legs'}
MAX_ACCESSORIES = 10

def wear_item(con, user, item_id, wear):
    row = con.execute('SELECT state FROM avatars WHERE user_id = ?', (user['id'],)).fetchone()
    state = json.loads(row['state']) if row else rcc.default_state()
    worn = [int(x) for x in state.get('worn') or []]
    if wear:
        if not con.execute('SELECT 1 FROM inventory WHERE user_id = ? AND item_id = ?', (user['id'], item_id)).fetchone():
            raise ShopError('You do not own this item.')
        catalog = {i.get('id'): i for i in load_items()}
        item = catalog.get(item_id)
        if not item:
            raise ShopError('This item no longer exists.')
        if item.get('moderation') == 'pending':
            raise ShopError('This item is still waiting to be approved.')
        cat, sub = item.get('category'), item.get('subCategory')
        if cat == 'Accessories':
            same = [w for w in worn if catalog.get(w, {}).get('category') == 'Accessories']
            if len(same) >= MAX_ACCESSORIES and item_id not in worn:
                raise ShopError('You can wear up to %d accessories.' % MAX_ACCESSORIES)
        else:
            exclusive = sub in EXCLUSIVE_SUBS or cat in ('Gear', 'Animations')
            if exclusive:
                worn = [w for w in worn if not (catalog.get(w, {}).get('category') == cat and
                                                (cat == 'Gear' or catalog.get(w, {}).get('subCategory') == sub))]
        if item_id not in worn:
            worn.append(item_id)
    else:
        worn = [w for w in worn if w != item_id]
    state['worn'] = worn
    clean = clean_avatar(state) or state
    con.execute('INSERT INTO avatars (user_id, state, updated_at) VALUES (?,?,?) '
                'ON CONFLICT(user_id) DO UPDATE SET state = excluded.state, updated_at = excluded.updated_at',
                (user['id'], json.dumps(clean), int(time.time())))
    con.commit()
    return clean['worn']

def set_worn(con, user, ids):
    """Replace everything worn with ids (e.g. an outfit); skips items that are not owned or approved."""
    row = con.execute('SELECT state FROM avatars WHERE user_id = ?', (user['id'],)).fetchone()
    state = json.loads(row['state']) if row else rcc.default_state()
    state['worn'] = []
    con.execute('INSERT INTO avatars (user_id, state, updated_at) VALUES (?,?,?) '
                'ON CONFLICT(user_id) DO UPDATE SET state = excluded.state, updated_at = excluded.updated_at',
                (user['id'], json.dumps(state), int(time.time())))
    con.commit()
    worn = []
    for item_id in ids:
        try:
            worn = wear_item(con, user, item_id, True)
        except ShopError:
            pass
    return worn

GIVE_MAX = 1_000_000

def admin_give(con, username, robux, tix):
    """Admin tool: add Robux and/or Tix to a user. Returns the user's new balances."""
    def amount(v, label):
        if v in (None, ''):
            return 0
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise ShopError('%s must be a whole number.' % label)
        if isinstance(v, bool) or not 0 <= n <= GIVE_MAX:
            raise ShopError('%s must be between 0 and %s.' % (label, format(GIVE_MAX, ',')))
        return n
    robux, tix = amount(robux, 'Robux'), amount(tix, 'Tix')
    if not robux and not tix:
        raise ShopError('Enter an amount of Robux or Tix to give.')
    row = con.execute('SELECT id, username FROM users WHERE username_key = ? AND is_guest = 0', (str(username or '').strip().lower(),)).fetchone()
    if not row:
        raise ShopError('No such user.')
    con.execute('UPDATE users SET robux = robux + ?, tix = tix + ? WHERE id = ?', (robux, tix, row['id']))
    con.commit()
    new = con.execute('SELECT robux, tix FROM users WHERE id = ?', (row['id'],)).fetchone()
    return {'ok': True, 'username': row['username'], 'robux': new['robux'], 'tix': new['tix'], 'gaveRobux': robux, 'gaveTix': tix}

def give_currency(username, robux, tix):
    init_db()
    with closing(db()) as con:
        cur = con.execute('UPDATE users SET robux = robux + ?, tix = tix + ? WHERE username_key = ? AND is_guest = 0',
                          (robux, tix, username.lower()))
        con.commit()
    print(f'Gave {robux} Robux and {tix} Tix to {username}' if cur.rowcount else 'No such user: ' + username)


# ---------------------------------------------------------------- creating shirts, pants, t-shirts and audio

AUDIO_DIR = ROOT / 'assets' / 'audio'
UPLOAD_MAX_BODY = 9 * 1024 * 1024
CLOTHING_MAX = 2 * 1024 * 1024
AUDIO_MAX = 5 * 1024 * 1024
TEXTURE_OFFSET = 4_000_000_000_000   # asset id of an uploaded item's texture = item id + this
# kind -> (category, sub category, Roblox class, property that holds the picture)
UPLOAD_KINDS = {
    'shirt': ('Clothing', 'Shirts', 'Shirt', 'ShirtTemplate'),
    'pants': ('Clothing', 'Pants', 'Pants', 'PantsTemplate'),
    'tshirt': ('Clothing', 'T-Shirts', 'ShirtGraphic', 'Graphic'),
    'audio': ('Audio', '', None, None),
}

def image_info(data):
    """(extension, width, height) for a PNG or JPEG, or None."""
    if data[:8] == b'\x89PNG\r\n\x1a\n' and len(data) > 24:
        return 'png', int.from_bytes(data[16:20], 'big'), int.from_bytes(data[20:24], 'big')
    if data[:3] == b'\xff\xd8\xff':
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                return 'jpg', int.from_bytes(data[i + 7:i + 9], 'big'), int.from_bytes(data[i + 5:i + 7], 'big')
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            i += 2 + int.from_bytes(data[i + 2:i + 4], 'big')
    return None

def audio_ext(data):
    if data[:4] == b'OggS':
        return 'ogg'
    if data[:4] == b'RIFF' and data[8:12] == b'WAVE':
        return 'wav'
    if data[:3] == b'ID3' or (len(data) > 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0):
        return 'mp3'
    return None

def model_xml(cls, prop, texture_id):
    return ('<roblox xmlns:xmime="http://www.w3.org/2005/05/xmlmime" version="4"><External>null</External><External>nil</External>'
            f'<Item class="{cls}" referent="RBX0"><Properties><Content name="{prop}"><url>rbxassetid://{texture_id}</url></Content>'
            f'<string name="Name">{cls}</string></Properties></Item></roblox>')

def create_upload(con, user, data):
    import base64, binascii
    if user['is_guest']:
        raise ShopError('Sign up for a free account to upload.')
    kind = data.get('kind')
    if kind not in UPLOAD_KINDS:
        raise ShopError('Choose what you are uploading.')
    category, sub, cls, prop = UPLOAD_KINDS[kind]
    name = re.sub(r'\s+', ' ', str(data.get('name', '')).strip())
    if not 3 <= len(name) <= 50:
        raise ShopError('The name must be 3 to 50 characters.')
    description = str(data.get('description', ''))[:1000]
    price = clean_price(data.get('price'), 'Price') if data.get('price') not in (None, '') else None
    if price and not tiers.TIERS[tiers.tier_of(user)]['sell']:
        raise ShopError('Free accounts cannot sell items. Upload it with no price, or upgrade to Builders Club to sell.')
    try:
        raw = base64.b64decode(str(data.get('file', '')), validate=True)
    except (binascii.Error, ValueError):
        raise ShopError('The file could not be read.')
    if not raw:
        raise ShopError('Choose a file first.')
    if kind == 'audio':
        if len(raw) > AUDIO_MAX:
            raise ShopError('Audio files can be up to 5 MB.')
        ext = audio_ext(raw)
        if not ext:
            raise ShopError('Audio must be an MP3, OGG or WAV file.')
    else:
        if len(raw) > CLOTHING_MAX:
            raise ShopError('Images can be up to 2 MB.')
        info = image_info(raw)
        if not info:
            raise ShopError('Upload a PNG or JPG image.')
        ext, w, h = info
        if kind in ('shirt', 'pants') and (w, h) != (585, 559):
            raise ShopError(f'Shirts and pants must be exactly 585 x 559 pixels (yours is {w} x {h}).')
        if kind == 'tshirt' and not (16 <= w <= 2048 and 16 <= h <= 2048):
            raise ShopError('T-shirt images must be between 16 and 2048 pixels wide and tall.')
    when = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    with _catalog_lock:
        items = load_items()
        item_id = max([5_000_000_000] + [i['id'] for i in items if isinstance(i.get('id'), int) and i['id'] >= 5_000_000_000]) + 1
        record = {'id': item_id, 'name': name, 'description': description, 'category': category, 'subCategory': sub,
                  'genres': [], 'creatorName': user['username'], 'creatorType': 'User', 'creatorId': user['id'],
                  'price': price or 0, 'priceTickets': None, 'isForSale': bool(price), 'isOnSale': False,
                  'createdAt': when, 'itemRestrictions': [], 'saleCount': 0, 'featured': False, 'owned': False,
                  'uploadKind': kind, 'moderation': 'approved' if user['is_admin'] else 'pending'}
        ITEM_IMG_DIR.mkdir(exist_ok=True)
        if kind == 'audio':
            AUDIO_DIR.mkdir(exist_ok=True)
            (AUDIO_DIR / f'{item_id}.{ext}').write_bytes(raw)
            record['audioUrl'] = f'/assets/audio/{item_id}.{ext}'
            record['imageUrl'] = '/assets/icons/audio-item.svg'
        else:
            (ITEM_IMG_DIR / f'{item_id}.{ext}').write_bytes(raw)
            record['imageUrl'] = f'/assets/items/{item_id}.{ext}'
            # the files RCC needs to draw it: the picture as its own asset, and a tiny model that points at it
            rbxassets.ASSET_DIR.mkdir(exist_ok=True)
            tex = item_id + TEXTURE_OFFSET
            (rbxassets.ASSET_DIR / f'{tex}.{ext}').write_bytes(raw)
            (rbxassets.ASSET_DIR / f'{item_id}.rbxmx').write_text(model_xml(cls, prop, tex), 'utf-8')
        items.append(record)
        save_items(items)
    con.execute('INSERT INTO inventory (user_id, item_id, serial, acquired_at) VALUES (?,?,?,?)',
                (user['id'], item_id, None, int(time.time())))
    con.commit()
    return record

def delete_upload(con, user, item_id):
    with _catalog_lock:
        items = load_items()
        item = next((i for i in items if i.get('id') == item_id and i.get('uploadKind')), None)
        if not item or (item.get('creatorId') != user['id'] and not user['is_admin']):
            raise ShopError('You can only delete your own uploads.')
        save_items([i for i in items if i is not item])
    for folder, pattern in ((ITEM_IMG_DIR, f'{item_id}.*'), (AUDIO_DIR, f'{item_id}.*'),
                            (rbxassets.ASSET_DIR, f'{item_id}.*'), (rbxassets.ASSET_DIR, f'{item_id + TEXTURE_OFFSET}.*')):
        if folder.is_dir():
            for f in folder.glob(pattern):
                try:
                    f.unlink()
                except OSError:
                    pass
    con.execute('DELETE FROM inventory WHERE item_id = ?', (item_id,))
    con.commit()


def moderation_queue():
    return [i for i in load_items() if i.get('moderation') == 'pending']

def moderate(con, admin, item_id, action):
    """approve | delete | ban (delete + ban the uploader). Works on pending uploads only."""
    with _catalog_lock:
        items = load_items()
        item = next((i for i in items if i.get('id') == item_id and i.get('moderation') == 'pending'), None)
        if not item:
            raise ShopError('That upload is no longer waiting for review.')
        if action == 'approve':
            item['moderation'] = 'approved'
            item['createdAt'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
            save_items(items)
            return {'ok': True}
    if action not in ('delete', 'ban'):
        raise ShopError('Unknown action.')
    owner_id = item.get('creatorId')
    delete_upload(con, admin, item_id)
    banned = None
    if action == 'ban' and owner_id:
        row = con.execute('SELECT username, is_admin FROM users WHERE id = ?', (owner_id,)).fetchone()
        if row and row['is_admin']:
            raise ShopError('The upload was deleted, but admins cannot be banned.')
        if row:
            con.execute('UPDATE users SET banned = 1 WHERE id = ?', (owner_id,))
            con.execute('DELETE FROM sessions WHERE user_id = ?', (owner_id,))
            con.commit()
            banned = row['username']
            for other in [i for i in moderation_queue() if i.get('creatorId') == owner_id]:
                delete_upload(con, admin, other['id'])
    return {'ok': True, 'banned': banned}

# ---------------------------------------------------------------- Builders Club

def bc_tier(row, now=None):
    """Active membership tier of a user row: 0 none, 1 BC, 2 TBC, 3 OBC."""
    now = now or int(time.time())
    return row['bc_type'] if row['bc_type'] and row['bc_expires'] > now else 0

def membership_info(row):
    tier = bc_tier(row)
    return {'type': tier, 'name': BC_PLANS[tier][0] if tier else '', 'short': BC_PLANS[tier][1] if tier else '',
            'lifetime': bool(tier and row['bc_expires'] >= BC_LIFETIME),
            'expires': row['bc_expires'] if tier and row['bc_expires'] < BC_LIFETIME else None}

def claim_stipend(con, user):
    """Daily Robux for active members and daily Tix for everyone, once per day. Returns the (possibly refreshed) user row."""
    if not user or user['is_guest']:
        return user
    tier = bc_tier(user)
    today = int(time.time()) // 86400
    changed = False
    if tier and user['bc_stipend_day'] < today:
        con.execute('UPDATE users SET robux = robux + ?, bc_stipend_day = ? WHERE id = ? AND bc_stipend_day < ?',
                    (BC_PLANS[tier][2], today, user['id'], today))
        changed = True
    if user['tix_day'] < today:   # everyone, free accounts included
        con.execute('UPDATE users SET tix = tix + ?, tix_day = ? WHERE id = ? AND tix_day < ?',
                    (DAILY_TIX, today, user['id'], today))
        changed = True
    if changed:
        con.commit()
        return con.execute('SELECT * FROM users WHERE id = ?', (user['id'],)).fetchone()
    return user

def buy_membership(con, user, tier, term):
    if user['is_guest']:
        raise ShopError('Sign up for a free account to buy Builders Club.')
    if tier not in BC_PLANS or term not in BC_TERM_DAYS:
        raise ShopError('Unknown membership.')
    price = BC_PLANS[tier][3][term]
    con.execute('BEGIN IMMEDIATE')
    try:
        row = con.execute('SELECT * FROM users WHERE id = ?', (user['id'],)).fetchone()
        now = int(time.time())
        cur_tier = bc_tier(row, now)
        if cur_tier > tier:
            raise ShopError('You already have a higher membership (%s).' % BC_PLANS[cur_tier][0])
        if cur_tier == tier and row['bc_expires'] >= BC_LIFETIME:
            raise ShopError('You already have a lifetime %s.' % BC_PLANS[tier][0])
        if row['robux'] < price:
            raise ShopError('You do not have enough Robux (%s needed).' % format(price, ','))
        days = BC_TERM_DAYS[term]
        if days is None:
            expires = BC_LIFETIME
        else:
            start = row['bc_expires'] if cur_tier == tier else now
            expires = start + days * 86400
        bonus = 0 if row['bc_bonus'] else BC_SIGNING_BONUS
        con.execute('UPDATE users SET robux = robux - ? + ?, bc_type = ?, bc_expires = ?, bc_bonus = 1 WHERE id = ?',
                    (price, bonus, tier, expires, user['id']))
        con.commit()
    except BaseException:
        con.rollback()
        raise
    row = claim_stipend(con, con.execute('SELECT * FROM users WHERE id = ?', (user['id'],)).fetchone())
    return {'ok': True, 'robux': row['robux'], 'bonus': bonus, 'membership': membership_info(row)}

# ---------------------------------------------------------------- groups

def group_summary(con, g):
    owner = con.execute('SELECT username FROM users WHERE id = ?', (g['owner_id'],)).fetchone()
    count = con.execute('SELECT COUNT(*) FROM group_members WHERE group_id = ?', (g['id'],)).fetchone()[0]
    return {'id': g['id'], 'name': g['name'], 'description': g['description'], 'owner': owner['username'] if owner else '',
            'members': count, 'created': g['created_at'], 'verified': bool(g['verified']), 'icon': g['icon'] or '', 'iconPending': bool(g['icon_pending'])}

GROUP_ICON_DIR = ROOT / 'assets' / 'groupicons'
GROUP_ICON_MAX = 1024 * 1024
GROUP_ICON_PENDING_DIR = ROOT / 'pending_group_icons'   # outside /assets, so never served until an admin approves

def read_group_icon(raw_b64):
    """Validate an uploaded group icon (base64 PNG/JPG, up to 1 MB). Returns (bytes, ext) or (None, None) when none was sent."""
    import base64, binascii
    if not raw_b64:
        return None, None
    try:
        raw = base64.b64decode(str(raw_b64), validate=True)
    except (binascii.Error, ValueError):
        raise ShopError('The icon could not be read.')
    if len(raw) > GROUP_ICON_MAX:
        raise ShopError('Group icons can be up to 1 MB.')
    info = image_info(raw)
    if not info:
        raise ShopError('The group icon must be a PNG or JPG image.')
    ext, w, h = info
    if not (16 <= w <= 4096 and 16 <= h <= 4096):
        raise ShopError('The group icon must be between 16 and 4096 pixels wide and tall.')
    return raw, ext

def create_group(con, user, name, description, icon_b64=None):
    if user['is_guest']:
        raise ShopError('Sign up for a free account to create a group.')
    name = re.sub(r'\s+', ' ', str(name or '')).strip()
    description = str(description or '').strip()[:1000]
    if not GROUP_NAME_RE.match(name):
        raise ShopError('Group names are 3-50 characters: letters, numbers, spaces and . , \' _ ! & -')
    icon_raw, icon_ext = read_group_icon(icon_b64)
    con.execute('BEGIN IMMEDIATE')
    try:
        row = con.execute('SELECT * FROM users WHERE id = ?', (user['id'],)).fetchone()
        tier = bc_tier(row)
        if not tier:
            raise ShopError('You need Builders Club to create a group.')
        owned = con.execute('SELECT COUNT(*) FROM groups WHERE owner_id = ?', (user['id'],)).fetchone()[0]
        if owned >= GROUP_CREATE_LIMIT[tier]:
            raise ShopError('Your membership lets you create up to %d groups.' % GROUP_CREATE_LIMIT[tier])
        joined = con.execute('SELECT COUNT(*) FROM group_members WHERE user_id = ?', (user['id'],)).fetchone()[0]
        if joined >= GROUP_JOIN_LIMIT[tier]:
            raise ShopError('You are in the maximum number of groups (%d).' % GROUP_JOIN_LIMIT[tier])
        if con.execute('SELECT 1 FROM groups WHERE name_key = ?', (name.lower(),)).fetchone():
            raise ShopError('A group with that name already exists.')
        if row['robux'] < GROUP_COST:
            raise ShopError('Creating a group costs %d Robux.' % GROUP_COST)
        now = int(time.time())
        con.execute('UPDATE users SET robux = robux - ? WHERE id = ?', (GROUP_COST, user['id']))
        gid = con.execute('INSERT INTO groups (name, name_key, description, owner_id, created_at) VALUES (?,?,?,?,?)',
                          (name, name.lower(), description, user['id'], now)).lastrowid
        con.execute('INSERT INTO group_members (group_id, user_id, role, joined_at) VALUES (?,?,?,?)', (gid, user['id'], 'Owner', now))
        if icon_raw:
            icon_name = '%d.%s' % (gid, icon_ext)
            # every icon, admins' included, waits in the moderation queue
            GROUP_ICON_PENDING_DIR.mkdir(exist_ok=True)
            (GROUP_ICON_PENDING_DIR / icon_name).write_bytes(icon_raw)
            con.execute('UPDATE groups SET icon_pending = ? WHERE id = ?', (icon_name, gid))
        con.commit()
    except BaseException:
        con.rollback()
        raise
    robux = con.execute('SELECT robux FROM users WHERE id = ?', (user['id'],)).fetchone()['robux']
    return {'ok': True, 'id': gid, 'robux': robux}

def group_detail(con, gid, user):
    g = con.execute('SELECT * FROM groups WHERE id = ?', (gid,)).fetchone()
    if not g:
        return None
    out = group_summary(con, g)
    out['membersList'] = [{'username': r['username'], 'role': r['role']} for r in con.execute(
        'SELECT u.username, m.role FROM group_members m JOIN users u ON u.id = m.user_id WHERE m.group_id = ? '
        "ORDER BY (m.role = 'Owner') DESC, m.joined_at LIMIT 50", (gid,))]
    mine = con.execute('SELECT role FROM group_members WHERE group_id = ? AND user_id = ?', (gid, user['id'])).fetchone() if user else None
    out['me'] = {'member': bool(mine), 'role': mine['role'] if mine else None,
                 'canDelete': bool(user and (user['is_admin'] or g['owner_id'] == user['id']))}
    return out

def join_group(con, user, gid):
    if user['is_guest']:
        raise ShopError('Sign up for a free account to join groups.')
    con.execute('BEGIN IMMEDIATE')
    try:
        if not con.execute('SELECT 1 FROM groups WHERE id = ?', (gid,)).fetchone():
            raise ShopError('That group does not exist.')
        if con.execute('SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ?', (gid, user['id'])).fetchone():
            raise ShopError('You are already in this group.')
        tier = bc_tier(con.execute('SELECT * FROM users WHERE id = ?', (user['id'],)).fetchone())
        joined = con.execute('SELECT COUNT(*) FROM group_members WHERE user_id = ?', (user['id'],)).fetchone()[0]
        if joined >= GROUP_JOIN_LIMIT[tier]:
            raise ShopError('You are in the maximum number of groups (%d). %s' % (GROUP_JOIN_LIMIT[tier], 'Upgrade to join more.' if tier < 3 else ''))
        con.execute('INSERT INTO group_members (group_id, user_id, role, joined_at) VALUES (?,?,?,?)', (gid, user['id'], 'Member', int(time.time())))
        con.commit()
    except BaseException:
        con.rollback()
        raise

def leave_group(con, user, gid):
    g = con.execute('SELECT owner_id FROM groups WHERE id = ?', (gid,)).fetchone()
    if not g:
        raise ShopError('That group does not exist.')
    if g['owner_id'] == user['id']:
        raise ShopError('The owner cannot leave the group.')
    con.execute('DELETE FROM group_members WHERE group_id = ? AND user_id = ?', (gid, user['id']))
    con.commit()

def delete_group(con, user, gid):
    g = con.execute('SELECT owner_id FROM groups WHERE id = ?', (gid,)).fetchone()
    if not g:
        raise ShopError('That group does not exist.')
    if g['owner_id'] != user['id'] and not user['is_admin']:
        raise ShopError('Only the owner can delete this group.')
    con.execute('DELETE FROM groups WHERE id = ?', (gid,))
    con.commit()
    for folder in (GROUP_ICON_DIR, GROUP_ICON_PENDING_DIR):
        if folder.is_dir():
            for f in folder.glob('%d.*' % gid):
                f.unlink(missing_ok=True)

def pending_group_icons(con):
    rows = con.execute("SELECT g.id, g.name, g.icon_pending, u.username AS owner FROM groups g JOIN users u ON u.id = g.owner_id "
                       "WHERE g.icon_pending != '' ORDER BY g.id").fetchall()
    return [{'id': r['id'], 'name': r['name'], 'owner': r['owner']} for r in rows]

def pending_icon_file(con, gid):
    row = con.execute('SELECT icon_pending FROM groups WHERE id = ?', (gid,)).fetchone()
    if not row or not row['icon_pending']:
        return None
    path = GROUP_ICON_PENDING_DIR / row['icon_pending']
    return path if path.is_file() else None

def moderate_group_icon(con, admin, gid, action):
    """approve | delete | ban for a group icon waiting for review."""
    if action not in ('approve', 'delete', 'ban'):
        raise ShopError('Unknown action.')
    g = con.execute("SELECT * FROM groups WHERE id = ? AND icon_pending != ''", (gid,)).fetchone()
    if not g:
        raise ShopError('That icon is no longer waiting for review.')
    src = GROUP_ICON_PENDING_DIR / g['icon_pending']
    if action == 'approve':
        GROUP_ICON_DIR.mkdir(exist_ok=True)
        if not src.is_file():
            raise ShopError('The icon file is missing.')
        dest = GROUP_ICON_DIR / g['icon_pending']
        for old in GROUP_ICON_DIR.glob('%d.*' % gid):
            old.unlink(missing_ok=True)
        src.replace(dest)
        con.execute("UPDATE groups SET icon = ?, icon_pending = '' WHERE id = ?", ('/assets/groupicons/%s?v=%d' % (g['icon_pending'], int(time.time())), gid))
        con.commit()
        return {'ok': True}
    src.unlink(missing_ok=True)
    con.execute("UPDATE groups SET icon_pending = '' WHERE id = ?", (gid,))
    banned = None
    if action == 'ban':
        row = con.execute('SELECT id, username, is_admin FROM users WHERE id = ?', (g['owner_id'],)).fetchone()
        if row and row['is_admin']:
            con.commit()
            raise ShopError('The icon was deleted, but admins cannot be banned.')
        if row:
            con.execute('UPDATE users SET banned = 1 WHERE id = ?', (row['id'],))
            con.execute('DELETE FROM sessions WHERE user_id = ?', (row['id'],))
            banned = row['username']
    con.commit()
    return {'ok': True, 'banned': banned}

def list_groups_admin(con, query):
    q = '%' + query.lower().replace('%', '').replace('_', '') + '%'
    rows = con.execute('SELECT * FROM groups WHERE name_key LIKE ? ORDER BY verified DESC, id DESC LIMIT 50', (q,)).fetchall()
    return [group_summary(con, g) for g in rows]

def set_group_verified(con, gid, on):
    cur = con.execute('UPDATE groups SET verified = ? WHERE id = ?', (1 if on else 0, gid))
    con.commit()
    if not cur.rowcount:
        raise ShopError('That group does not exist.')

def badge_lookup(con, names):
    """{lowercase username: {'verified': bool, 'admin': bool}} for the given names (max 50)."""
    keys = list({str(n).lower() for n in names if str(n).strip()})[:50]
    if not keys:
        return {}
    rows = con.execute('SELECT username_key, verified, is_admin FROM users WHERE is_guest = 0 AND username_key IN (%s)'
                       % ','.join('?' * len(keys)), keys).fetchall()
    return {r['username_key']: {'verified': bool(r['verified']), 'admin': bool(r['is_admin'])} for r in rows}

def list_users(con, query):
    q = '%' + query.lower().replace('%', '').replace('_', '') + '%'
    rows = con.execute('SELECT username, verified, is_admin, banned FROM users WHERE is_guest = 0 AND username_key LIKE ? '
                       'ORDER BY is_admin DESC, verified DESC, username_key LIMIT 50', (q,)).fetchall()
    return [{'username': r['username'], 'verified': bool(r['verified']), 'admin': bool(r['is_admin']), 'banned': bool(r['banned'])} for r in rows]

def set_badge(con, admin, username, badge, on):
    row = con.execute('SELECT id, username FROM users WHERE username_key = ? AND is_guest = 0', (str(username).lower(),)).fetchone()
    if not row:
        raise ShopError('No such user.')
    if badge == 'verified':
        con.execute('UPDATE users SET verified = ? WHERE id = ?', (1 if on else 0, row['id']))
    elif badge == 'administrator':
        if not on and row['id'] == admin['id']:
            raise ShopError('You cannot remove your own Administrator badge.')
        con.execute('UPDATE users SET is_admin = ? WHERE id = ?', (1 if on else 0, row['id']))
    else:
        raise ShopError('Unknown badge.')
    con.commit()
    return badge_lookup(con, [row['username']]).get(row['username'].lower())

def set_verified(username, value):
    init_db()
    with closing(db()) as con:
        cur = con.execute('UPDATE users SET verified = ? WHERE username_key = ? AND is_guest = 0', (1 if value else 0, username.lower()))
        con.commit()
    print(('Verified ' if value else 'Unverified ') + username if cur.rowcount else 'No such user: ' + username)

def set_ban(username, value):
    init_db()
    with closing(db()) as con:
        cur = con.execute('UPDATE users SET banned = ? WHERE username_key = ? AND is_admin = 0', (1 if value else 0, username.lower()))
        if value and cur.rowcount:
            con.execute('DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE username_key = ?)', (username.lower(),))
        con.commit()
    print(('Banned ' if value else 'Unbanned ') + username if cur.rowcount else 'No such user (or the user is an admin): ' + username)


ERROR_TEXT = {
    400: ('Bad Request', 'The request could not be understood'),
    401: ('Unauthorized', 'You need to log in to see this page'),
    403: ('Access Denied', 'You do not have permission to view this page'),
    404: ('Page Not Found', 'The page you requested does not exist'),
    405: ('Method Not Allowed', 'This page does not accept that request'),
    500: ('Internal Server Error', 'An unexpected error occurred'),
    502: ('Bad Gateway', 'An unexpected error occurred'),
    503: ('Service Unavailable', 'The service is temporarily unavailable'),
    504: ('Gateway Timeout', 'The server took too long to respond'),
}

def error_image(code):
    return '404.png' if code in (404, 504) else '403.png' if code in (401, 403) else '500.png'

class Handler(SimpleHTTPRequestHandler):
    # Windows registry MIME types can be wrong (e.g. .js as text/plain), which
    # breaks scripts when nosniff is set. Pin the types this site uses.
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
        '.svg': 'image/svg+xml', '.webp': 'image/webp', '.png': 'image/png',
        '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.html': 'text/html',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def translate_path(self, path):
        route = urlsplit(path).path
        if route == '/':
            return str(ROOT / 'index.html')
        if route in ('/home', '/home/'):
            return str(ROOT / 'home' / 'index.html')
        if route in ('/games', '/games/'):
            return str(ROOT / 'games' / 'index.html')
        if re.fullmatch(r'/catalog/\d+(/[^/]*)?/?', route):
            return str(ROOT / 'catalog' / 'item' / 'index.html')
        if route in ('/catalog', '/catalog/'):
            return str(ROOT / 'catalog' / 'index.html')
        if route in ('/create', '/create/'):
            return str(ROOT / 'create' / 'index.html')
        if route in ('/create/game', '/create/game/'):
            return str(ROOT / 'create' / 'game' / 'index.html')
        if route in ('/perks', '/perks/'):
            return str(ROOT / 'perks' / 'index.html')
        if route in ('/donate', '/donate/'):
            return str(ROOT / 'donate' / 'index.html')
        if route in ('/profile', '/profile/'):
            return str(ROOT / 'profile' / 'index.html')
        if route in ('/messages', '/messages/'):
            return str(ROOT / 'messages' / 'index.html')
        if route in ('/friends', '/friends/'):
            return str(ROOT / 'friends' / 'index.html')
        if route in ('/inventory', '/inventory/'):
            return str(ROOT / 'inventory' / 'index.html')
        if route.rstrip('/') in ('/groups', '/groups/create') or re.fullmatch(r'/groups/\d+/?', route):
            return str(ROOT / 'groups' / 'index.html')
        if route.rstrip('/') in ('/upgrades', '/upgrade'):
            return str(ROOT / 'upgrades' / 'index.html')
        if route in ('/forums', '/forums/'):
            return str(ROOT / 'forums' / 'index.html')
        if route in ('/avatar', '/avatar/'):
            return str(ROOT / 'avatar' / 'index.html')
        if route in ('/trades', '/trades/', '/trade', '/trade/'):
            return str(ROOT / 'trades' / 'index.html')
        if route.lower().rstrip('/') in ('/settings', '/my/account'):
            return str(ROOT / 'settings' / 'index.html')
        if route in ('/admin', '/admin/'):
            return str(ROOT / 'admin' / 'index.html')
        if route in ('/support', '/support/', '/help', '/help/'):
            return str(ROOT / 'support' / 'index.html')
        if route.rstrip('/') in ('/support/install', '/support/create', '/support/account', '/support/earn',
                                 '/help/install', '/help/create', '/help/account', '/help/earn'):
            return str(ROOT / 'support' / 'article' / 'index.html')
        if route.startswith('/assets/'):
            return super().translate_path(path)
        if re.fullmatch(r'/renders/(\d+_3d\.json|(\d+|test)(_head)?\.png)', route):
            return str(ROOT / 'renders' / route.rsplit('/', 1)[1])
        return str(ROOT / '__not_found__')

    def send_error(self, code, message=None, explain=None):
        """Show the site's error page (error/index.html) for pages, keep the plain default for files and the API."""
        route = urlsplit(self.path).path
        page = ROOT / 'error' / 'index.html'
        if code not in ERROR_TEXT or route.startswith(('/assets/', '/renders/', '/api/')) or not page.is_file():
            return super().send_error(code, message, explain)
        title, desc = ERROR_TEXT[code]
        body = page.read_text('utf-8')
        for key, value in (('{{CODE}}', str(code)), ('{{TITLE}}', title), ('{{DESC}}', desc), ('{{IMG}}', error_image(code))):
            body = body.replace(key, html.escape(value))
        data = body.encode('utf-8')
        self.send_response(code, title)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Connection', 'close')
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    # ------------------------------------------------------------ API
    def send_json(self, status, payload, cookie=None):
        body = json.dumps(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.end_headers()
        self.wfile.write(body)

    def read_json(self, max_body=MAX_BODY):
        if 'application/json' not in (self.headers.get('Content-Type') or ''):
            return None
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            return None
        if length <= 0 or length > max_body:
            return None
        try:
            data = json.loads(self.rfile.read(length).decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def session_token(self):
        raw = self.headers.get('Cookie')
        if not raw:
            return None
        try:
            jar = SimpleCookie(raw)
        except Exception:
            return None
        morsel = jar.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    def current_user(self, con):
        token = self.session_token()
        if not token:
            return None
        return con.execute(
            'SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id '
            'WHERE s.token_hash = ? AND s.expires_at > ? AND u.banned = 0',
            (token_digest(token), int(time.time()))).fetchone()

    def handle_api(self, method):
        route = urlsplit(self.path).path.rstrip('/')
        ip = self.client_address[0]
        try:
            with closing(db()) as con:
                if route == '/api/me' and method == 'GET':
                    user = claim_stipend(con, self.current_user(con))
                    if user and not user['is_guest'] and (render_url(user['id']) is None or render_url(user['id'], head=True) is None):
                        render_in_background(user['id'])
                    return self.send_json(200, {'user': public_user(user) if user else None})

                if route == '/api/avatar' and method == 'GET':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    row = con.execute('SELECT state FROM avatars WHERE user_id = ?', (user['id'],)).fetchone()
                    return self.send_json(200, {'state': json.loads(row['state']) if row else None,
                                                'render': render_url(user['id']),
                                                'head': render_url(user['id'], head=True)})

                if route == '/api/wardrobe' and method == 'GET':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    return self.send_json(200, {'items': owned_items(con, user['id'])})

                if route == '/api/create/mine' and method == 'GET':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    return self.send_json(200, {'items': [i for i in load_items() if i.get('creatorId') == user['id'] and i.get('uploadKind')]})

                if route == '/api/inventory' and method == 'GET':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    return self.send_json(200, {'items': owned_items(con, user['id'])})

                if route == '/api/places' or route.startswith('/api/places/'):
                    user = self.current_user(con)
                    data = self.read_json(max_body=places.UPLOAD_MAX_BODY if route == '/api/places/upload' else 16384) if method == 'POST' else {}
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    code, payload = places.handle(self, con, route, method, user, data)
                    return self.send_json(code, payload)

                if route == '/api/join' or route == '/api/servers' or route.startswith('/api/servers/'):
                    user = self.current_user(con)
                    data = (self.read_json() or {}) if method == 'POST' else {}
                    code, payload = gameservers.handle(self, con, route, method, user, data, parse_qs(urlsplit(self.path).query),
                                                       gameservers.public_url(self.headers.get('Host')))
                    return self.send_json(code, payload)

                if route == '/api/perks' or route.startswith('/api/perks/'):
                    user = self.current_user(con)
                    data = self.read_json() if method == 'POST' else {}
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    code, payload = tiers.handle(self, con, route, method, user, data, load_items, save_items, _catalog_lock)
                    return self.send_json(code, payload)

                if route == '/api/membership' and method == 'GET':
                    user = claim_stipend(con, self.current_user(con))
                    plans = {str(t): {'name': v[0], 'short': v[1], 'daily': v[2], 'prices': v[3]} for t, v in BC_PLANS.items()}
                    return self.send_json(200, {'membership': membership_info(user) if user else None, 'plans': plans,
                                                'robux': user['robux'] if user else 0, 'signingBonus': BC_SIGNING_BONUS,
                                                'bonusAvailable': bool(user and not user['bc_bonus']),
                                                'groupCost': GROUP_COST, 'createLimit': GROUP_CREATE_LIMIT, 'joinLimit': GROUP_JOIN_LIMIT})

                if route == '/api/groups/mine' and method == 'GET':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    rows = con.execute('SELECT g.*, m.role FROM group_members m JOIN groups g ON g.id = m.group_id '
                                       "WHERE m.user_id = ? ORDER BY (m.role = 'Owner') DESC, m.joined_at DESC", (user['id'],)).fetchall()
                    return self.send_json(200, {'groups': [dict(group_summary(con, g), role=g['role']) for g in rows],
                                                'tier': bc_tier(user), 'cost': GROUP_COST,
                                                'createLimit': GROUP_CREATE_LIMIT[bc_tier(user)], 'joinLimit': GROUP_JOIN_LIMIT[bc_tier(user)]})

                if route == '/api/groups/search' and method == 'GET':
                    q = parse_qs(urlsplit(self.path).query).get('q', [''])[0].strip()[:50].lower().replace('%', '').replace('_', '')
                    rows = con.execute('SELECT * FROM groups WHERE name_key LIKE ? ORDER BY id DESC LIMIT 25', ('%' + q + '%',)).fetchall()
                    return self.send_json(200, {'groups': [group_summary(con, g) for g in rows]})

                m = re.fullmatch(r'/api/groups/(\d+)', route)
                if m and method == 'GET':
                    detail = group_detail(con, int(m.group(1)), self.current_user(con))
                    if not detail:
                        return self.send_json(404, {'error': 'That group does not exist.'})
                    return self.send_json(200, {'group': detail})

                if route == '/api/badges' and method == 'GET':
                    names = parse_qs(urlsplit(self.path).query).get('names', [''])[0].split(',')
                    return self.send_json(200, {'badges': badge_lookup(con, names)})

                if route == '/api/admin/users' and method == 'GET':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    q = parse_qs(urlsplit(self.path).query).get('q', [''])[0][:24]
                    return self.send_json(200, {'users': list_users(con, q)})

                if route == '/api/admin/groups' and method == 'GET':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    q = parse_qs(urlsplit(self.path).query).get('q', [''])[0][:50]
                    return self.send_json(200, {'groups': list_groups_admin(con, q)})

                if route == '/api/admin/group-icons' and method == 'GET':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    return self.send_json(200, {'groups': pending_group_icons(con)})

                m_icon = re.fullmatch(r'/api/admin/group-icon/(\d+)', route)
                if m_icon and method == 'GET':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    path = pending_icon_file(con, int(m_icon.group(1)))
                    if not path:
                        return self.send_json(404, {'error': 'No icon waiting.'})
                    body = path.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type', 'image/png' if path.suffix == '.png' else 'image/jpeg')
                    self.send_header('Content-Length', str(len(body)))
                    self.send_header('Cache-Control', 'no-store')
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if route == '/api/admin/moderation' and method == 'GET':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    return self.send_json(200, {'items': sorted(moderation_queue(), key=lambda i: i.get('createdAt', ''))})

                if route == '/api/admin/items' and method == 'GET':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    return self.send_json(200, {'items': load_items()})

                if method != 'POST':
                    return self.send_json(405, {'error': 'Method not allowed.'})

                if route == '/api/avatar':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    data = self.read_json(max_body=80000)
                    state = clean_avatar(data.get('state') if data else None)
                    if state is None:
                        return self.send_json(400, {'error': 'Invalid avatar data.'})
                    # what you are wearing is only changed by /api/wear and /api/wear-set, never by a (possibly stale) editor tab
                    prev = con.execute('SELECT state FROM avatars WHERE user_id = ?', (user['id'],)).fetchone()
                    try:
                        kept = [int(w) for w in (json.loads(prev['state']).get('worn') or [])] if prev else []
                    except (ValueError, TypeError):
                        kept = []
                    owned = {r['item_id'] for r in con.execute('SELECT item_id FROM inventory WHERE user_id = ?', (user['id'],))}
                    state['worn'] = [w for w in kept if w in owned]
                    con.execute('INSERT INTO avatars (user_id, state, updated_at) VALUES (?,?,?) '
                                'ON CONFLICT(user_id) DO UPDATE SET state = excluded.state, updated_at = excluded.updated_at',
                                (user['id'], json.dumps(state), int(time.time())))
                    con.commit()
                    return self.send_json(200, {'ok': True})

                if route == '/api/render':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    if too_many_attempts('render' + str(user['id']), limit=20, window=60):
                        return self.send_json(429, {'error': 'Rendering too often. Wait a moment.'})
                    record_attempt('render' + str(user['id']))
                    row = con.execute('SELECT state FROM avatars WHERE user_id = ?', (user['id'],)).fetchone()
                    state = json.loads(row['state']) if row else rcc.default_state()
                    return self.render(user['id'], state)

                if route == '/api/render3d':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    if too_many_attempts('render3d' + str(user['id']), limit=10, window=60):
                        return self.send_json(429, {'error': 'Rendering too often. Wait a moment.'})
                    record_attempt('render3d' + str(user['id']))
                    row = con.execute('SELECT state, updated_at FROM avatars WHERE user_id = ?', (user['id'],)).fetchone()
                    state = json.loads(row['state']) if row else rcc.default_state()
                    return self.render3d(user['id'], state, row['updated_at'] if row else 0)

                if route in ('/api/membership/buy', '/api/groups/create', '/api/groups/join', '/api/groups/leave', '/api/groups/delete'):
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    data = self.read_json(max_body=UPLOAD_MAX_BODY if route == '/api/groups/create' else MAX_BODY)
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request, or the icon is too large (max 1 MB).'})
                    if too_many_attempts('grp' + str(user['id']), limit=30, window=60):
                        return self.send_json(429, {'error': 'Slow down a moment.'})
                    record_attempt('grp' + str(user['id']))
                    try:
                        if route == '/api/membership/buy':
                            return self.send_json(200, buy_membership(con, user, int(data.get('type')), str(data.get('term'))))
                        if route == '/api/groups/create':
                            return self.send_json(200, create_group(con, user, data.get('name'), data.get('description'), data.get('icon')))
                        gid = int(data.get('id'))
                        {'/api/groups/join': join_group, '/api/groups/leave': leave_group, '/api/groups/delete': delete_group}[route](con, user, gid)
                        return self.send_json(200, {'ok': True})
                    except (TypeError, ValueError):
                        return self.send_json(400, {'error': 'Bad request.'})
                    except ShopError as exc:
                        return self.send_json(400, {'error': str(exc)})

                if route == '/api/admin/group-verify':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    if not isinstance(data, dict) or not isinstance(data.get('on'), bool):
                        return self.send_json(400, {'error': 'Bad request.'})
                    try:
                        set_group_verified(con, int(data.get('id')), data['on'])
                    except (TypeError, ValueError):
                        return self.send_json(400, {'error': 'Bad request.'})
                    except ShopError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    return self.send_json(200, {'ok': True})

                if route == '/api/admin/group-icon-moderate':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    try:
                        res = moderate_group_icon(con, user, int(data.get('id')), str(data.get('action'))) if data else None
                    except (TypeError, ValueError):
                        res = None
                    except ShopError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    if res is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    return self.send_json(200, res)

                if route in ('/api/settings/show-balance', '/api/settings/gender', '/api/settings/password', '/api/settings/signout-others'):
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    data = self.read_json()
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    if too_many_attempts('settings' + str(user['id']), limit=20, window=60):
                        return self.send_json(429, {'error': 'Slow down a moment.'})
                    record_attempt('settings' + str(user['id']))
                    if route == '/api/settings/show-balance':
                        if not isinstance(data.get('on'), bool):
                            return self.send_json(400, {'error': 'Bad request.'})
                        con.execute('UPDATE users SET show_balance = ? WHERE id = ?', (1 if data['on'] else 0, user['id']))
                        con.commit()
                        return self.send_json(200, {'ok': True})
                    if user['is_guest']:
                        return self.send_json(403, {'error': 'Sign up for a free account to change this.'})
                    if route == '/api/settings/gender':
                        gender = str(data.get('gender'))
                        if gender not in GENDERS:
                            return self.send_json(400, {'error': 'Pick one of the options.'})
                        con.execute('UPDATE users SET gender = ? WHERE id = ?', (gender, user['id']))
                        con.commit()
                        return self.send_json(200, {'ok': True})
                    if route == '/api/settings/signout-others':
                        con.execute('DELETE FROM sessions WHERE user_id = ? AND token_hash != ?', (user['id'], token_digest(self.session_token())))
                        con.commit()
                        return self.send_json(200, {'ok': True})
                    # password
                    current, new = str(data.get('current', '')), str(data.get('new', ''))
                    if not verify_password(current, user['password_hash']):
                        return self.send_json(400, {'error': 'Your current password is not right.'})
                    if len(new) < 8:
                        return self.send_json(400, {'error': 'Password must be at least 8 characters.'})
                    if len(new) > 200:
                        return self.send_json(400, {'error': 'Password is too long.'})
                    con.execute('UPDATE users SET password_hash = ? WHERE id = ?', (hash_password(new), user['id']))
                    con.execute('DELETE FROM sessions WHERE user_id = ? AND token_hash != ?', (user['id'], token_digest(self.session_token())))
                    con.commit()
                    return self.send_json(200, {'ok': True})

                if route == '/api/admin/give':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    try:
                        return self.send_json(200, admin_give(con, data.get('username'), data.get('robux'), data.get('tix')))
                    except ShopError as exc:
                        return self.send_json(400, {'error': str(exc)})

                if route == '/api/admin/user-badge':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    if not isinstance(data, dict) or not isinstance(data.get('on'), bool):
                        return self.send_json(400, {'error': 'Bad request.'})
                    try:
                        info = set_badge(con, user, data.get('username', ''), str(data.get('badge')), data['on'])
                    except ShopError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    return self.send_json(200, {'ok': True, 'badges': info})

                if route == '/api/admin/moderate':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    try:
                        res = moderate(con, user, int(data.get('id')), str(data.get('action'))) if data else None
                    except (TypeError, ValueError):
                        res = None
                    except ShopError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    if res is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    return self.send_json(200, res)

                if route in ('/api/create/upload', '/api/create/delete'):
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    data = self.read_json(max_body=UPLOAD_MAX_BODY)
                    if data is None:
                        return self.send_json(400, {'error': 'That file is too large or the request was not understood.'})
                    if too_many_attempts('upload' + str(user['id']), limit=12, window=60):
                        return self.send_json(429, {'error': 'Slow down for a moment.'})
                    record_attempt('upload' + str(user['id']))
                    try:
                        if route == '/api/create/upload':
                            return self.send_json(200, {'item': create_upload(con, user, data)})
                        try:
                            delete_upload(con, user, int(data.get('id')))
                        except (TypeError, ValueError):
                            raise ShopError('Unknown item.')
                        return self.send_json(200, {'ok': True})
                    except (ShopError, CopyError) as exc:
                        return self.send_json(400, {'error': str(exc)})

                if route == '/api/wear-set':
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    data = self.read_json()
                    ids = [int(x) for x in (data or {}).get('ids', []) if str(x).isdigit()][:100]
                    return self.send_json(200, {'ok': True, 'worn': set_worn(con, user, ids)})

                if route in ('/api/buy', '/api/wear'):
                    user = self.current_user(con)
                    if not user:
                        return self.send_json(401, {'error': 'Log in first.'})
                    data = self.read_json()
                    try:
                        item_id = int(data.get('id')) if data else None
                    except (TypeError, ValueError):
                        item_id = None
                    if item_id is None:
                        return self.send_json(400, {'error': 'Unknown item.'})
                    try:
                        if route == '/api/buy':
                            if too_many_attempts('buy' + str(user['id']), limit=30, window=60):
                                return self.send_json(429, {'error': 'Slow down for a moment.'})
                            record_attempt('buy' + str(user['id']))
                            res = buy_item(con, user, item_id, str(data.get('currency', '')))
                            return self.send_json(200, {'ok': True, 'robux': res['robux'], 'tix': res['tix'],
                                                        'serial': res['serial'],
                                                        'remaining': res['item'].get('unitsAvailableForConsumption')})
                        worn = wear_item(con, user, item_id, bool(data.get('wear')))
                        return self.send_json(200, {'ok': True, 'worn': worn})
                    except ShopError as exc:
                        return self.send_json(400, {'error': str(exc)})

                if route == '/api/admin/copy-item':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    if too_many_attempts('copy' + str(user['id']), limit=30, window=60):
                        return self.send_json(429, {'error': 'Slow down for a moment.'})
                    record_attempt('copy' + str(user['id']))
                    try:
                        item = copy_roblox_item(data.get('url', ''), bool(data.get('force')))
                    except CopyError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    return self.send_json(200, {'item': {'id': item['id'], 'name': item['name'],
                                                         'category': item['category'], 'subCategory': item['subCategory'],
                                                         'price': item['price'], 'imageUrl': item['imageUrl'], 'num': item.get('num')}})

                if route == '/api/admin/give-item':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    try:
                        who, item = give_item(con, data.get('username'), data.get('item'))
                    except CopyError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    return self.send_json(200, {'username': who, 'item': item['name'], 'num': item['num']})

                if route in ('/api/admin/item-add', '/api/admin/item-remove'):
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json(max_body=UPLOAD_MAX_BODY)
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request or the picture is too large.'})
                    try:
                        if route.endswith('add'):
                            return self.send_json(200, {'item': add_item(data)})
                        remove_item(con, int(data.get('id')))
                        return self.send_json(200, {'ok': True})
                    except (CopyError, ShopError) as exc:
                        return self.send_json(400, {'error': str(exc)})
                    except (TypeError, ValueError):
                        return self.send_json(400, {'error': 'Unknown item.'})

                if route == '/api/admin/item':
                    user = self.current_user(con)
                    if not user or not user['is_admin']:
                        return self.send_json(403, {'error': 'Admins only.'})
                    data = self.read_json()
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    try:
                        item = update_item(data)
                    except CopyError as exc:
                        return self.send_json(400, {'error': str(exc)})
                    return self.send_json(200, {'item': item})

                if route == '/api/logout':
                    token = self.session_token()
                    if token:
                        con.execute('DELETE FROM sessions WHERE token_hash = ?', (token_digest(token),))
                        con.commit()
                    return self.send_json(200, {'ok': True}, cookie_header('', 0))

                if route == '/api/guest':
                    limit_key = route + ip
                    if too_many_attempts(limit_key, limit=20):
                        return self.send_json(429, {'error': 'Too many attempts. Wait a few minutes and try again.'})
                    record_attempt(limit_key)
                    return self.guest(con)

                if route in ('/api/register', '/api/login'):
                    data = self.read_json()
                    if data is None:
                        return self.send_json(400, {'error': 'Bad request.'})
                    username = re.sub(r'\s+', ' ', str(data.get('username', '')).strip())
                    password = str(data.get('password', ''))
                    limit_key = route + ip
                    if too_many_attempts(limit_key):
                        return self.send_json(429, {'error': 'Too many attempts. Wait a few minutes and try again.'})
                    record_attempt(limit_key)
                    if route == '/api/register':
                        return self.register(con, username, password, str(data.get('gender', 'unspecified')))
                    return self.login(con, username, password)

                return self.send_json(404, {'error': 'Not found.'})
        except sqlite3.Error as exc:
            print('Database error:', exc, flush=True)
            return self.send_json(500, {'error': 'Database error. Check the server window.'})

    def render(self, user_id, state):
        try:
            ensure_worn_assets(state)
            body, head = rcc.render_pair(state)
        except rcc.RccError as exc:
            print('RCC error:', exc, flush=True)
            return self.send_json(503, {'error': 'Avatar renderer is unavailable: ' + str(exc)})
        save_renders(user_id, body, head)
        return self.send_json(200, {'render': render_url(user_id), 'head': render_url(user_id, head=True)})

    def render3d(self, user_id, state, updated_at):
        """3D model of the avatar from RCC (OBJ + MTL + textures, saved as renders/<id>_3d.json). A model that is
        newer than the saved avatar is reused. If RCC cannot make one, the page still gets the avatar's colors
        and draws a plain blocky 3D figure, so the 3D button always shows something."""
        target = rcc.RENDER_DIR / f'{user_id}_3d.json'
        try:
            fresh = target.stat().st_mtime >= (updated_at or 0)
        except OSError:
            fresh = False
        if not fresh:
            try:
                ensure_worn_assets(state)
                model = rcc.render_3d(state)
                rcc.RENDER_DIR.mkdir(exist_ok=True)
                tmp = target.with_suffix('.tmp')
                tmp.write_text(json.dumps(model), 'utf-8')
                os.replace(tmp, target)
            except rcc.RccError as exc:
                print('RCC 3D error:', exc, flush=True)
                return self.send_json(200, {'fallback': {'rig': state.get('rig'), 'colors': state.get('colors') or {},
                                                          'worn': state.get('worn') or []},
                                            'note': str(exc)})
        return self.send_json(200, {'model': f'/renders/{user_id}_3d.json?v={int(target.stat().st_mtime)}'})

    def register(self, con, username, password, gender):
        if not NAME_RE.match(username):
            return self.send_json(400, {'error': 'Use 3-24 letters, numbers, spaces, hyphens or underscores.'})
        if len(password) < 8:
            return self.send_json(400, {'error': 'Password must be at least 8 characters.'})
        if len(password) > 200:
            return self.send_json(400, {'error': 'Password is too long.'})
        if gender not in GENDERS:
            gender = 'unspecified'
        try:
            cur = con.execute(
                'INSERT INTO users (username, username_key, password_hash, gender, created_at) VALUES (?,?,?,?,?)',
                (username, username.lower(), hash_password(password), gender, int(time.time())))
            con.commit()
        except sqlite3.IntegrityError:
            return self.send_json(409, {'error': 'That username is already taken.'})
        token = create_session(con, cur.lastrowid)
        user = con.execute('SELECT * FROM users WHERE id = ?', (cur.lastrowid,)).fetchone()
        render_in_background(user['id'])
        return self.send_json(201, {'user': public_user(user)}, cookie_header(token, SESSION_SECONDS))

    def guest(self, con):
        for _ in range(20):
            name = 'Guest' + str(secrets.randbelow(900000) + 100000)
            try:
                cur = con.execute(
                    'INSERT INTO users (username, username_key, password_hash, gender, created_at, is_guest) '
                    'VALUES (?,?,?,?,?,1)',
                    (name, name.lower(), hash_password(secrets.token_urlsafe(16)), 'unspecified', int(time.time())))
                con.commit()
                break
            except sqlite3.IntegrityError:
                continue
        else:
            return self.send_json(500, {'error': 'Could not create a guest account.'})
        token = create_session(con, cur.lastrowid, GUEST_SESSION_SECONDS)
        user = con.execute('SELECT * FROM users WHERE id = ?', (cur.lastrowid,)).fetchone()
        return self.send_json(201, {'user': public_user(user)}, cookie_header(token, GUEST_SESSION_SECONDS))

    def login(self, con, username, password):
        user = con.execute('SELECT * FROM users WHERE username_key = ?', (username.lower(),)).fetchone()
        ok = verify_password(password, user['password_hash'] if user else DUMMY_HASH)
        if not user or not ok:
            return self.send_json(401, {'error': 'Wrong username or password.'})
        if user['banned']:
            return self.send_json(403, {'error': 'This account has been banned.'})
        token = create_session(con, user['id'])
        return self.send_json(200, {'user': public_user(user)}, cookie_header(token, SESSION_SECONDS))

    def needs_login(self):
        """True for real pages (/home, /catalog, ...). The landing page, /api and /assets stay public."""
        route = urlsplit(self.path).path
        if route.startswith('/api/') or route.startswith('/assets/'):
            return False
        target = Path(self.translate_path(self.path))
        return target.name == 'index.html' and target.parent != ROOT

    def gate(self):
        """Redirect visitors without a valid session to the sign up form. Returns True if handled."""
        if not self.needs_login():
            return False
        try:
            with closing(db()) as con:
                user = self.current_user(con)
                if user:
                    if urlsplit(self.path).path.rstrip('/') == '/admin' and not user['is_admin']:
                        self.send_error(403)
                        return True
                    return False
        except sqlite3.Error as exc:
            print('Database error:', exc, flush=True)
        self.send_response(302)
        self.send_header('Location', '/#signup')
        self.send_header('Content-Length', '0')
        self.end_headers()
        return True

    def rcc_settings(self):
        """RCCService asks its web site for settings (/Setting/QuietGet/RCCServiceRobot/?apiKey=...) when it
        starts and quits with exit code 1 if that request fails. An empty settings object keeps its defaults.
        Only this computer may ask."""
        if self.client_address[0] not in ('127.0.0.1', '::1', '::ffff:127.0.0.1'):
            return self.send_json(403, {'error': 'Forbidden.'})
        if self.command == 'POST':
            try:
                self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 65536))
            except (TypeError, ValueError):
                pass
        return self.send_json(200, self.flog_settings())

    def hidden_upload(self, path):
        """True when path is the file of an upload still waiting for review and the viewer is not its creator or an admin."""
        m = re.fullmatch(r'/assets/(?:items|audio)/(\d+)\.[A-Za-z0-9]+', path)
        if not m:
            return False
        item = next((i for i in load_items() if i.get('id') == int(m.group(1))), None)
        if not item or item.get('moderation') != 'pending':
            return False
        with closing(db()) as con:
            user = self.current_user(con)
        return not (user and (user['is_admin'] or user['id'] == item.get('creatorId')))

    def handle_game(self):
        """/game/PlaceLauncher.ashx (join status) and /game/join.ashx (the join script): what a game client calls."""
        parts = urlsplit(self.path)
        try:
            with closing(db()) as con:
                code, payload = gameservers.handle_game(con, parts.path.lower().rstrip('/'), parse_qs(parts.query),
                                                        self.current_user(con), gameservers.public_url(self.headers.get('Host')))
        except sqlite3.Error as exc:
            print('Database error:', exc, flush=True)
            code, payload = 500, {'error': 'Server error.'}
        except gameservers.GameError as exc:
            print('[join]', exc, flush=True)
            code, payload = 500, {'error': str(exc)}
        if isinstance(payload, str):   # a signed join script is plain text, not JSON
            return self.send_bytes(code, payload.encode('utf-8'), 'text/plain; charset=utf-8')
        return self.send_json(code, payload)

    def send_bytes(self, status, body, ctype):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def handle_asset(self):
        """/asset/?id=N (catalog item files, references rewritten to this site), /asset/place.ashx?id=N (place files),
        /asset/CharacterFetch.ashx?userId=N and /asset/BodyColors.ashx?userId=N (what a client wears)."""
        parts = urlsplit(self.path)
        route = parts.path.lower().rstrip('/')
        q = {k: v[0] for k, v in parse_qs(parts.query).items()}
        local = self.client_address[0] in ('127.0.0.1', '::1', '::ffff:127.0.0.1')
        base = gameservers.public_url(self.headers.get('Host'))
        try:
            with closing(db()) as con:
                user = self.current_user(con)
                if route == '/asset/place.ashx':
                    try:
                        pid = int(q.get('id'))
                    except (TypeError, ValueError):
                        return self.send_bytes(400, b'Bad id', 'text/plain')
                    code, res = places.asset_for(con, user, local, pid)
                    if code != 200:
                        return self.send_bytes(code, res.encode(), 'text/plain')
                    return self.send_bytes(200, res.read_bytes(), 'application/octet-stream')
                if route in ('/asset/characterfetch.ashx', '/asset/bodycolors.ashx'):
                    try:
                        uid = int(q.get('userId') or q.get('userid'))
                    except (TypeError, ValueError):
                        return self.send_bytes(400, b'Bad userId', 'text/plain')
                    row = con.execute('SELECT state FROM avatars WHERE user_id = ?', (uid,)).fetchone()
                    state = json.loads(row['state']) if row else rcc.default_state()
                    if route == '/asset/bodycolors.ashx':
                        return self.send_bytes(200, rcc.body_colors_xml(state).encode('utf-8'), 'text/xml; charset=utf-8')
                    hidden = {i.get('id') for i in load_items() if i.get('moderation') == 'pending'}
                    urls = ['%s/asset/BodyColors.ashx?userId=%d' % (base, uid)] + [
                        '%s/asset/?id=%s' % (base, i) for i in (state.get('worn') or []) if i not in hidden and rbxassets.find_file(i)]
                    return self.send_bytes(200, (';'.join(urls) + ';').encode('utf-8'), 'text/plain; charset=utf-8')
                if route == '/asset':
                    try:
                        aid = int(q.get('id'))
                    except (TypeError, ValueError):
                        return self.send_bytes(400, b'Bad id', 'text/plain')
                    item = next((i for i in load_items() if i.get('id') == aid), None)
                    if item and item.get('moderation') == 'pending' and not (user and (user['is_admin'] or user['id'] == item.get('creatorId'))):
                        return self.send_bytes(404, b'Asset not found.', 'text/plain')
                    f = rbxassets.find_file(aid)
                    if not f:
                        return self.send_bytes(404, b'Asset not found.', 'text/plain')
                    return self.send_bytes(200, rbxassets.rewrite(f.read_bytes(), base + '/'), 'application/octet-stream')
        except sqlite3.Error as exc:
            print('Database error:', exc, flush=True)
            return self.send_bytes(500, b'Server error', 'text/plain')
        return self.send_bytes(404, b'Not found', 'text/plain')

    def avatar_fetch(self):
        """/v1.1/avatar-fetch/?placeId=N&userId=N: the avatar the game RCC builds the player's character from."""
        q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        try:
            uid = int(q.get('userId') or q.get('userid'))
        except (TypeError, ValueError):
            return self.send_bytes(400, b'Bad userId', 'text/plain')
        with closing(db()) as con:
            row = con.execute('SELECT state FROM avatars WHERE user_id = ?', (uid,)).fetchone()
        try:
            state = json.loads(row['state']) if row else rcc.default_state()
        except ValueError:
            state = rcc.default_state()
        colors = state.get('colors') or {}
        brick = lambda part: rcc._brick(rcc._rgb(colors.get(part)))
        scales = state.get('scales') or {}
        return self.send_json(200, {
            'resolvedAvatarType': state.get('rig') if state.get('rig') in ('R6', 'R15') else 'R6',
            'accessoryVersionIds': [], 'equippedGearVersionIds': [], 'backpackGearVersionIds': [],
            'bodyColors': {'headColorId': brick('head'), 'torsoColorId': brick('torso'),
                           'rightArmColorId': brick('rightArm'), 'leftArmColorId': brick('leftArm'),
                           'rightLegColorId': brick('rightLeg'), 'leftLegColorId': brick('leftLeg')},
            'animations': {},
            'scales': {'Width': scales.get('width', 1), 'Height': scales.get('height', 1), 'Head': scales.get('head', 1),
                       'Depth': 1, 'Proportion': scales.get('proportion', 0), 'BodyType': scales.get('bodyType', 0)}})

    def players_info(self):
        """//game/players/N/: chat settings the chat scripts load (loadChatInfoInternal)."""
        return self.send_json(200, {'ChatFilter': 'blacklist', 'ChatFilterWhitelist': []})

    def social_request(self):
        """HandleSocialRequest.ashx: nobody is in any group, rank 0."""
        method = (parse_qs(urlsplit(self.path).query).get('method') or [''])[0].lower()
        if method == 'isingroup' or method == 'isfriendswith' or method == 'isbestfriendswith':
            body = b'<Value Type="boolean">false</Value>'
        else:
            body = b'<Value Type="integer">0</Value>'
        return self.send_bytes(200, body, 'text/xml; charset=utf-8')

    # Fast log flags: make the client and the game RCC print network / join details. Flags this build does not
    # know are ignored. Turn off with AGLET_FLOG=0.
    FLOG_FLAGS = {'FLogNetwork': '7', 'FLogReplicator': '7', 'FLogNetworkJoin': '7', 'FLogRakNet': '7',
                  'FLogSecurity': '7', 'FLogPlayers': '7', 'FLogNetworkAuth': '7',
                  'FLogNetworkServer': '7', 'FLogNetworkReplicator': '7', 'FLogNetworkInit': '7',
                  'FLogServerReplicator': '7', 'FLogPlayer': '7', 'FLogDisconnect': '7',
                  'FLogJoin': '7', 'FLogCloseDataModel': '7'}

    def flog_settings(self):  # diag7
        if os.environ.get('AGLET_FLOG') == '0':
            return {}
        d = dict(self.FLOG_FLAGS)
        try:
            folder = Path(os.environ.get('AGLET_CLIENT_DIR') or ROOT / 'Client')
            f = folder / 'RobloxPlayerBeta_patched.exe'
            h = hashlib.md5(f.read_bytes()).hexdigest() if f.is_file() else ''
            if h:
                for k in ('WindowsPlayerBetaMD5', 'WindowsMD5', 'MacMD5'):
                    d[k] = h
        except Exception:
            pass
        for k in ('AslrPmcPermyriad', 'AslrPmc'):
            for pre in ('DFInt', 'FInt'):
                d[pre + k] = '0'
        # diag8: more log channels, plus the local-RCC debug flags
        for n in 'Network NetworkJoin NetworkReplicator NetworkPeer NetworkSchema NetworkReadItem NetworkStreaming NetworkCache NetworkOwnership Replicator Replication ReplicationCall ClientReplicator ServerReplicator ReplicatorAdded RakNet Raknet RakNetDisconnect RakNetExploit Join ServerJoin ClientJoin_All JoinConfigLog JoinTimeCounters Hash HashRejected HashStats HashNew HashLocal HashMisc HashGold Security SecurityKey SecurityKeyDuringJoin SecurityKeyMismatch SecurityKeyRejected SecurityMismatch SecurityDev SecurityException SecurityDataUpdater Kick ServerLuaKick ServerDisconnectReason Disconnect DisconnectReport2 ClientDisconnectReason PlayerDisconnecting Players PlayersService PlayerAdded PlayerAddedEarly PlayerRemoving PlayerInstalled PlayerConnecting PlayerConnect Ticket TicketProcessed Authentication ClientLoad ClientNetwork NetPmc NetPmcError NetPmcPending PmcModified DataModel DataModelJob DataModelArbiter Player PlayerlessDuringJoin ServerPlayerFilterConfig'.split():
            d['FLog' + n] = '7'
            d['DFLog' + n] = '7'
        # diag10: anti-cheat / challenge settings off
        for n in ('NewChallenges', 'ChallengeActions', 'AacReportPerMyriad', 'DisconnectReportPermyriad', 'AslrPmcPermyriad'):
            for pre, val in (('DFFlag', 'False'), ('FFlag', 'False'), ('DFInt', '0'), ('FInt', '0'), ('DFString', ''), ('FString', '')):
                d[pre + n] = val
        # diag16: script hash / security flags
        for pre in ('FFlag', 'DFFlag', 'SFFlag'):
            d[pre + 'VerifyScriptHash'] = 'False'
        for pre in ('FLog', 'DFLog'):
            for n in ('ScriptSecurityError', 'VerifyScriptHash'):
                d[pre + n] = '7'
        d['FFlagDebugLocalRccServerConnection'] = 'True'
        d['DFFlagDebugLocalRccServerConnection'] = 'True'
        d['DFFlagDebugDisableTimeoutDisconnect'] = 'True'
        d['FFlagDebugDisableTimeoutDisconnect'] = 'True'
        return d

    def product_info(self):
        """/marketplace/productinfo?assetId=N: the info the loading screen and MarketplaceService ask for."""
        q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
        try:
            aid = int(q.get('assetId') or q.get('assetid'))
        except (TypeError, ValueError):
            return self.send_json(400, {'error': 'Bad assetId'})
        with closing(db()) as con:
            row = con.execute('SELECT name, description, owner_id FROM places WHERE id = ?', (aid,)).fetchone()
        return self.send_json(200, {
            'AssetId': aid, 'ProductId': aid, 'Name': row['name'] if row else 'Asset %d' % aid,
            'Description': row['description'] if row else '', 'AssetTypeId': 9,
            'Creator': {'Id': row['owner_id'] if row else 1, 'Name': 'AGLET', 'CreatorType': 'User',
                        'CreatorTargetId': row['owner_id'] if row else 1},
            'IconImageAssetId': 0, 'Created': '2017-01-01T00:00:00Z', 'Updated': '2017-01-01T00:00:00Z',
            'PriceInRobux': None, 'PriceInTickets': None, 'Sales': 0, 'IsNew': False, 'IsForSale': False,
            'IsPublicDomain': False, 'IsLimited': False, 'IsLimitedUnique': False, 'Remaining': None,
            'MinimumMembershipLevel': 0, 'ContentRatingTypeId': 0})

    _md5_cache = {}

    def client_md5s(self):
        """MD5 of every RobloxPlayerBeta*.exe in the Client folder (the patched one has its own hash)."""
        out = []
        folder = Path(os.environ.get('AGLET_CLIENT_DIR') or ROOT / 'Client')
        for f in sorted(folder.glob('RobloxPlayerBeta*.exe')) if folder.is_dir() else []:
            key = (str(f), f.stat().st_mtime)
            if key not in self._md5_cache:
                self._md5_cache[key] = hashlib.md5(f.read_bytes()).hexdigest()
            out.append(self._md5_cache[key])
        return out

    def rcc_security(self, low):
        """RCC downloads which client builds it accepts (versioncompatibility.api host). An empty list = every client is dropped."""
        if low == '/getallowedmd5hashes':
            data = self.client_md5s() + ['c69dd7a97028338d58f0b49304be8d91', 'random']
        elif low in ('/getallowedsecuritykeys', '/getsecuritykeys'):
            data = ['test', '^7O^lE^', '^7O^lE^\u0011', 'dev', '0.1.0.0', '0.1.0.1', '0.1.0.2']
        else:
            data = ['0.%d.%dpcplayer' % (a, b) for a in range(200, 330) for b in (0, 1)] + ['INTERNALiosapp', '2.271.0androidapp']
        return self.send_json(200, {'data': data})

    def rcc_validate(self):
        """RCC asks this for every joining player (/universes/validate-place-join, /game/validate-place-join). 'true' = let them in."""
        return self.send_bytes(200, b'true', 'text/plain')

    def do_GET(self):
        path = urlsplit(self.path).path
        low = path.lower()
        norm = re.sub(r'/{2,}', '/', low)          # the RCC asks for //game/players/1/
        if norm.startswith('/gametransactions/getpendingtransactions'):
            return self.send_json(200, [])
        if norm.startswith('/marketplace/productinfo'):
            return self.product_info()
        if norm.startswith('/v1.1/avatar-fetch'):
            return self.avatar_fetch()
        if re.fullmatch(r'/game/players/\d+/?', norm):
            return self.players_info()
        if norm == '/game/luawebservice/handlesocialrequest.ashx':
            return self.social_request()
        if norm.startswith('/userblock/getblockedusers'):
            return self.send_json(200, {'success': True, 'userList': [], 'total': 0})
        if low in ('/universes/validate-place-join', '/game/validate-place-join'):
            return self.rcc_validate()
        if norm.rstrip('/') in ('/getallowedmd5hashes', '/getallowedsecurityversions', '/getallowedsecuritykeys', '/getsecuritykeys'):
            return self.rcc_security(norm.rstrip('/'))
        if low == '/login/negotiate.ashx':
            return self.send_bytes(200, b'0', 'text/plain')
        if low.startswith('/game/'):
            return self.handle_game()
        if low == '/asset' or low.startswith('/asset/'):
            return self.handle_asset()
        if low.startswith('/assets/') and low.endswith('.rbxl'):
            return self.send_error(404)        # place templates are copied by the server, not downloaded
        if path == '/assets/games.json':
            try:
                base = json.loads((ROOT / 'assets' / 'games.json').read_text(encoding='utf-8') or '[]')
            except (OSError, ValueError):
                base = []
            with closing(db()) as con:
                return self.send_json(200, (base if isinstance(base, list) else []) + places.games_listing(con))
        if self.hidden_upload(urlsplit(self.path).path):
            return self.send_error(404)
        if urlsplit(self.path).path == '/assets/catalog.json':
            return self.send_json(200, [i for i in load_items() if is_released(i)])
        if urlsplit(self.path).path.startswith('/api/'):
            return self.handle_api('GET')
        if urlsplit(self.path).path.lower().startswith('/setting/'):
            return self.rcc_settings()
        if self.gate():
            return None
        return super().do_GET()

    def do_HEAD(self):
        if self.gate():
            return None
        return super().do_HEAD()

    def do_POST(self):
        if urlsplit(self.path).path.lower().rstrip('/') == '/user/multi-following-exists':
            try:
                self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 65536))
            except (TypeError, ValueError):
                pass
            return self.send_json(200, {'success': True, 'statuses': [], 'followings': []})
        if urlsplit(self.path).path.lower() in ('/universes/validate-place-join', '/game/validate-place-join'):
            return self.rcc_validate()
        if urlsplit(self.path).path.lower() == '/login/negotiate.ashx':   # client login handshake: any ticket will do
            return self.send_bytes(200, b'0', 'text/plain')
        if urlsplit(self.path).path.startswith('/api/'):
            return self.handle_api('POST')
        if urlsplit(self.path).path.lower().startswith('/game/'):
            return self.handle_game()
        if urlsplit(self.path).path.lower().startswith(('/setting/', '/error/')):
            return self.rcc_settings()
        return self.send_error(405)

    def end_headers(self):
        self.send_header('X-Content-Type-Options', 'nosniff')
        # Development site: always fetch current HTML/CSS/JS while iterating.
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        super().end_headers()

def set_admin(username, value):
    init_db()
    with closing(db()) as con:
        cur = con.execute('UPDATE users SET is_admin = ? WHERE username_key = ? AND is_guest = 0', (1 if value else 0, username.lower()))
        con.commit()
    print(('Admin granted to ' if value else 'Admin removed from ') + username if cur.rowcount else 'No such user: ' + username)

if __name__ == '__main__':
    if len(sys.argv) in (4, 5) and sys.argv[1] == 'give' and sys.argv[3].lstrip('-').isdigit():
        give_currency(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) == 5 else 0)
        sys.exit(0)
    if len(sys.argv) == 3 and sys.argv[1] in ('ban', 'unban'):
        set_ban(sys.argv[2], sys.argv[1] == 'ban')
        sys.exit(0)
    if len(sys.argv) == 3 and sys.argv[1] in ('verify', 'unverify'):
        set_verified(sys.argv[2], sys.argv[1] == 'verify')
        sys.exit(0)
    if len(sys.argv) == 3 and sys.argv[1] in ('makeadmin', 'removeadmin'):
        set_admin(sys.argv[2], sys.argv[1] == 'makeadmin')
        sys.exit(0)
    port = int(os.environ.get('PORT', '8000'))
    host = os.environ.get('HOST', '127.0.0.1')
    if DB_PATH.exists():
        try:  # keep a copy of the database from before this start, in case a file ever gets overwritten
            import shutil
            with closing(db()) as _c:
                _c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            shutil.copy2(DB_PATH, ROOT / 'aglet.db.bak')
        except Exception as exc:
            print(f'Could not back up the database: {exc}', flush=True)
    init_db()
    gameservers.start_monitor()
    try:
        httpd = ThreadingHTTPServer((host, port), Handler)
    except OSError as exc:
        print(f'Cannot listen on {host}:{port}: {exc}', flush=True)
        print('Something else is already using that port. Close it, or pick another port with PORT=8000.', flush=True)
        sys.exit(1)
    print(f'Database: {DB_PATH}', flush=True)
    shown = '' if port == 80 else f':{port}'
    print(f'Open http://localhost{shown}/  (or http://aglets.com{shown}/ once the hosts entry exists)  Ctrl+C to stop', flush=True)
    httpd.serve_forever()