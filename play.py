"""One command: patch the client (once) and join a game.

    py play.py --client "C:\\path\\to\\RobloxPlayerBeta.exe" --user NAME --password PASS --place 1

The site (start-aglets.bat) must be running and rbxsig_private.pem must be next to server.py.
Options: --keys C:\\rbxpatch (where rbxsig_blob.txt is; default)  --site http://aglets.com  --domain aglets.com  --rbxsig2
"""
import argparse, http.cookiejar, json, subprocess, sys, time, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--client', required=True, help='RobloxPlayerBeta.exe (unpatched or already patched)')
ap.add_argument('--user', required=True)
ap.add_argument('--password', required=True)
ap.add_argument('--place', type=int, required=True)
ap.add_argument('--keys', default=r'C:\rbxpatch')
ap.add_argument('--site', default='http://aglets.com')
ap.add_argument('--domain', default='aglets.com')
ap.add_argument('--rbxsig2', action='store_true')
a = ap.parse_args()

here = Path(__file__).resolve().parent
exe = Path(a.client)
patched = exe.with_name(exe.stem + '_patched' + exe.suffix)
if not patched.exists():
    print('Patching client...')
    cmd = [sys.executable, str(here / 'patch_client.py'), '-f', str(exe), '-u', a.domain, '--keys', a.keys]
    if a.rbxsig2:
        cmd.append('--rbxsig2')
    if subprocess.call(cmd):
        sys.exit('Patching failed.')

op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def call(url, data=None):
    req = urllib.request.Request(url, json.dumps(data).encode() if data is not None else None,
                                 {'Content-Type': 'application/json'} if data is not None else {})
    return json.loads(op.open(req, timeout=30).read().decode())

call(a.site + '/api/login', {'username': a.user, 'password': a.password})
r = call(a.site + '/api/join', {'placeId': a.place})
launch = r.get('placeLauncherUrl')
for _ in range(90):
    if r.get('status') == 2:
        break
    if r.get('status') not in (0, 1):
        sys.exit('Cannot join: %s' % r.get('message'))
    print(r.get('message'))
    time.sleep(2)
    if not launch:
        sys.exit('No launcher URL from the site: %s' % r)
    r = call(launch)
else:
    sys.exit('Server did not start in time.')

print('Launching client...')
subprocess.Popen([str(patched), '--play', '-a', a.site + '/Login/Negotiate.ashx', '-t', '0',
                  '-j', r['joinScriptUrl']])