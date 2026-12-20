"""Render avatars with a local RCCService (Roblox 2017 or 2018). Python 3 standard library only.

Command line (run from the aglet2 folder):
    py rcc.py test                 start RCC if needed, render a test avatar to renders\\test.png
    py rcc.py test --sky           same, but keep the sky (no transparent background)
    py rcc.py test --size 512      different image size\n    py rcc.py test --fov 90 --dist 14   zoom out (also AGLET_RCC_FOV / AGLET_RCC_DIST)
    py rcc.py ping                 only check that RCC answers SOAP\n    py rcc.py sweephead            render headshots at several camera zooms into renders\\\n    py rcc.py test --head --dist 4 render one headshot to renders\\test_head.png\n    py rcc.py sweep                render several framings into renders\\ to compare\n    py rcc.py test --crop          let RCC crop/fit the image (also AGLET_RCC_CROP=1)\n    py rcc.py probe                list which SOAP namespace/version RCC accepts

Settings (environment variables, all optional):
    AGLET_RCC_DIR      folder that contains RCCService.exe  (default: first of RCCService\\RCC2017, RCC2018 that has RCCService.exe)
    AGLET_RCC_PORT     SOAP port                            (default 64989)
    AGLET_RCC_ARGS     command line arguments for RCC       (default -Console -Port <port>)
    AGLET_RCC_NO_START set to 1 to never start RCC from Python (start it yourself)
"""
import base64
import html
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from xml.sax.saxutils import escape, unescape

ROOT = Path(__file__).resolve().parent
def _find_rcc_dir():
    env = os.environ.get('AGLET_RCC_DIR')
    if env:
        return Path(env)
    base = ROOT / 'RCCService'
    for name in ('RCC2017', 'RCC2018'):
        if (base / name / 'RCCService.exe').exists():
            return base / name
    return base / 'RCC2017'


RCC_DIR = _find_rcc_dir()
RCC_EXE = RCC_DIR / 'RCCService.exe'
RCC_PORT = int(os.environ.get('AGLET_RCC_PORT') or 64989)
RCC_ARGS = (os.environ.get('AGLET_RCC_ARGS') or f'-Console -Port {RCC_PORT}').split()
RENDER_DIR = ROOT / 'renders'
CAM_FOV = float(os.environ.get('AGLET_RCC_FOV') or 70)    # degrees; raise it to zoom out
CAM_DIST = float(os.environ.get('AGLET_RCC_DIST') or 12)  # studs from the avatar; raise it to zoom out
HEAD_DIST = float(os.environ.get('AGLET_RCC_HEAD_DIST') or 4)   # studs from the face for the headshot
HEAD_SIZE = int(os.environ.get('AGLET_RCC_HEAD_SIZE') or 256)   # pixel size of the headshot image
CAM_CROP = os.environ.get('AGLET_RCC_CROP') == '1'         # let RCC crop/fit the image to the avatar

THUMB_DIR = ROOT / 'thumbnails'                      # the real Roblox thumbnail scripts (Avatar.lua, Closeup.lua, ...)
import rbxassets
ASSET_DIR = rbxassets.ASSET_DIR                       # optional: worn items as <id>.rbxm / <id>.rbxmx (served to RCC)
FEED_PORT = int(os.environ.get('AGLET_RCC_FEED_PORT') or 64990)   # tiny local web server RCC loads the avatar from
BASE_URL = f'http://127.0.0.1:{FEED_PORT}/'
LEGACY = os.environ.get('AGLET_RCC_LEGACY') == '1'   # 1 = old hand built blocky avatar instead of the thumbnail scripts
# Closeup.lua camera settings: baseHatZoom, maxHatZoom, cameraOffsetX, cameraOffsetY.
# baseHatZoom is the camera field of view with no hat (smaller = closer), maxHatZoom the one for the biggest hat.
# Example: AGLET_RCC_HEAD_ZOOM=30,100,0,0
_hz = (os.environ.get('AGLET_RCC_HEAD_ZOOM') or '30,100,0,0').split(',')
HEAD_ZOOM = [float(v) for v in _hz] if len(_hz) == 4 else [30.0, 100.0, 0.0, 0.0]

_lock = threading.Lock()      # RCC renders one avatar at a time
_proc = None


class RccError(Exception):
    pass


def log(*a):
    print('[rcc]', *a, flush=True)


# ------------------------------------------------------------------ process

def port_open(port=None):
    try:
        with socket.create_connection(('127.0.0.1', port or RCC_PORT), timeout=1):
            return True
    except OSError:
        return False


def ensure_running(timeout=60):
    """Make sure RCCService answers on its SOAP port, starting it if needed."""
    global _proc
    if port_open():
        return
    if os.environ.get('AGLET_RCC_NO_START') == '1':
        raise RccError(f'RCC is not listening on port {RCC_PORT} (auto start is off).')
    if not RCC_EXE.exists():
        raise RccError(f'RCCService.exe not found at {RCC_EXE}. Put it in RCCService\\RCC2017 next to this script, or set AGLET_RCC_DIR.')
    log('starting', RCC_EXE, *RCC_ARGS)
    flags = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0) if os.name == 'nt' else 0
    _proc = subprocess.Popen([str(RCC_EXE)] + RCC_ARGS, cwd=str(RCC_DIR), creationflags=flags)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if port_open():
            time.sleep(1.0)
            log('RCC is listening on port', RCC_PORT)
            return
        code = _proc.poll()
        if code is not None and code != 0:
            raise RccError(f'RCCService.exe exited right after starting (exit code {code}). '
                           'Run it by hand in a console to see its error.')
        time.sleep(0.5)
    if _proc is not None and _proc.poll() == 0:
        raise RccError('RCCService.exe started and quit by itself with exit code 0 and never opened port '
                       f'{RCC_PORT}. Run "RCCService.exe -Console" by hand in {RCC_DIR} and send what it prints.')
    raise RccError(f'RCCService.exe started but nothing listens on port {RCC_PORT} after {timeout}s. '
                   'Look at the RCC console window; the port may differ (set AGLET_RCC_PORT).')


# ------------------------------------------------------------------ SOAP

# RCC builds differ in which XML namespace / SOAP version they accept.  The first call tries
# these combinations and remembers the one that works (set AGLET_RCC_NS to force a namespace).
NS_CANDIDATES = ['http://roblox.com/', 'http://aglets.com/', 'http://roblox.com/RCCServiceSoap',
                 'http://aglets.com/RCCServiceSoap', 'http://roblox.com/RCCServiceSoap12',
                 'http://aglets.com/RCCServiceSoap12', 'http://www.roblox.com/', 'http://www.aglets.com/',
                 'http://roblox.com', 'http://aglets.com']


def scan_exe_namespaces():
    """URLs found inside RCCService.exe that could be the SOAP namespace (this build is rebranded)."""
    try:
        data = RCC_EXE.read_bytes()
    except OSError:
        return []
    found = []
    for m in re.finditer(rb'https?://[A-Za-z0-9._/-]{4,60}', data):
        u = m.group(0).decode('ascii')
        low = u.lower()
        if any(k in low for k in ('roblox', 'aglet', 'rccservice', 'soap')) and 'api.' not in low and u not in found:
            found.append(u)
        if len(found) >= 40:
            break
    return found
_dialect = None   # (namespace, soap version) once detected

_ENV = {
    '1.1': 'http://schemas.xmlsoap.org/soap/envelope/',
    '1.2': 'http://www.w3.org/2003/05/soap-envelope',
}


def _envelope(ns, ver, body):
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            f'<SOAP-ENV:Envelope xmlns:SOAP-ENV="{_ENV[ver]}" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            'xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
            'xmlns:SOAP-ENC="http://schemas.xmlsoap.org/soap/encoding/" '
            f'xmlns:ns1="{ns}"><SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>')


def _post(ns, ver, action, inner, timeout, port=None):
    """One raw SOAP call. Returns (http status, response text)."""
    data = _envelope(ns, ver, inner).encode('utf-8')
    action_url = ns if ns.endswith('/') else ns + '/'
    if ver == '1.1':
        headers = {'Content-Type': 'text/xml; charset=utf-8', 'SOAPAction': f'"{action_url}{action}"'}
    else:
        headers = {'Content-Type': f'application/soap+xml; charset=utf-8; action="{action_url}{action}"'}
    req = urllib.request.Request(f'http://127.0.0.1:{port or RCC_PORT}/', data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, res.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode('utf-8', 'replace')
    except (urllib.error.URLError, OSError) as exc:
        raise RccError(f'Could not reach RCC for {action}: {exc}') from None


def _fault(text):
    m = re.search(r'<(?:\w+:)?(?:faultstring|Text)[^>]*>(.*?)</(?:\w+:)?(?:faultstring|Text)>', text, re.S)
    return unescape(m.group(1)) if m else text[:300]


def probe(verbose=False, port=None):
    """Find the namespace + SOAP version this RCC build answers HelloWorld with."""
    forced = os.environ.get('AGLET_RCC_NS')
    if forced:
        nss = [forced]
    else:
        nss = list(NS_CANDIDATES)
        for u in scan_exe_namespaces():
            for c in (u, u if u.endswith('/') else u + '/'):
                if c not in nss:
                    nss.append(c)
    tries = [(ns, '1.1') for ns in nss]   # this RCC answers SOAP 1.2 with HTTP 400, so only 1.1
    for ns, ver in tries:
        status, text = _post(ns, ver, 'HelloWorld', '<ns1:HelloWorld/>', 15, port=port)
        ok = status == 200 and 'HelloWorldResponse' in text
        if verbose:
            print(f'  ns={ns:44} soap={ver}  HTTP {status}  ' + ('OK' if ok else _fault(text)[:90].replace('\n', ' ')))
        if ok:
            return ns, ver
    return None


def _get_dialect():
    global _dialect
    if _dialect is None:
        found = probe()
        if not found:
            raise RccError('RCC is listening but rejects every SOAP variant I tried. '
                           'Run "py rcc.py probe" and send me its output.')
        _dialect = found
        log('SOAP dialect:', found[0], 'SOAP', found[1])
    return _dialect


def soap(action, inner, timeout=60):
    ns, ver = _get_dialect()
    status, text = _post(ns, ver, action, inner, timeout)
    if status != 200:
        raise RccError(f'RCC {action} failed: ' + _fault(text))
    return text


def values(xml):
    """All <value> payloads of a SOAP response (the Lua return values)."""
    return [unescape(v).strip() for v in re.findall(r'<(?:\w+:)?value>(.*?)</(?:\w+:)?value>', xml, re.S)]


def _script(name, lua):
    return (f'<ns1:script><ns1:name>{escape(name)}</ns1:name><ns1:script>{escape(lua)}</ns1:script>'
            '<ns1:arguments/></ns1:script>')


def open_job(job_id, lua, expiration=120):
    return soap('OpenJob', f'<ns1:OpenJob><ns1:job><ns1:id>{job_id}</ns1:id>'
                           f'<ns1:expirationInSeconds>{expiration}</ns1:expirationInSeconds>'
                           f'<ns1:category>1</ns1:category><ns1:cores>1</ns1:cores></ns1:job>'
                           f'{_script("aglet-setup", lua)}</ns1:OpenJob>')


def execute(job_id, lua, timeout=60):
    return soap('Execute', f'<ns1:Execute><ns1:jobID>{job_id}</ns1:jobID>{_script("aglet-click", lua)}</ns1:Execute>', timeout=timeout)


def close_job(job_id):
    try:
        soap('CloseJob', f'<ns1:CloseJob><ns1:jobID>{job_id}</ns1:jobID></ns1:CloseJob>', timeout=15)
    except RccError:
        pass


# ------------------------------------------------------------------ avatar

DEFAULT_SKIN = '#EAB892'
PARTS = ('head', 'torso', 'leftArm', 'rightArm', 'leftLeg', 'rightLeg')


def default_state():
    return {'rig': 'R6', 'colors': {p: DEFAULT_SKIN for p in PARTS}}


def _rgb(value, fallback=DEFAULT_SKIN):
    m = re.fullmatch(r'#?([0-9a-fA-F]{6})', str(value or ''))
    h = (m.group(1) if m else fallback.lstrip('#'))
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def camera_for(view='body'):
    """Camera position, look-at height and field of view for the full body or the headshot."""
    if view == 'head':
        dist, ty, (dx, dy, dz) = HEAD_DIST, 4.5, (0.20, 0.04, -0.98)   # nearly face on
    else:
        dist, ty, (dx, dy, dz) = CAM_DIST, 2.7, (0.30, 0.06, -0.95)    # in front, slightly right and up
    n = (dx * dx + dy * dy + dz * dz) ** 0.5
    return round(dist * dx / n, 3), round(ty + dist * dy / n, 3), round(dist * dz / n, 3), ty, CAM_FOV


def lua_setup(state, view='body'):
    colors = (state or {}).get('colors') or {}
    c = {p: 'Color3.fromRGB(%d,%d,%d)' % _rgb(colors.get(p)) for p in PARTS}
    cx, cy, cz, ty, fov = camera_for(view)
    return f'''
local ws = game:GetService("Workspace")
local old = ws:FindFirstChild("AgletAvatar")
if old then old:Destroy() end
local model = Instance.new("Model")
model.Name = "AgletAvatar"
local function mk(name, size, pos, color)
  local p = Instance.new("Part")
  p.Name = name
  p.Anchored = true
  p.CanCollide = false
  p.TopSurface = Enum.SurfaceType.Smooth
  p.BottomSurface = Enum.SurfaceType.Smooth
  p.Size = size
  p.Color = color
  p.CFrame = CFrame.new(pos)
  p.Parent = model
  return p
end
mk("Torso", Vector3.new(2,2,1), Vector3.new(0,3,0), {c["torso"]})
mk("Right Arm", Vector3.new(1,2,1), Vector3.new(1.5,3,0), {c["rightArm"]})
mk("Left Arm", Vector3.new(1,2,1), Vector3.new(-1.5,3,0), {c["leftArm"]})
mk("Right Leg", Vector3.new(1,2,1), Vector3.new(0.5,1,0), {c["rightLeg"]})
mk("Left Leg", Vector3.new(1,2,1), Vector3.new(-0.5,1,0), {c["leftLeg"]})
local head = mk("Head", Vector3.new(2,1,1), Vector3.new(0,4.5,0), {c["head"]})
local mesh = Instance.new("SpecialMesh")
mesh.MeshType = Enum.MeshType.Head
mesh.Scale = Vector3.new(1.25,1.25,1.25)
mesh.Parent = head
local face = Instance.new("Decal")
face.Name = "face"
face.Face = Enum.NormalId.Front
face.Texture = "rbxasset://textures/face.png"
face.Parent = head
model.Parent = ws
pcall(function()
  local L = game:GetService("Lighting")
  L.Ambient = Color3.fromRGB(140,140,140)
  L.Brightness = 1
  L.TimeOfDay = "14:00:00"
end)
local cam = Instance.new("Camera")
cam.CameraType = Enum.CameraType.Scriptable
cam.FieldOfView = {fov}
cam.CFrame = CFrame.new(Vector3.new({cx}, {cy}, {cz}), Vector3.new(0, {ty}, 0))
cam.Parent = ws
ws.CurrentCamera = cam
return "OK"
'''


def lua_click(size, sky):
    hide = 'false' if sky else 'true'
    crop = 'true' if CAM_CROP else 'false'
    return f'''
local tg = game:GetService("ThumbnailGenerator")
local ok, res = pcall(function() return tg:Click("PNG", {size}, {size}, {hide}, {crop}) end)
if not ok then
  ok, res = pcall(function() return tg:Click("PNG", {size}, {size}, {hide}) end)
end
if not ok then return "ERR:" .. tostring(res) end
return res
'''


def png_from(vals):
    best = max(vals, key=len) if vals else ''
    if best.startswith('ERR:') or not best:
        raise RccError('Render script failed inside RCC: ' + (best[:300] or 'no value returned'))
    try:
        raw = base64.b64decode(re.sub(r'\s+', '', best), validate=False)
    except Exception:
        raw = b''
    if not raw.startswith(b'\x89PNG'):
        raise RccError('RCC did not return a PNG. First bytes of its answer: ' + best[:120])
    return raw


# ------------------------------------------------------------------ real thumbnail scripts
#
# RCC loads the character itself: Players.CharacterAppearance is a URL that returns ";"-separated URLs
# (body colors first, then worn items).  This module runs a tiny web server on 127.0.0.1:FEED_PORT that
# answers those URLs from the avatar state of the render in progress.

# Nearest BrickColor numbers for BodyColors (the exact color goes in as Color3uint8 afterwards).
_BRICK = {1: (242, 243, 243), 5: (215, 197, 154), 9: (232, 186, 200), 18: (204, 142, 105), 21: (196, 40, 28),
          23: (13, 105, 172), 24: (245, 205, 48), 26: (27, 42, 53), 28: (40, 127, 71), 37: (75, 151, 75),
          38: (160, 95, 53), 101: (218, 134, 122), 102: (110, 153, 202), 104: (107, 50, 124), 105: (226, 155, 64),
          106: (218, 133, 65), 119: (164, 189, 71), 125: (234, 184, 146), 194: (163, 162, 165), 199: (99, 95, 98),
          208: (229, 228, 223), 217: (124, 92, 70), 226: (253, 234, 141), 1001: (248, 248, 248),
          1002: (205, 205, 205), 1003: (17, 17, 17), 1004: (255, 0, 0), 1012: (175, 221, 255), 1030: (255, 201, 201)}


def _brick(rgb):
    return min(_BRICK, key=lambda k: sum((a - b) ** 2 for a, b in zip(_BRICK[k], rgb)))


def body_colors_xml(state):
    colors = (state or {}).get('colors') or {}
    props = []
    for tag, part in (('Head', 'head'), ('LeftArm', 'leftArm'), ('LeftLeg', 'leftLeg'),
                      ('RightArm', 'rightArm'), ('RightLeg', 'rightLeg'), ('Torso', 'torso')):
        props.append(f'<int name="{tag}Color">{_brick(_rgb(colors.get(part)))}</int>')
    for tag, part in (('Head', 'head'), ('LeftArm', 'leftArm'), ('LeftLeg', 'leftLeg'),
                      ('RightArm', 'rightArm'), ('RightLeg', 'rightLeg'), ('Torso', 'torso')):
        r, g, b = _rgb(colors.get(part))
        props.append(f'<Color3uint8 name="{tag}Color3">{0xFF000000 | (r << 16) | (g << 8) | b}</Color3uint8>')
    return ('<roblox xmlns:xmime="http://www.w3.org/2005/05/xmlmime" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" version="4">'
            '<External>null</External><External>nil</External>'
            '<Item class="BodyColors" referent="RBX0"><Properties>' + ''.join(props) +
            '<string name="Name">Body Colors</string></Properties></Item></roblox>')


def _asset_file(item_id):
    return rbxassets.find_file(item_id)


_feed_states = {}     # token -> avatar state, only for the render in progress
_feed_started = False
_feed_lock = threading.Lock()


class _Feed(BaseHTTPRequestHandler):
    def log_message(self, fmt, *a):
        log('feed', self.address_string(), fmt % a)

    def _send(self, status, body, ctype):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parts = urlsplit(self.path)
        segs = [x for x in parts.path.split('/') if x]
        if len(segs) == 2 and segs[0] in ('appearance', 'bodycolors') and segs[1] in _feed_states:
            state = _feed_states[segs[1]]
            if segs[0] == 'bodycolors':
                return self._send(200, body_colors_xml(state).encode('utf-8'), 'text/xml; charset=utf-8')
            urls = [f'{BASE_URL}bodycolors/{segs[1]}'] + [f'{BASE_URL}asset/?id={i}' for i in (state.get('worn') or [])
                                                          if _asset_file(i)]
            return self._send(200, (';'.join(urls) + ';').encode('utf-8'), 'text/plain; charset=utf-8')
        if segs == ['asset']:
            f = _asset_file((parse_qs(parts.query).get('id') or [''])[0])
            if f:
                return self._send(200, rbxassets.rewrite(f.read_bytes(), BASE_URL), 'application/octet-stream')
        self._send(404, b'not found', 'text/plain')


def ensure_feed():
    global _feed_started
    with _feed_lock:
        if _feed_started:
            return
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', FEED_PORT), _Feed)
        except OSError as exc:
            raise RccError(f'Cannot open the avatar feed on 127.0.0.1:{FEED_PORT} ({exc}). '
                           'Set AGLET_RCC_FEED_PORT to a free port.') from None
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        _feed_started = True
        log('avatar feed listening on', BASE_URL)


def _lua_str(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def _inject(state, view):
    """Lua for the thumbnail scripts, returned as (after_load, before_click).

    after_load runs right after the script's player:LoadCharacterBlocking(): it puts the worn items on the
    character and paints the body colors. It has to run BEFORE the script's own pose code, because Avatar.lua
    only raises the arm when a Tool is already in the character (before this fix the gear was added after
    that check, so the arm stayed down).
    before_click runs just before the final Click and makes the headshot camera current."""
    colors = (state or {}).get('colors') or {}
    groups = {'head': ('Head',), 'torso': ('Torso', 'UpperTorso', 'LowerTorso'),
              'leftArm': ('Left Arm', 'LeftUpperArm', 'LeftLowerArm', 'LeftHand'),
              'rightArm': ('Right Arm', 'RightUpperArm', 'RightLowerArm', 'RightHand'),
              'leftLeg': ('Left Leg', 'LeftUpperLeg', 'LeftLowerLeg', 'LeftFoot'),
              'rightLeg': ('Right Leg', 'RightUpperLeg', 'RightLowerLeg', 'RightFoot')}
    rows = []
    for part, names in groups.items():
        r, g, b = _rgb(colors.get(part))
        for n in names:
            rows.append(f'  {{{_lua_str(n)}, Color3.fromRGB({r},{g},{b})}},')
    items = []
    for wid in (state or {}).get('worn') or []:
        try:
            url = rbxassets.stage(wid, RCC_DIR / 'content')
        except OSError as exc:
            log('could not stage worn item', wid, exc)
            url = None
        if url:
            items.append(_lua_str(url))
    wear = ''
    if items:
        # Items the avatar feed already delivered are skipped (same class + name), so nothing is worn twice.
        wear = ('pcall(function()\n  local ch = player and player.Character\n  if not ch then return end\n'
                '  local function has(o)\n'
                '    for _, c in ipairs(ch:GetChildren()) do if c.ClassName == o.ClassName and c.Name == o.Name then return true end end\n'
                '    return false\n  end\n'
                '  for _, url in ipairs({' + ', '.join(items) + '}) do\n'
                '    local ok, objs = pcall(function() return game:GetObjects(url) end)\n'
                '    if ok and objs then for _, o in ipairs(objs) do\n'
                '      if o:IsA("Accoutrement") or o:IsA("Tool") or o:IsA("CharacterMesh") then\n'
                '        if not has(o) then o.Parent = ch else o:Destroy() end\n'
                '      elseif o:IsA("Shirt") or o:IsA("Pants") or o:IsA("ShirtGraphic") then\n'
                '        for _, c in ipairs(ch:GetChildren()) do if c.ClassName == o.ClassName then c:Destroy() end end\n'
                '        o.Parent = ch\n'
                '      elseif o:IsA("Decal") then\n'
                '        local h = ch:FindFirstChild("Head")\n'
                '        if h then local f = h:FindFirstChild("face"); if f then f:Destroy() end; o.Name = "face"; o.Parent = h end\n'
                '      end\n'
                '    end end\n'
                '  end\nend)\n')
    after_load = (wear + 'pcall(function()\n  local ch = player and player.Character\n  if not ch then return end\n'
                  '  for _, row in ipairs({\n' + '\n'.join(rows) + '\n  }) do\n'
                  '    local p = ch:FindFirstChild(row[1])\n    if p and p:IsA("BasePart") then p.Color = row[2] end\n  end\n'
                  'end)\n')
    before_click = ''
    if view != 'head':
        # Safety net: raise the right arm ourselves when a Tool is held (R6; the R15 script handles R15).
        before_click = ('pcall(function()\n  local ch = player and player.Character\n  if not ch then return end\n'
                        '  local tool = ch:FindFirstChildOfClass("Tool")\n'
                        '  local torso = ch:FindFirstChild("Torso")\n'
                        '  local sh = torso and torso:FindFirstChild("Right Shoulder")\n'
                        '  if tool and sh then sh.CurrentAngle = math.rad(90) end\nend)\n')
    if view == 'head':
        before_click = ('pcall(function()\n  local ch = player and player.Character\n  if not ch then return end\n'
                        '  local cam = ch:FindFirstChild("ThumbnailCamera")\n'
                        '  if cam then workspace.CurrentCamera = cam end\nend)\n')
    return after_load, before_click


def thumb_lua(name, args, after_load='', before_click=''):
    """The thumbnail script `name` wrapped in a function, called with `args` (Lua literals) as its `...`.
    `after_load` is Lua inserted right after the script's `player:LoadCharacterBlocking()`,
    `before_click` right before its final `return ...:Click(...)`."""
    path = THUMB_DIR / f'{name}.lua'
    try:
        src = path.read_text('utf-8-sig')
    except OSError:
        raise RccError(f'Thumbnail script missing: {path}') from None
    if before_click:
        hits = list(re.finditer(r'(?m)^[ \t]*return\s+game:GetService\([\'"]ThumbnailGenerator[\'"]\)', src))
        if hits:
            i = hits[-1].start()
            src = src[:i] + before_click + src[i:]
    if after_load:
        m = re.search(r'(?m)^[ \t]*player:LoadCharacterBlocking\(\)[ \t]*$', src)
        if m:
            src = src[:m.end()] + '\n' + after_load + src[m.end():]
        else:
            log('warning: no LoadCharacterBlocking() in', name + '.lua, worn items not injected')
    return f'local function __thumb(...)\n{src}\nend\nreturn __thumb({", ".join(args)})'


def thumb_script(view, state, app_url, size, ext='PNG'):
    rig = (state or {}).get('rig')
    after, before = _inject(state, view)
    ext = _lua_str(ext)
    if view == 'head':
        base, mx, ox, oy = HEAD_ZOOM
        return thumb_lua('Closeup', [_lua_str(BASE_URL), _lua_str(app_url), ext, str(size), str(size),
                                     'true', repr(base), repr(mx), repr(ox), repr(oy)], after, before)
    if rig == 'R15':
        return thumb_lua('Avatar_R15_Standard', [_lua_str(BASE_URL), _lua_str(app_url), ext, str(size), str(size)], after, before)
    return thumb_lua('Avatar', [_lua_str(app_url), _lua_str(BASE_URL), ext, str(size), str(size)], after, before)


def _run_thumb(state, size, view, ext='PNG'):
    """One RCC job using the real Avatar / Closeup thumbnail script. Returns the Lua return values.
    The caller must hold _lock."""
    ensure_running()
    ensure_feed()
    token = uuid.uuid4().hex
    _feed_states[token] = state
    job = 'aglet-' + uuid.uuid4().hex[:12]
    try:
        lua = thumb_script(view, state, f'{BASE_URL}appearance/{token}', size, ext)
        open_job(job, 'return "OK"', expiration=180)
        return values(execute(job, lua, timeout=180 if ext != 'PNG' else 120))
    finally:
        _feed_states.pop(token, None)
        close_job(job)


def _render_thumb(state, size, view):
    return png_from(_run_thumb(state, size, view))


# ------------------------------------------------------------------ 3D (OBJ) render

_IMG_MAGIC = ((b'\x89PNG', 'image/png'), (b'\xff\xd8', 'image/jpeg'), (b'GIF8', 'image/gif'))


def _looks_obj(t):
    return bool(re.search(r'(?m)^v\s+-?[\d.]', t)) and bool(re.search(r'(?m)^f\s', t))


def _looks_mtl(t):
    return 'newmtl' in t


def parse_3d(vals):
    """Turn whatever ThumbnailGenerator:Click("OBJ") returned into {'obj': str, 'mtl': str, 'textures': {name: data URI}}.

    The format differs between RCC builds, so this accepts: raw OBJ/MTL text, a JSON object that holds them
    (as text or base64), a zip (raw or base64), or several return values. Returns None if no OBJ is found."""
    import io
    import json
    import zipfile
    found = {'obj': None, 'mtl': None}
    tex = []        # [(name or None, bytes)]

    def take(name, data):
        if data[:2] == b'PK':
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for info in z.infolist():
                        if not info.is_dir():
                            take(info.filename.rsplit('/', 1)[-1], z.read(info))
            except zipfile.BadZipFile:
                pass
            return
        for magic, _mime in _IMG_MAGIC:
            if data.startswith(magic):
                tex.append((name, data))
                return
        text = data.decode('utf-8', 'replace')
        if text.lstrip()[:1] in '{[':
            try:
                walk(json.loads(text), name)
                return
            except ValueError:
                pass
        if _looks_obj(text) and not found['obj']:
            found['obj'] = text
        elif _looks_mtl(text) and not found['mtl']:
            found['mtl'] = text

    def from_str(name, s):
        if '&#' in s or '&quot;' in s:      # RCC XML-escapes its answer (newlines come as &#xA;)
            s = html.unescape(s)
        s = s.strip()
        if not s:
            return
        if _looks_obj(s) or _looks_mtl(s) or s[:1] in '{[':
            take(name, s.encode('utf-8'))
            return
        try:
            take(name, base64.b64decode(re.sub(r'\s+', '', s), validate=True))
        except Exception:
            pass

    def walk(node, name=None):
        if isinstance(node, dict):
            for k, v in node.items():
                # RCC answers {"files": {"scene.obj": {"content": "<base64>"}, ...}}: the file name is the parent key
                walk(v, name if k == 'content' and name else (k if isinstance(k, str) else name))
        elif isinstance(node, list):
            for v in node:
                walk(v, name)
        elif isinstance(node, str):
            from_str(name, node)

    for v in vals:
        from_str(None, v)
    if not found['obj']:
        return None
    mtl = found['mtl'] or ''
    wanted = []
    for m in re.finditer(r'(?mi)^\s*map_\w+\s+(?:-\S+\s+\S+\s+)*(\S+)\s*$', mtl):
        n = m.group(1).replace('\\', '/').rsplit('/', 1)[-1]
        if n not in wanted:
            wanted.append(n)
    textures = {}
    unnamed = [d for n, d in tex if not n or not re.search(r'\.(png|jpe?g|gif)$', n, re.I)]
    for n, d in tex:
        if n and re.search(r'\.(png|jpe?g|gif)$', n, re.I):
            textures[n] = d
    for d in unnamed:
        free = [w for w in wanted if w not in textures]
        if free:
            textures[free[0]] = d
    out = {}
    for n, d in textures.items():
        mime = next((m for mg, m in _IMG_MAGIC if d.startswith(mg)), 'image/png')
        out[n] = f'data:{mime};base64,' + base64.b64encode(d).decode('ascii')
    return {'obj': found['obj'], 'mtl': mtl, 'textures': out}


def render_3d(state=None, size=420):
    """Render the avatar to OBJ + MTL + textures with the real thumbnail script. Returns the dict from parse_3d.
    Raises RccError when RCC does not hand back a model (the raw answer is saved to renders/3d_raw.txt)."""
    state = state or default_state()
    with _lock:
        vals = _run_thumb(state, size, 'body', 'OBJ')
    model = parse_3d(vals)
    if not model:
        RENDER_DIR.mkdir(exist_ok=True)
        raw = '\n=====\n'.join(vals)[:2_000_000]
        (RENDER_DIR / '3d_raw.txt').write_text(raw, 'utf-8')
        raise RccError('RCC did not return an OBJ model (its raw answer is saved in renders/3d_raw.txt). '
                       'First bytes: ' + (raw[:120].replace('\n', ' ') or 'nothing'))
    return model


def _render(state, size, sky, view):
    """One RCC job. The caller must hold _lock."""
    if not LEGACY:
        return _render_thumb(state, size, view)
    ensure_running()
    job = 'aglet-' + uuid.uuid4().hex[:12]
    try:
        res = values(open_job(job, lua_setup(state, view)))
        if res and res[-1].startswith('ERR:'):
            raise RccError('Setup script failed: ' + res[-1][:300])
        time.sleep(0.4)
        return png_from(values(execute(job, lua_click(size, sky))))
    finally:
        close_job(job)


def render_avatar(state=None, size=420, sky=False, view='body'):
    """Return PNG bytes of the avatar described by `state` (view is 'body' or 'head')."""
    with _lock:
        return _render(state or default_state(), size, sky, view)


def render_pair(state=None, size=420, sky=False):
    """Full body and headshot of the same avatar, rendered back to back. Returns (body_png, head_png)."""
    state = state or default_state()
    with _lock:
        body = _render(state, size, sky, 'body')
        head = _render(state, HEAD_SIZE, sky, 'head')
    return body, head


# ------------------------------------------------------------------ CLI

def _cli(argv):
    global CAM_FOV, CAM_DIST, CAM_CROP, HEAD_DIST
    if not argv or argv[0] not in ('test', 'ping', 'probe', 'sweep', 'sweephead'):
        print(__doc__)
        return 1
    try:
        t0 = time.time()
        ensure_running()
        print(f'1/3 RCC is listening on port {RCC_PORT} ({time.time() - t0:.1f}s)')
        if argv[0] == 'sweephead':
            RENDER_DIR.mkdir(exist_ok=True)
            for zoom in (20, 30, 40, 50, 60):
                HEAD_ZOOM[0] = float(zoom)
                name = f'sweep_head_zoom{zoom}.png'
                try:
                    (RENDER_DIR / name).write_bytes(render_avatar(None, HEAD_SIZE, False, 'head'))
                    print('saved', RENDER_DIR / name)
                except RccError as exc:
                    print('failed', name, '-', exc)
            print('Pick the best headshot, then set AGLET_RCC_HEAD_ZOOM=<that number>,100,0,0 (or edit the default at the top of rcc.py).')
            return 0
        if argv[0] == 'sweep':
            RENDER_DIR.mkdir(exist_ok=True)
            combos = [(70, 12, False), (80, 12, False), (80, 18, False), (90, 16, False),
                      (100, 22, False), (60, 30, False), (80, 12, True)]
            for fov, dist, crop in combos:
                CAM_FOV, CAM_DIST, CAM_CROP = fov, dist, crop
                name = f'sweep_fov{fov}_dist{dist}{"_crop" if crop else ""}.png'
                try:
                    (RENDER_DIR / name).write_bytes(render_avatar(None, 420, False))
                    print('saved', RENDER_DIR / name)
                except RccError as exc:
                    print('failed', name, '-', exc)
            print('Open the renders folder, pick the best one, then set AGLET_RCC_FOV / AGLET_RCC_DIST '
                  '(and AGLET_RCC_CROP=1 for the _crop one).')
            return 0
        if argv[0] == 'probe':
            print('2/3 trying SOAP variants ...')
            found = probe(verbose=True)
            print('RESULT:', found or 'none worked')
            return 0 if found else 2
        if argv[0] == 'ping':
            xml = soap('HelloWorld', '<ns1:HelloWorld/>', timeout=15)
            print('2/3 HelloWorld answer:', values(xml) or xml[:200])
            return 0
        if '--crop' in argv:
            CAM_CROP = True
        if '--fov' in argv:
            CAM_FOV = float(argv[argv.index('--fov') + 1])
        if '--dist' in argv:
            if '--head' in argv:
                HEAD_DIST = float(argv[argv.index('--dist') + 1])
            else:
                CAM_DIST = float(argv[argv.index('--dist') + 1])
        head = '--head' in argv
        size = int(argv[argv.index('--size') + 1]) if '--size' in argv else (HEAD_SIZE if head else 420)
        sky = '--sky' in argv
        print(f'2/3 rendering a {size}px avatar ({"with sky" if sky else "transparent background"}) ...')
        t1 = time.time()
        png = render_avatar(None, size, sky, 'head' if head else 'body')
        RENDER_DIR.mkdir(exist_ok=True)
        out = RENDER_DIR / ('test_head.png' if head else 'test.png')
        out.write_bytes(png)
        print(f'3/3 saved {out} ({len(png)} bytes, {time.time() - t1:.1f}s)')
        if len(png) < 1500:
            print('WARNING: the image is tiny, it is probably blank. Try again with --sky and look at the RCC window.')
        return 0
    except RccError as exc:
        print('FAILED:', exc)
        return 2


if __name__ == '__main__':
    sys.exit(_cli(sys.argv[1:]))
