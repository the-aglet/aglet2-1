"""Second routes patch. Run once from the aglet2 folder (after patch_routes.py):   py patch_routes2.py
Adds:
  * stubs for the three requests that still fail: POST /user/multi-following-exists,
    GET /gametransactions/getpendingtransactions, GET /marketplace/productinfo
  * network logging flags sent to the client and the game RCC, so the RCC window and the client log
    say WHY a player is disconnected (set AGLET_FLOG=0 to turn this off again)
A backup is kept as server.py.before_routes2
"""
import shutil
import sys
from pathlib import Path

f = Path(__file__).resolve().parent / 'server.py'
src = f.read_text('utf-8')
if 'def product_info(self)' in src:
    sys.exit('server.py already has these routes.')
if 'def avatar_fetch(self)' not in src:
    sys.exit('Run patch_routes.py first.')

A_GET = "        if norm.startswith('/v1.1/avatar-fetch'):\n"
A_POST = "    def do_POST(self):\n"
A_SET = "        return self.send_json(200, {})\n\n    def hidden_upload(self, path):"
A_METH = "    _md5_cache = {}\n"
for a in (A_GET, A_POST, A_SET, A_METH):
    if a not in src:
        sys.exit('Could not find a place to patch in server.py: ' + repr(a[:50]))

GET_HOOK = '''        if norm.startswith('/gametransactions/getpendingtransactions'):
            return self.send_json(200, [])
        if norm.startswith('/marketplace/productinfo'):
            return self.product_info()
''' + A_GET

POST_HOOK = A_POST + '''        if urlsplit(self.path).path.lower().rstrip('/') == '/user/multi-following-exists':
            try:
                self.rfile.read(min(int(self.headers.get('Content-Length') or 0), 65536))
            except (TypeError, ValueError):
                pass
            return self.send_json(200, {'success': True, 'statuses': [], 'followings': []})
'''

SET_NEW = '''        return self.send_json(200, self.flog_settings())

    def hidden_upload(self, path):'''

METHODS = '''    # Fast log flags: make the client and the game RCC print network / join details. Flags this build does not
    # know are ignored. Turn off with AGLET_FLOG=0.
    FLOG_FLAGS = {'FLogNetwork': '7', 'FLogReplicator': '7', 'FLogNetworkJoin': '7', 'FLogRakNet': '7',
                  'FLogSecurity': '7', 'FLogPlayers': '7', 'FLogNetworkAuth': '7'}

    def flog_settings(self):
        return dict(self.FLOG_FLAGS) if os.environ.get('AGLET_FLOG') != '0' else {}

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

'''

shutil.copy2(f, f.with_name('server.py.before_routes2'))
src = (src.replace(A_GET, GET_HOOK, 1).replace(A_POST, POST_HOOK, 1)
          .replace(A_SET, SET_NEW, 1).replace(A_METH, METHODS + A_METH, 1))
f.write_text(src, 'utf-8')
print('server.py patched. Close start-windows.bat completely, start it again, keep Caddy running and join again.')
