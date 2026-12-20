"""Membership perks: every tier (0 free, 1 BC, 2 TBC, 3 OBC) gets exactly what the benefits table says.
Edit TIERS to change a number. Server.py calls init(con) at startup and handle() for /api/perks/*."""
import re, shutil, time, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIERS = {   # places = active places, cut = % of Paid Access sales the creator keeps
    0: dict(name='Free Account', places=1, daily=0, cut=10, sell=False, ads=True, hat=False, gear=False,
            badges=False, beta=False, servers=False, trade=False, mega=False),
    1: dict(name='Builders Club', places=10, daily=15, cut=70, sell=True, ads=False, hat=True, gear=False,
            badges=True, beta=True, servers=True, trade=True, mega=True),
    2: dict(name='Turbo Builders Club', places=25, daily=35, cut=70, sell=True, ads=False, hat=True, gear=True,
            badges=True, beta=True, servers=True, trade=True, mega=True),
    3: dict(name='Outrageous Builders Club', places=100, daily=60, cut=70, sell=True, ads=False, hat=True, gear=True,
            badges=True, beta=True, servers=True, trade=True, mega=True),
}
BETA_FEATURES = ['New Avatar Editor Preview', 'Group Wall Preview', 'Dark Catalog Theme']
# === CHOOSE THE PERK HATS HERE ===
# Use catalog item NUMBERS (the #1, #2, #3 shown in /admin > Edit Items). Hats go to every Builders Club
# tier when they press Claim, gear to TBC and OBC. Example: PERK_HATS = [1, 3, 4]
PERK_HATS = [9, 10, 11]
PERK_GEAR = [8]
PERK_ITEMS = {'hat': PERK_HATS, 'gear': PERK_GEAR}

class PerkError(Exception):
    pass

def init(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS places (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '', mega INTEGER NOT NULL DEFAULT 0, access_price INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS place_access (place_id INTEGER NOT NULL, user_id INTEGER NOT NULL, UNIQUE(place_id, user_id));
    CREATE TABLE IF NOT EXISTS user_badges (id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id INTEGER NOT NULL, name TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS personal_servers (id INTEGER PRIMARY KEY AUTOINCREMENT, place_id INTEGER NOT NULL, owner_id INTEGER NOT NULL,
        name TEXT NOT NULL, created_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS user_trades (id INTEGER PRIMARY KEY AUTOINCREMENT, from_id INTEGER NOT NULL, to_id INTEGER NOT NULL,
        give INTEGER NOT NULL, ask INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open', created_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS perk_claims (user_id INTEGER NOT NULL, perk TEXT NOT NULL, UNIQUE(user_id, perk));
    ''')
    con.commit()

def tier_of(user):
    now = int(time.time())
    return user['bc_type'] if user['bc_type'] and user['bc_expires'] > now else 0

def need(user, perk, msg):
    if user['is_guest']:
        raise PerkError('Sign up for a free account first.')
    t = tier_of(user)
    if not TIERS[t][perk]:
        raise PerkError(msg + ' Upgrade to Builders Club to unlock this.')
    return t

def clean_name(v, lo=3, hi=50):
    s = re.sub(r'\s+', ' ', str(v or '').strip())
    if not lo <= len(s) <= hi:
        raise PerkError('The name must be %d to %d characters.' % (lo, hi))
    return s

def rows(con, sql, *a):
    return [dict(r) for r in con.execute(sql, a)]

def summary(con, user):
    t = tier_of(user); cfg = TIERS[t]; uid = user['id']
    claims = {r['perk'] for r in con.execute('SELECT perk FROM perk_claims WHERE user_id = ?', (uid,))}
    return {
        'tier': t, 'cfg': cfg, 'tiers': {str(k): v for k, v in TIERS.items()}, 'robux': user['robux'], 'beta': BETA_FEATURES,
        'places': rows(con, 'SELECT * FROM places WHERE owner_id = ? ORDER BY id DESC', uid),
        'badges': rows(con, 'SELECT * FROM user_badges WHERE owner_id = ? ORDER BY id DESC', uid),
        'servers': rows(con, 'SELECT s.*, p.name AS place FROM personal_servers s JOIN places p ON p.id = s.place_id WHERE s.owner_id = ? ORDER BY s.id DESC', uid),
        'claimed': sorted(c for c in claims if c in PERK_ITEMS), 'betaOn': sorted(c[5:] for c in claims if c.startswith('beta:')),
        'trades': rows(con, 'SELECT t.*, a.username AS from_name, b.username AS to_name FROM user_trades t JOIN users a ON a.id = t.from_id '
                            'JOIN users b ON b.id = t.to_id WHERE t.from_id = ? OR t.to_id = ? ORDER BY t.id DESC LIMIT 30', uid, uid),
        'storePlaces': rows(con, 'SELECT p.id, p.name, p.access_price, u.username AS owner FROM places p JOIN users u ON u.id = p.owner_id '
                                 'WHERE p.access_price > 0 AND p.owner_id != ? ORDER BY p.id DESC LIMIT 20', uid),
        'owned': [r['place_id'] for r in con.execute('SELECT place_id FROM place_access WHERE user_id = ?', (uid,))],
    }

def create_place(con, user, d):
    """Used by the perks page. The real work (template copy, limits, settings) lives in places.py."""
    import places
    places.create(con, user, d)

def delete_row(con, user, table, rid, col='owner_id'):
    if table == 'places':
        import places
        return places.delete(con, user, {'id': rid})   # also removes the place file and stops its game servers
    con.execute('DELETE FROM %s WHERE id = ? AND %s = ?' % (table, col), (rid, user['id']))
    con.commit()

def create_badge(con, user, d):
    need(user, 'badges', 'Only Builders Club members can create badges.')
    con.execute('INSERT INTO user_badges (owner_id, name, description, created_at) VALUES (?,?,?,?)',
                (user['id'], clean_name(d.get('name')), str(d.get('description', ''))[:300], int(time.time())))
    con.commit()

def create_server(con, user, d):
    need(user, 'servers', 'Personal Servers are for Builders Club members.')
    pid = int(d.get('place'))
    if not con.execute('SELECT 1 FROM places WHERE id = ? AND owner_id = ?', (pid, user['id'])).fetchone():
        raise PerkError('Pick one of your own places.')
    con.execute('INSERT INTO personal_servers (place_id, owner_id, name, created_at) VALUES (?,?,?,?)',
                (pid, user['id'], clean_name(d.get('name')), int(time.time())))
    con.commit()

def buy_access(con, user, d):
    """Paid Access: the buyer pays the price, the creator receives their tier's cut (10% free, 70% Builders Club)."""
    if user['is_guest']:
        raise PerkError('Sign up for a free account first.')
    con.execute('BEGIN IMMEDIATE')
    try:
        p = con.execute('SELECT * FROM places WHERE id = ? AND access_price > 0', (int(d.get('place')),)).fetchone()
        if not p or p['owner_id'] == user['id']:
            raise PerkError('That place cannot be bought.')
        if con.execute('SELECT 1 FROM place_access WHERE place_id = ? AND user_id = ?', (p['id'], user['id'])).fetchone():
            raise PerkError('You already have access.')
        me = con.execute('SELECT robux FROM users WHERE id = ?', (user['id'],)).fetchone()
        if me['robux'] < p['access_price']:
            raise PerkError('Not enough Robux.')
        owner = con.execute('SELECT * FROM users WHERE id = ?', (p['owner_id'],)).fetchone()
        cut = p['access_price'] * TIERS[tier_of(owner)]['cut'] // 100
        con.execute('UPDATE users SET robux = robux - ? WHERE id = ?', (p['access_price'], user['id']))
        con.execute('UPDATE users SET robux = robux + ? WHERE id = ?', (cut, owner['id']))
        con.execute('INSERT INTO place_access (place_id, user_id) VALUES (?,?)', (p['id'], user['id']))
        con.commit()
    except BaseException:
        con.rollback(); raise

def claim_item(con, user, d, load_items, save_items, lock):
    key = d.get('perk')
    if key not in PERK_ITEMS:
        raise PerkError('Unknown gift.')
    need(user, key, 'This is a membership gift.')
    ids = PERK_ITEMS[key]
    by_num = {i.get('num'): i.get('id') for i in load_items()}
    ids = [by_num[n] for n in ids if n in by_num]
    if not ids:
        raise PerkError('No %s has been set up yet.' % ('hats' if key == 'hat' else 'gear'))
    if con.execute('SELECT 1 FROM perk_claims WHERE user_id = ? AND perk = ?', (user['id'], key)).fetchone():
        raise PerkError('You already claimed this.')
    for iid in ids:
        if not con.execute('SELECT 1 FROM inventory WHERE user_id = ? AND item_id = ?', (user['id'], iid)).fetchone():
            con.execute('INSERT INTO inventory (user_id, item_id, serial, acquired_at) VALUES (?,?,?,?)', (user['id'], iid, None, int(time.time())))
    con.execute('INSERT INTO perk_claims VALUES (?,?)', (user['id'], key))
    con.commit()

def toggle_beta(con, user, d):
    need(user, 'beta', 'BC Beta Features are for Builders Club members.')
    f = d.get('feature')
    if f not in BETA_FEATURES:
        raise PerkError('Unknown feature.')
    k = 'beta:' + f
    if con.execute('DELETE FROM perk_claims WHERE user_id = ? AND perk = ?', (user['id'], k)).rowcount == 0:
        con.execute('INSERT INTO perk_claims VALUES (?,?)', (user['id'], k))
    con.commit()

def trade_send(con, user, d):
    need(user, 'trade', 'The Trade System is for Builders Club members.')
    other = con.execute('SELECT * FROM users WHERE username_key = ? AND is_guest = 0', (str(d.get('to', '')).strip().lower(),)).fetchone()
    if not other or other['id'] == user['id']:
        raise PerkError('Could not find that user.')
    if not TIERS[tier_of(other)]['trade']:
        raise PerkError('%s is on a free account and cannot trade. Only Builders Club members can.' % other['username'])
    give, ask = int(d.get('give') or 0), int(d.get('ask') or 0)
    if give < 0 or ask < 0 or give + ask == 0 or give > user['robux']:
        raise PerkError('Enter a valid Robux offer you can afford.')
    con.execute('INSERT INTO user_trades (from_id, to_id, give, ask, created_at) VALUES (?,?,?,?,?)', (user['id'], other['id'], give, ask, int(time.time())))
    con.commit()

def trade_reply(con, user, d):
    need(user, 'trade', 'The Trade System is for Builders Club members.')
    con.execute('BEGIN IMMEDIATE')
    try:
        t = con.execute("SELECT * FROM user_trades WHERE id = ? AND status = 'open'", (int(d.get('id')),)).fetchone()
        if not t:
            raise PerkError('That trade is no longer open.')
        act = d.get('action')
        if act == 'cancel' and t['from_id'] == user['id'] or act == 'decline' and t['to_id'] == user['id']:
            con.execute("UPDATE user_trades SET status = ? WHERE id = ?", ('cancelled' if act == 'cancel' else 'declined', t['id']))
        elif act == 'accept' and t['to_id'] == user['id']:
            a = con.execute('SELECT robux FROM users WHERE id = ?', (t['from_id'],)).fetchone()['robux']
            b = con.execute('SELECT robux FROM users WHERE id = ?', (t['to_id'],)).fetchone()['robux']
            if a < t['give'] or b < t['ask']:
                raise PerkError('One side no longer has enough Robux.')
            con.execute('UPDATE users SET robux = robux - ? + ? WHERE id = ?', (t['give'], t['ask'], t['from_id']))
            con.execute('UPDATE users SET robux = robux + ? - ? WHERE id = ?', (t['give'], t['ask'], t['to_id']))
            con.execute("UPDATE user_trades SET status = 'completed' WHERE id = ?", (t['id'],))
        else:
            raise PerkError('You cannot do that with this trade.')
        con.commit()
    except BaseException:
        con.rollback(); raise

def handle(h, con, route, method, user, d, load_items, save_items, lock):
    """Returns (status, payload)."""
    if not user:
        return 401, {'error': 'Log in first.'}
    if route == '/api/perks' and method == 'GET':
        return 200, summary(con, user)
    acts = {'place': create_place, 'badge': create_badge, 'server': create_server, 'access': buy_access, 'beta': toggle_beta,
            'trade': trade_send, 'trade-reply': trade_reply}
    name = route[len('/api/perks/'):]
    try:
        if name == 'claim':
            claim_item(con, user, d, load_items, save_items, lock)
        elif name in acts:
            acts[name](con, user, d)
        elif name.startswith('delete-') and name[7:] in ('places', 'badges', 'servers'):
            table = {'places': 'places', 'badges': 'user_badges', 'servers': 'personal_servers'}[name[7:]]
            delete_row(con, user, table, int(d.get('id')))
        else:
            return 404, {'error': 'Not found.'}
    except PerkError as e:
        return 400, {'error': str(e)}
    except (TypeError, ValueError):
        return 400, {'error': 'Bad request.'}
    user = con.execute('SELECT * FROM users WHERE id = ?', (user['id'],)).fetchone()
    return 200, summary(con, user)
