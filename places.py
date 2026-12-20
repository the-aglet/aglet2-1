"""Places: the template catalogue, creating a place from a template, the place file store and /api/places/*.

A place is a row in the `places` table (created by tiers.py) plus a file PlaceFiles/<id>.rbxl.
Creating a place copies one of the .rbxl files in assets/templatePlaces/ to that path. The game server
(gameservers.py) later loads that file with RCC, and /asset/?id=<placeId> serves it.
"""
import base64
import binascii
import datetime
import os
import re
import time
from pathlib import Path

import tiers
from tiers import PerkError, TIERS, tier_of, clean_name

ROOT = Path(__file__).resolve().parent
TEMPLATE_DIR = ROOT / 'assets' / 'templatePlaces'
PLACE_DIR = ROOT / 'PlaceFiles'
MAX_UPLOAD_BYTES = 30 * 1024 * 1024          # a .rbxl uploaded with /api/places/upload
UPLOAD_MAX_BODY = 42 * 1024 * 1024           # same limit once base64 encoded

# (key used by the create page + thumbnail name, label, possible file names without the .rbxl)
TEMPLATES = [
    ('StartingPlace', 'Starting Place', ['StarterPlace', 'StartingPlace']),
    ('Combat', 'Combat', ['Combat']),
    ('Western', 'Western', ['Western']),
    ('Suburban', 'Suburban', ['Suburban']),
    ('LineRunner', 'Line Runner', ['LineRunner']),
    ('TeamFFAArena', 'Team/FFA Arena', ['TeamFFAArena']),
    ('CaptureTheFlag', 'Capture the Flag', ['CaptureTheFlag']),
    ('City', 'City', ['City']),
    ('FlatTerrain', 'Flat Terrain', ['FlatTerrain']),
    ('Castle', 'Castle', ['Castle']),
    ('PirateIsland', 'Pirate Island', ['PirateIsland']),
    ('Racing', 'Racing', ['ClassicRacing', 'Racing']),
    ('Baseplate', 'Baseplate', ['Baseplate']),
]
GENRES = {'all', 'adventure', 'building', 'comedy', 'fighting', 'fps', 'horror', 'medieval', 'military',
          'naval', 'rpg', 'sci-fi', 'sports', 'town-and-city', 'western'}
CLIENT_YEARS = (2017, 2018, 2020, 2021)
DEVICES = ('computer', 'phone', 'tablet', 'console')
ACCESS = ('Everyone', 'OwnerOnly')


class PlaceError(PerkError):
    """Shown to the user as a 400 (a PerkError subclass so the perks page shows it too)."""


def _norm(name):
    return re.sub(r'[^a-z0-9]', '', name.lower())


def template_file(key):
    """Path of the .rbxl for a template key, or None when the file is not in assets/templatePlaces."""
    entry = next((t for t in TEMPLATES if t[0] == key), None)
    if not entry or not TEMPLATE_DIR.is_dir():
        return None
    wanted = {_norm(n) for n in entry[2]}
    for f in sorted(TEMPLATE_DIR.iterdir()):
        if f.is_file() and f.suffix.lower() == '.rbxl' and _norm(f.stem) in wanted:
            return f
    return None


def template_list():
    out = []
    for key, label, _ in TEMPLATES:
        f = template_file(key)
        out.append({'key': key, 'name': label, 'available': bool(f), 'image': '/assets/templates/%s.webp' % key,
                    'bytes': f.stat().st_size if f else 0})
    return out


def looks_like_place(data):
    """True for a binary (<roblox!) or XML (<roblox ...>) place file."""
    head = data[:256].lstrip(b'\xef\xbb\xbf \r\n\t')
    return head.startswith(b'<roblox!') or head.startswith(b'<roblox ') or (head.startswith(b'<?xml') and b'<roblox' in data[:2048])


def place_path(place_id):
    return PLACE_DIR / ('%d.rbxl' % int(place_id))


def _write_place_file(place_id, data):
    PLACE_DIR.mkdir(exist_ok=True)
    target = place_path(place_id)
    tmp = target.with_suffix('.tmp')
    tmp.write_bytes(data)
    os.replace(tmp, target)


def init(con):
    cols = {r['name'] for r in con.execute('PRAGMA table_info(places)')}
    add = [('template', "TEXT NOT NULL DEFAULT ''"), ('genre', "TEXT NOT NULL DEFAULT 'all'"),
           ('max_players', 'INTEGER NOT NULL DEFAULT 10'), ('client_year', 'INTEGER NOT NULL DEFAULT 2017'),
           ('comments', 'INTEGER NOT NULL DEFAULT 1'), ('devices', "TEXT NOT NULL DEFAULT 'computer,phone,tablet'"),
           ('uncopylocked', 'INTEGER NOT NULL DEFAULT 0'), ('active', 'INTEGER NOT NULL DEFAULT 1'),
           ('access', "TEXT NOT NULL DEFAULT 'Everyone'"), ('updated_at', 'INTEGER NOT NULL DEFAULT 0'),
           ('visits', 'INTEGER NOT NULL DEFAULT 0'), ('file_version', 'INTEGER NOT NULL DEFAULT 0')]
    for name, decl in add:
        if name not in cols:
            con.execute('ALTER TABLE places ADD COLUMN %s %s' % (name, decl))
    con.commit()
    PLACE_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------- creating / editing

def _opt_int(d, key, lo, hi, default):
    v = d.get(key)
    if v in (None, ''):
        return default
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise PlaceError('%s must be a number.' % key)
    if not lo <= v <= hi:
        raise PlaceError('%s must be between %d and %d.' % (key, lo, hi))
    return v


def _settings(d, cfg, current=None):
    """Validated settings from a create/update payload; missing keys keep `current` (or the defaults)."""
    cur = dict(current or {})
    mega = bool(d['mega']) if 'mega' in d else bool(cur.get('mega', 0))
    if mega and not cfg['mega']:
        raise PlaceError('Mega Places need Builders Club.')
    out = {'mega': 1 if mega else 0}
    if 'description' in d or not current:
        out['description'] = str(d.get('description') or '')[:1000]
    genre = str(d.get('genre', cur.get('genre', 'all'))).lower()
    if genre not in GENRES:
        raise PlaceError('Unknown genre.')
    out['genre'] = genre
    out['max_players'] = _opt_int(d, 'maxPlayers', 1, 200 if mega else 50, cur.get('max_players', 10))
    if not mega and out['max_players'] > 50:
        raise PlaceError('Only Mega Places can hold more than 50 players.')
    out['client_year'] = _opt_int(d, 'clientYear', 2017, 2021, cur.get('client_year', 2017))
    if out['client_year'] not in CLIENT_YEARS:
        raise PlaceError('Unknown client year.')
    out['comments'] = 1 if d.get('comments', bool(cur.get('comments', 1))) in (True, 1, 'true') else 0
    devices = d.get('devices', str(cur.get('devices', 'computer,phone,tablet')).split(','))
    if isinstance(devices, str):
        devices = devices.split(',')
    devices = [x for x in devices if x in DEVICES]
    if not devices:
        raise PlaceError('Pick at least one playable device.')
    out['devices'] = ','.join(sorted(set(devices), key=DEVICES.index))
    out['uncopylocked'] = 1 if d.get('uncopylocked', bool(cur.get('uncopylocked', 0))) in (True, 1, 'true') else 0
    access = d.get('access', cur.get('access', 'Everyone'))
    if access not in ACCESS:
        raise PlaceError('Unknown access setting.')
    out['access'] = access
    price = d.get('price', d.get('accessPrice', cur.get('access_price', 0)))
    try:
        price = int(price or 0)
    except (TypeError, ValueError):
        raise PlaceError('Paid Access price must be a whole number.')
    if price < 0 or price > 1_000_000:
        raise PlaceError('Paid Access price must be between 0 and 1,000,000 Robux.')
    out['access_price'] = price
    return out


def create(con, user, d):
    """Create a place from a template. Returns the new place id. Raises PerkError for anything the user can fix."""
    t = tiers.need(user, 'places', '')
    cfg = TIERS[t]
    name = clean_name(d.get('name'), 3, 100)
    key = str(d.get('template') or 'Baseplate')
    if not any(k == key for k, _, _ in TEMPLATES):
        raise PlaceError('Unknown template.')
    src = template_file(key)
    if not src:
        raise PlaceError('The %s template is not installed on this server (no matching .rbxl in assets/templatePlaces).' % key)
    data = src.read_bytes()
    if not looks_like_place(data):
        raise PlaceError('The %s template file is not a valid place file.' % src.name)
    s = _settings(d, cfg)
    now = int(time.time())
    con.execute('BEGIN IMMEDIATE')
    try:
        n = con.execute('SELECT COUNT(*) FROM places WHERE owner_id = ?', (user['id'],)).fetchone()[0]
        if n >= cfg['places']:
            raise PlaceError('Your %s allows %d active place%s. Delete one or upgrade for more.'
                             % (cfg['name'], cfg['places'], '' if cfg['places'] == 1 else 's'))
        cur = con.execute(
            'INSERT INTO places (owner_id, name, description, mega, access_price, created_at, template, genre, max_players, '
            'client_year, comments, devices, uncopylocked, access, updated_at, file_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)',
            (user['id'], name, s['description'], s['mega'], s['access_price'], now, key, s['genre'], s['max_players'],
             s['client_year'], s['comments'], s['devices'], s['uncopylocked'], s['access'], now))
        pid = cur.lastrowid
        _write_place_file(pid, data)
        con.commit()
    except BaseException:
        con.rollback()
        raise
    return pid


def update(con, user, d):
    pid = _int(d.get('id'))
    row = _owned(con, user, pid)
    cfg = TIERS[tier_of(user)]
    s = _settings(d, cfg, row)
    if 'name' in d:
        s['name'] = clean_name(d.get('name'), 3, 100)
    if 'active' in d:
        s['active'] = 1 if d['active'] in (True, 1, 'true') else 0
    s['updated_at'] = int(time.time())
    cols = ', '.join('%s = ?' % k for k in s)
    con.execute('UPDATE places SET %s WHERE id = ?' % cols, list(s.values()) + [pid])
    con.commit()
    return pid


def upload(con, user, d):
    """Replace a place's file with a .rbxl the owner uploads (base64 in d['file'])."""
    pid = _int(d.get('id'))
    _owned(con, user, pid)
    try:
        data = base64.b64decode(str(d.get('file') or ''), validate=False)
    except (binascii.Error, ValueError):
        raise PlaceError('The file could not be read.')
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise PlaceError('The place file must be between 1 byte and %d MB.' % (MAX_UPLOAD_BYTES // 1048576))
    if not looks_like_place(data):
        raise PlaceError('That is not a Roblox place file (.rbxl).')
    _write_place_file(pid, data)
    con.execute('UPDATE places SET file_version = file_version + 1, updated_at = ? WHERE id = ?', (int(time.time()), pid))
    con.commit()
    return pid


def delete(con, user, d):
    pid = _int(d.get('id'))
    _owned(con, user, pid)
    try:
        import gameservers
        gameservers.close_place(con, pid)
    except ImportError:
        pass
    con.execute('DELETE FROM personal_servers WHERE place_id = ?', (pid,))
    con.execute('DELETE FROM place_access WHERE place_id = ?', (pid,))
    if _has_table(con, 'join_tickets'):
        con.execute('DELETE FROM join_tickets WHERE place_id = ?', (pid,))
    con.execute('DELETE FROM places WHERE id = ?', (pid,))
    con.commit()
    try:
        place_path(pid).unlink()
    except OSError:
        pass


def _has_table(con, name):
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        raise PlaceError('Bad request.')


def _owned(con, user, pid):
    row = con.execute('SELECT * FROM places WHERE id = ?', (pid,)).fetchone()
    if not row or (row['owner_id'] != user['id'] and not user['is_admin']):
        raise PlaceError('That place does not exist or is not yours.')
    return row


# ---------------------------------------------------------------- reading

def can_play(con, user, row):
    """(ok, reason). Guests may play free places; paid places need an account that bought access."""
    if user and (row['owner_id'] == user['id'] or user['is_admin']):
        return True, ''
    if not row['active'] or row['access'] == 'OwnerOnly':
        return False, 'This place is not available right now.'
    if row['access_price'] > 0:
        if not user or user['is_guest']:
            return False, 'Sign up for a free account to buy access to this place.'
        if not con.execute('SELECT 1 FROM place_access WHERE place_id = ? AND user_id = ?', (row['id'], user['id'])).fetchone():
            return False, 'You need to buy access to this place first (%d Robux).' % row['access_price']
    return True, ''


def place_dict(row, owner_name=None, players=0):
    return {'id': row['id'], 'name': row['name'], 'description': row['description'], 'creator': owner_name,
            'creatorId': row['owner_id'], 'template': row['template'], 'genre': row['genre'],
            'maxPlayers': row['max_players'], 'clientYear': row['client_year'], 'comments': bool(row['comments']),
            'devices': row['devices'].split(','), 'uncopylocked': bool(row['uncopylocked']), 'active': bool(row['active']),
            'access': row['access'], 'price': row['access_price'], 'mega': bool(row['mega']), 'visits': row['visits'],
            'createdAt': row['created_at'], 'updatedAt': row['updated_at'] or row['created_at'],
            'fileVersion': row['file_version'], 'hasFile': place_path(row['id']).is_file(), 'playing': players,
            'image': '/assets/templates/%s.webp' % row['template'] if row['template'] else ''}


def _players(con, ids):
    if not ids or not _has_table(con, 'game_servers'):
        return {}
    q = ','.join('?' * len(ids))
    return {r['place_id']: r['n'] for r in con.execute(
        "SELECT place_id, SUM(players) AS n FROM game_servers WHERE status = 'running' AND place_id IN (%s) GROUP BY place_id" % q, ids)}


def games_listing(con):
    """Places in the shape assets/games.json uses, so created places show up on /games."""
    rows = con.execute("SELECT p.*, u.username FROM places p JOIN users u ON u.id = p.owner_id "
                       "WHERE p.active = 1 AND p.access = 'Everyone' ORDER BY p.id DESC LIMIT 500").fetchall()
    live = _players(con, [r['id'] for r in rows])
    out = []
    for r in rows:
        out.append({'id': 'place-%d' % r['id'], 'placeId': r['id'], 'name': r['name'], 'creator': r['username'], 'genre': r['genre'],
                    'image': '/assets/templates/%s.webp' % r['template'] if r['template'] else '',
                    'playerCount': live.get(r['id'], 0), 'likes': 0, 'dislikes': 0, 'favoriteCount': 0,
                    'updatedAt': datetime.datetime.fromtimestamp(r['updated_at'] or r['created_at'], datetime.timezone.utc).isoformat(),
                    'recommended': False})
    return out


def asset_for(con, user, is_local, asset_id):
    """(status, Path or message) for /asset/?id=N. Place files go to the game server (local), the owner, admins
    and anyone when the place is uncopylocked."""
    row = con.execute('SELECT * FROM places WHERE id = ?', (asset_id,)).fetchone()
    if not row:
        return 404, 'Asset not found.'
    allowed = is_local or row['uncopylocked'] or (user and (user['id'] == row['owner_id'] or user['is_admin']))
    if not allowed:
        return 403, 'This place is copylocked.'
    f = place_path(asset_id)
    if not f.is_file():
        return 404, 'The place has no file.'
    return 200, f


# ---------------------------------------------------------------- /api/places/*

def handle(h, con, route, method, user, d):
    """Returns (status, payload) for /api/places and /api/places/<name>."""
    name = route[len('/api/places'):].strip('/')
    try:
        if name == 'templates' and method == 'GET':
            return 200, {'templates': template_list()}
        if name == 'public' and method == 'GET':
            return 200, {'places': games_listing(con)}
        m = re.fullmatch(r'(\d+)', name)
        if m and method == 'GET':
            row = con.execute('SELECT p.*, u.username FROM places p JOIN users u ON u.id = p.owner_id WHERE p.id = ?', (int(m.group(1)),)).fetchone()
            ok, why = can_play(con, user, row) if row else (False, '')
            if not row or not (ok or row['access'] == 'Everyone' and row['active']):
                return 404, {'error': 'That place does not exist.'}
            info = place_dict(row, row['username'], _players(con, [row['id']]).get(row['id'], 0))
            info['canPlay'], info['reason'] = ok, why
            if not (user and (user['id'] == row['owner_id'] or user['is_admin'])):
                info.pop('hasFile', None)
            return 200, {'place': info}
        if not user:
            return 401, {'error': 'Log in first.'}
        if name == 'mine' and method == 'GET':
            rows = con.execute('SELECT * FROM places WHERE owner_id = ? ORDER BY id DESC', (user['id'],)).fetchall()
            live = _players(con, [r['id'] for r in rows])
            cfg = TIERS[tier_of(user)]
            return 200, {'places': [place_dict(r, user['username'], live.get(r['id'], 0)) for r in rows],
                         'limit': cfg['places'], 'tier': cfg['name']}
        if method != 'POST':
            return 404, {'error': 'Not found.'}
        if name == 'create':
            pid = create(con, user, d)
            return 200, {'id': pid, 'url': '/games?place=%d' % pid}
        if name == 'update':
            return 200, {'id': update(con, user, d)}
        if name == 'upload':
            return 200, {'id': upload(con, user, d)}
        if name == 'delete':
            delete(con, user, d)
            return 200, {'ok': True}
        return 404, {'error': 'Not found.'}
    except PerkError as e:
        return 400, {'error': str(e)}
    except OSError as e:
        print('[places] file error:', e, flush=True)
        return 500, {'error': 'The place file could not be written on the server.'}
