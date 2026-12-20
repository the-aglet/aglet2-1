"""Adds the routes the game RCC asks for after a player joins:
  /v1.1/avatar-fetch/?placeId=N&userId=N      (what the character looks like)
  //game/players/N/                           (chat info, fixes loadChatInfoInternal 404)
  /Game/LuaWebService/HandleSocialRequest.ashx (group rank / is-in-group)
  /userblock/getblockedusers
Run once from the aglet2 folder:   py patch_routes.py
A copy of the old file is kept as server.py.before_routes
"""
import shutil
import sys
from pathlib import Path

f = Path(__file__).resolve().parent / 'server.py'
src = f.read_text('utf-8')
if 'def avatar_fetch(self)' in src:
    sys.exit('server.py is already patched.')

HOOK_ANCHOR = "    def do_GET(self):\n        path = urlsplit(self.path).path\n        low = path.lower()\n"
METHOD_ANCHOR = "    _md5_cache = {}\n"
if HOOK_ANCHOR not in src or METHOD_ANCHOR not in src:
    sys.exit('Could not find the places to patch in server.py (is it the latest version?).')

HOOK = HOOK_ANCHOR + '''        norm = re.sub(r'/{2,}', '/', low)          # the RCC asks for //game/players/1/
        if norm.startswith('/v1.1/avatar-fetch'):
            return self.avatar_fetch()
        if re.fullmatch(r'/game/players/\\d+/?', norm):
            return self.players_info()
        if norm == '/game/luawebservice/handlesocialrequest.ashx':
            return self.social_request()
        if norm.startswith('/userblock/getblockedusers'):
            return self.send_json(200, {'success': True, 'userList': [], 'total': 0})
'''

METHODS = '''    def avatar_fetch(self):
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

'''

shutil.copy2(f, f.with_name('server.py.before_routes'))
src = src.replace(HOOK_ANCHOR, HOOK, 1).replace(METHOD_ANCHOR, METHODS + METHOD_ANCHOR, 1)
f.write_text(src, 'utf-8')
print('server.py patched. Restart the site (start-windows.bat), keep Caddy running and join again.')