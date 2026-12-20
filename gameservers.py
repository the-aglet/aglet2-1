"""Game servers (RCC jobs) and the join pipeline that a game client talks to. Python 3 standard library only.

Flow for "Play":
  1. website / client  ->  POST /api/join {placeId}  (cookie)   gives a launchToken + placeLauncherUrl
  2. client polls      ->  GET /game/PlaceLauncher.ashx?placeId=N&auth=<launchToken>
        status 0/1 = a server is loading (keep polling), 2 = ready (joinScriptUrl is set),
        4 = error (message), 6 = all servers full, 8 = not allowed to play
  3. client fetches    ->  GET <joinScriptUrl> = /game/join.ashx?ticket=...   (single use) the join script JSON
        (MachineAddress, ServerPort, UserName, UserId, CharacterAppearance, ...)
  4. client connects to MachineAddress:ServerPort over UDP; that is the RCC job started here.

RCC game servers run in their own RCCService instance (AGLET_GAME_RCC_PORT, default 64991) so they never
block avatar renders. Set AGLET_GAME_RCC_PORT to the render port (64989) to share one RCC instead.

Settings (environment variables, all optional):
    AGLET_GAME_RCC_PORT   SOAP port of the RCC that hosts game servers   (default 64991)
    AGLET_GAME_RCC_ARGS   RCC command line                               (default -Console -Port <port>)
    AGLET_GAME_RCC_NO_START  1 = never start that RCC from Python
    AGLET_GAME_PORT_BASE  first UDP port given to a game server          (default 53640, 200 ports)
    AGLET_GAME_HOST       address clients connect to (MachineAddress)    (default 127.0.0.1)
    AGLET_SITE_URL        how RCC reaches this site                      (default http://127.0.0.1:<PORT>)
    AGLET_PUBLIC_URL      how clients reach this site (default: the Host header of their request)
    AGLET_GAME_IDLE       seconds an empty server stays up               (default 300)
    AGLET_GAME_MAX_SERVERS  servers running at once                      (default 8)

Command line (from the aglet2 folder):
    py gameservers.py check          start the game RCC and make sure it answers SOAP
    py gameservers.py run <placeId>  start a server for that place, print its address, keep it alive until Ctrl+C
    py gameservers.py list           servers in the database
"""
import hashlib
import json
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path

import places
import rcc
import sign
import tiers
from rcc import RccError, log

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / 'aglet.db'

GAME_RCC_PORT = int(os.environ.get('AGLET_GAME_RCC_PORT') or 64991)
GAME_RCC_ARGS = (os.environ.get('AGLET_GAME_RCC_ARGS') or f'-Console -Port {GAME_RCC_PORT}').split()
PORT_BASE = int(os.environ.get('AGLET_GAME_PORT_BASE') or 53640)
PORT_COUNT = 200
GAME_HOST = os.environ.get('AGLET_GAME_HOST') or '127.0.0.1'
IDLE_SECONDS = int(os.environ.get('AGLET_GAME_IDLE') or 300)
MAX_SERVERS = int(os.environ.get('AGLET_GAME_MAX_SERVERS') or 8)
START_TIMEOUT = 120          # a server that is not up after this many seconds is marked failed
LEASE_SECONDS = 120          # RCC closes a job whose lease is not renewed; the monitor renews it
MONITOR_EVERY = 15
LAUNCH_TTL = 600             # a launch token (the polling credential) lives this long
JOIN_TTL = 120               # a join ticket must be used within this many seconds
RESERVE_SECONDS = 60         # a handed-out join ticket holds a slot this long before the player count shows it
FAIL_BACKOFF = 20            # after a failed start, wait this long before trying again

MEMBERSHIP = {0: 'None', 1: 'BuildersClub', 2: 'TurboBuildersClub', 3: 'OutrageousBuildersClub'}
ST_WAITING, ST_LOADING, ST_JOINING, ST_ERROR, ST_FULL, ST_DENIED = 0, 1, 2, 4, 6, 8

_lock = threading.RLock()
_rcc_lock = threading.Lock()
_proc = None
_dialect = None
_monitor_started = False


class GameError(Exception):
    pass


def site_url():
    return (os.environ.get('AGLET_SITE_URL') or 'http://127.0.0.1:%s' % (os.environ.get('PORT') or '8000')).rstrip('/')


def public_url(host_header=None):
    env = os.environ.get('AGLET_PUBLIC_URL')
    if env:
        return env.rstrip('/')
    return 'http://%s' % (host_header or '127.0.0.1:%s' % (os.environ.get('PORT') or '8000'))


def _db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def init(con):
    con.executescript('''
    CREATE TABLE IF NOT EXISTS game_servers (id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL UNIQUE,
        place_id INTEGER NOT NULL, port INTEGER NOT NULL, status TEXT NOT NULL, players INTEGER NOT NULL DEFAULT 0,
        max_players INTEGER NOT NULL DEFAULT 10, file_version INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
        created_at INTEGER NOT NULL, last_active INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS game_servers_place ON game_servers(place_id, status);
    CREATE TABLE IF NOT EXISTS join_tickets (token_hash TEXT PRIMARY KEY, kind TEXT NOT NULL, user_id INTEGER NOT NULL,
        place_id INTEGER NOT NULL, job_id TEXT NOT NULL DEFAULT '', created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL,
        used_at INTEGER NOT NULL DEFAULT 0);
    ''')
    # servers from before this start are not ours any more: close whatever RCC still holds, mark the rest closed
    if rcc.port_open(GAME_RCC_PORT):
        try:
            _soap('CloseAllJobs', '<ns1:CloseAllJobs/>', timeout=15)
        except RccError:
            pass
    con.execute("UPDATE game_servers SET status = 'closed' WHERE status IN ('starting', 'running', 'closing')")
    con.execute('DELETE FROM join_tickets WHERE expires_at < ?', (int(time.time()) - 3600,))
    con.commit()


# ---------------------------------------------------------------- RCC (game instance)

def _soap(action, inner, timeout=60):
    global _dialect
    d = _dialect or rcc._dialect or rcc.probe(port=GAME_RCC_PORT)
    if not d:
        raise RccError('The game RCC rejects every SOAP variant. Run "py rcc.py probe" for the namespace list.')
    _dialect = d
    status, text = rcc._post(d[0], d[1], action, inner, timeout, port=GAME_RCC_PORT)
    if status != 200:
        raise RccError(f'RCC {action} failed: ' + rcc._fault(text))
    return text


def ensure_rcc(timeout=60):
    """Make sure the RCC that hosts game servers answers on GAME_RCC_PORT, starting it if needed."""
    global _proc
    if GAME_RCC_PORT == rcc.RCC_PORT:
        return rcc.ensure_running(timeout)
    with _rcc_lock:
        if rcc.port_open(GAME_RCC_PORT):
            return
        if os.environ.get('AGLET_GAME_RCC_NO_START') == '1':
            raise RccError(f'The game RCC is not listening on port {GAME_RCC_PORT} (auto start is off).')
        if not rcc.RCC_EXE.exists():
            raise RccError(f'RCCService.exe not found at {rcc.RCC_EXE}. Put it in RCCService\\RCC2017 or set AGLET_RCC_DIR.')
        log('starting game RCC on port', GAME_RCC_PORT)
        flags = getattr(subprocess, 'CREATE_NEW_CONSOLE', 0) if os.name == 'nt' else 0
        _proc = subprocess.Popen([str(rcc.RCC_EXE)] + GAME_RCC_ARGS, cwd=str(rcc.RCC_DIR), creationflags=flags)
        deadline = time.time() + timeout
        while time.time() < deadline:
            if rcc.port_open(GAME_RCC_PORT):
                time.sleep(1.0)
                return
            code = _proc.poll()
            if code is not None:
                raise RccError(f'The game RCC exited right after starting (exit code {code}). Run RCCService.exe -Console -Port '
                               f'{GAME_RCC_PORT} by hand in {rcc.RCC_DIR} to see why.')
            time.sleep(0.5)
        raise RccError(f'The game RCC started but nothing listens on port {GAME_RCC_PORT} after {timeout}s.')


def _lq(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'


def lua_server(place_id, job_id, port, place_url, fallback_url):
    """The OpenJob script: load the place, open the network server on `port`, start the simulation."""
    return f'''
local ok, err = pcall(function()
  game:GetService("ScriptContext").ScriptsDisabled = true
  pcall(function() game:GetService("ContentProvider"):SetBaseUrl({_lq(site_url() + '/')}) end)
  pcall(function() game:GetService("HttpService").HttpEnabled = true end)
  game:Load({_lq(place_url)})
  game:GetService("ScriptContext").ScriptsDisabled = false -- diag12
  print("[aglet] diag12 ScriptsDisabled=" .. tostring(game:GetService("ScriptContext").ScriptsDisabled))
end)
if not ok and {_lq(fallback_url)} ~= "" then
  ok, err = pcall(function() game:Load({_lq(fallback_url)}) end)
end
if not ok then return "error: could not load the place: " .. tostring(err) end
pcall(function() game:SetPlaceID({int(place_id)}, false) end)
pcall(function() game:SetJobId({_lq(job_id)}) end)
local ns = game:GetService("NetworkServer")
-- we do not issue signed player tickets: without this RCC kicks every client right after "Connection accepted"
local function aglet_try(label, fn) local ok, e = pcall(fn) print("[aglet] " .. label .. ": " .. (ok and "ok" or tostring(e))) end
aglet_try("auth off via method", function() ns:SetIsPlayerAuthenticationRequired(false) end)
aglet_try("auth off via property", function() ns.IsPlayerAuthenticationRequired = false end)
aglet_try("auth required now", function() print("[aglet] value = " .. tostring(ns.IsPlayerAuthenticationRequired)) end)
pcall(function() game:GetService("Players").PlayerAdded:connect(function(p) print("[aglet] player added: " .. tostring(p.Name) .. " " .. tostring(p.userId)) end) end)
pcall(function() game:GetService("Players").PlayerRemoving:connect(function(p) print("[aglet] player removing: " .. tostring(p.Name)) end) end)
pcall(function() game:GetService("ScriptContext").Error:connect(function(m, t, s) print("[aglet] script error: " .. tostring(m) .. " | " .. tostring(s and s:GetFullName())) end) end)
pcall(function() game:GetService("LogService").MessageOut:connect(function(m, ty) if ty == Enum.MessageType.MessageError or ty == Enum.MessageType.MessageWarning then print("[aglet] log: " .. tostring(m)) end end) end)
pcall(function()
  local function dump(o) for _, c in ipairs(o:GetChildren()) do print("[aglet] StarterPlayer: " .. c:GetFullName() .. " (" .. c.ClassName .. ")") dump(c) end end
  dump(game:GetService("StarterPlayer"))
  print("[aglet] Workspace children: " .. #game:GetService("Workspace"):GetChildren())
end)
pcall(function()
 local P = game:GetService("Players")
 print("[aglet] diag3 CharacterAutoLoads=" .. tostring(P.CharacterAutoLoads))
 P.PlayerAdded:connect(function(p)
  print("[aglet] diag3 added " .. p.Name .. " userId=" .. tostring(p.UserId) .. " parent=" .. tostring(p.Parent))
  p.AncestryChanged:connect(function(c, par) print("[aglet] diag3 ancestry changed, new parent=" .. tostring(par)) print(debug.traceback()) end)
  p.Changed:connect(function(prop) print("[aglet] diag3 player property changed: " .. tostring(prop)) end)
  p.CharacterAdded:connect(function(ch) print("[aglet] diag3 character added") end)
 end)
 P.PlayerRemoving:connect(function(p) print("[aglet] diag3 removing " .. p.Name) print(debug.traceback()) end)
 local function walk(o, depth)
  if depth > 6 then return end
  for _, c in ipairs(o:GetChildren()) do
   if c:IsA("LuaSourceContainer") then print("[aglet] diag3 script: " .. c:GetFullName() .. " (" .. c.ClassName .. ")") end
   walk(c, depth + 1)
  end
 end
 for name in string.gmatch("Workspace ServerScriptService ServerStorage Lighting ReplicatedStorage StarterPack StarterGui StarterPlayer", "%S+") do
  local ok, svc = pcall(function() return game:GetService(name) end)
  if ok and svc then walk(svc, 0) end
 end
 print("[aglet] diag3 setup done")
end)
local function d4(label, fn) local ok, v = pcall(fn) print("[aglet] diag4 " .. label .. " = " .. tostring(v)) end
d4("Players.MaxPlayers", function() return game:GetService("Players").MaxPlayers end)
d4("Players.MaxPlayersInternal", function() return game:GetService("Players").MaxPlayersInternal end)
d4("Players.PreferredPlayers", function() return game:GetService("Players").PreferredPlayers end)
d4("Players.NumPlayers", function() return game:GetService("Players").NumPlayers end)
d4("game.PlaceId", function() return game.PlaceId end)
d4("game.GameId", function() return game.GameId end)
d4("game.CreatorId", function() return game.CreatorId end)
d4("game.JobId", function() return game.JobId end)
d4("ns.Port", function() return ns.Port end)
d4("Players.NumPlayers type", function() return typeof(game:GetService("Players").NumPlayers) end)
pcall(function() game:GetService("Players").CharacterAutoLoads = true end) -- diag11: automatic LoadCharacter back on
pcall(function()
 game:GetService("Players").PlayerAdded:connect(function(p)
  print("[aglet] diag9 player added, CharacterAutoLoads=" .. tostring(game:GetService("Players").CharacterAutoLoads))
  pcall(function() -- diag14
   local ls = Instance.new("LocalScript")
   ls.Name = "AgletLocalTest"
   local ok, e = pcall(function() ls.Source = [[print("[aglet] LOCALTEST ran on client") error("[aglet] LOCALTEST deliberate error")]] end)
   print("[aglet] diag14 set Source: " .. tostring(ok) .. " " .. tostring(e))
   local pg = p:FindFirstChild("PlayerGui")
   print("[aglet] diag14 PlayerGui=" .. tostring(pg))
   if pg then ls.Parent = pg end
  end)
  pcall(function() spawn(function()
   wait(2)
   local function probe(o, d)
    for _, c in ipairs(o:GetChildren()) do
     local info = c.ClassName
     if c:IsA("LuaSourceContainer") then
      local ok, s = pcall(function() return #c.Source end)
      info = info .. " Disabled=" .. tostring(c.Disabled) .. " src=" .. tostring(ok and s or "unreadable")
     end
     print("[aglet] diag13 " .. c:GetFullName() .. " " .. info)
     if d < 3 then probe(c, d + 1) end
    end
   end
   pcall(function() probe(p:WaitForChild("PlayerScripts"), 0) end)
   pcall(function() if p.Character then probe(p.Character, 0) end end)
   print("[aglet] diag13 done")
   print("[aglet] diag9 2s later: parent=" .. tostring(p.Parent) .. " players=" .. tostring(#game:GetService("Players"):GetPlayers()))
  end) end)
 end)
end)
local ok2, err2 = pcall(function() ns:Start({int(port)}, 20) end)
if not ok2 then return "error: could not open the network server: " .. tostring(err2) end
pcall(function() game:GetService("RunService"):Run() end)
aglet_try("diag6 SetTimeout", function() game:GetService("ScriptContext"):SetTimeout(10) end)
pcall(function() game:GetService("ScriptContext").ScriptsDisabled = false end)
pcall(function() -- diag15
 for _, parentName in ipairs({{"Workspace", "ServerScriptService"}}) do
  local s = Instance.new("Script")
  s.Name = "AgletServerTest"
  local ok, e = pcall(function() s.Source = "print('[aglet] SERVERTEST ran in " .. parentName .. "')" end)
  print("[aglet] diag15 set Source in " .. parentName .. ": " .. tostring(ok) .. " " .. tostring(e))
  s.Parent = game:GetService(parentName)
 end
end)
return "ready"
'''


def _open_job(job_id, lua):
    return _soap('OpenJob', f'<ns1:OpenJob><ns1:job><ns1:id>{job_id}</ns1:id>'
                            f'<ns1:expirationInSeconds>{LEASE_SECONDS}</ns1:expirationInSeconds>'
                            f'<ns1:category>1</ns1:category><ns1:cores>1</ns1:cores></ns1:job>'
                            f'{rcc._script("aglet-gameserver", lua)}</ns1:OpenJob>', timeout=START_TIMEOUT)


def _count_players(job_id):
    xml = _soap('Execute', f'<ns1:Execute><ns1:jobID>{job_id}</ns1:jobID>'
                           f'{rcc._script("aglet-poll", "return #game:GetService(\"Players\"):GetPlayers()")}</ns1:Execute>', timeout=20)
    vals = rcc.values(xml)
    try:
        return max(0, int(float(vals[0])))
    except (IndexError, ValueError):
        return 0


def _renew(job_id):
    _soap('RenewLease', f'<ns1:RenewLease><ns1:jobID>{job_id}</ns1:jobID>'
                        f'<ns1:expirationInSeconds>{LEASE_SECONDS}</ns1:expirationInSeconds></ns1:RenewLease>', timeout=15)


def _close_job(job_id):
    try:
        _soap('CloseJob', f'<ns1:CloseJob><ns1:jobID>{job_id}</ns1:jobID></ns1:CloseJob>', timeout=15)
    except RccError:
        pass


def _udp_free(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(('0.0.0.0', port))
        return True
    except OSError:
        return False
    finally:
        s.close()


# ---------------------------------------------------------------- server lifecycle

def _alloc_port(con):
    used = {r[0] for r in con.execute("SELECT port FROM game_servers WHERE status IN ('starting', 'running', 'closing')")}
    for p in range(PORT_BASE, PORT_BASE + PORT_COUNT):
        if p not in used and _udp_free(p):
            return p
    raise GameError('No free game server ports (AGLET_GAME_PORT_BASE).')


def start_server(con, place):
    """Insert a 'starting' server for the place and boot it in a thread. Returns its row."""
    port = _alloc_port(con)
    job_id = str(uuid.uuid4())
    now = int(time.time())
    cur = con.execute('INSERT INTO game_servers (job_id, place_id, port, status, max_players, file_version, created_at, last_active) '
                      "VALUES (?,?,?,'starting',?,?,?,?)", (job_id, place['id'], port, place['max_players'], place['file_version'], now, now))
    con.commit()
    threading.Thread(target=_boot, args=(cur.lastrowid,), daemon=True).start()
    return con.execute('SELECT * FROM game_servers WHERE id = ?', (cur.lastrowid,)).fetchone()


def _stage_place_for_rcc(place_id, version):
    """Copy the place file into RCC's content folder so the server can fall back to rbxasset://aglet/places/..."""
    try:
        dest = rcc.RCC_DIR / 'content' / 'aglet' / 'places'
        dest.mkdir(parents=True, exist_ok=True)
        name = '%d_%d.rbxl' % (place_id, version)
        data = places.place_path(place_id).read_bytes()
        (dest / name).write_bytes(data)
        return 'rbxasset://aglet/places/' + name
    except OSError:
        return ''


def _boot(sid):
    with closing(_db()) as con:
        s = con.execute('SELECT * FROM game_servers WHERE id = ?', (sid,)).fetchone()
        try:
            ensure_rcc()
            fallback = _stage_place_for_rcc(s['place_id'], s['file_version'])
            url = '%s/asset/place.ashx?id=%d' % (site_url(), s['place_id'])
            xml = _open_job(s['job_id'], lua_server(s['place_id'], s['job_id'], s['port'], url, fallback))
            result = ' '.join(rcc.values(xml)).strip()
            if result.startswith('error'):
                raise RccError(result)
            con.execute("UPDATE game_servers SET status = 'running', last_active = ? WHERE id = ? AND status = 'starting'", (int(time.time()), sid))
            con.commit()
            log('game server', s['job_id'], 'for place', s['place_id'], 'is up on UDP port', s['port'])
        except Exception as exc:
            msg = str(exc)[:400]
            log('game server', s['job_id'], 'failed:', msg)
            _close_job(s['job_id'])
            con.execute("UPDATE game_servers SET status = 'failed', error = ?, last_active = ? WHERE id = ?", (msg, int(time.time()), sid))
            con.commit()


def close_server(con, sid):
    row = con.execute('SELECT * FROM game_servers WHERE id = ?', (sid,)).fetchone()
    if row and row['status'] in ('starting', 'running', 'closing'):
        _close_job(row['job_id'])
        con.execute("UPDATE game_servers SET status = 'closed', players = 0 WHERE id = ?", (sid,))
        con.commit()


def close_place(con, place_id):
    for r in con.execute("SELECT id FROM game_servers WHERE place_id = ? AND status IN ('starting', 'running', 'closing')", (place_id,)).fetchall():
        close_server(con, r['id'])


def _monitor_once():
    now = int(time.time())
    with closing(_db()) as con:
        for s in con.execute("SELECT * FROM game_servers WHERE status IN ('starting', 'running')").fetchall():
            if s['status'] == 'starting':
                if now - s['created_at'] > START_TIMEOUT:
                    _close_job(s['job_id'])
                    con.execute("UPDATE game_servers SET status = 'failed', error = 'Timed out while starting.', last_active = ? WHERE id = ?", (now, s['id']))
                continue
            try:
                _renew(s['job_id'])
                players = _count_players(s['job_id'])
            except RccError as exc:
                con.execute("UPDATE game_servers SET status = 'failed', error = ?, last_active = ? WHERE id = ?", ('Lost the RCC job: ' + str(exc)[:300], now, s['id']))
                continue
            pending = con.execute("SELECT COUNT(*) FROM join_tickets WHERE kind = 'join' AND job_id = ? AND (expires_at > ? OR used_at > ?)",
                                  (s['job_id'], now, now - RESERVE_SECONDS)).fetchone()[0]
            if players > 0 or pending:
                con.execute('UPDATE game_servers SET players = ?, last_active = ? WHERE id = ?', (players, now, s['id']))
            else:
                con.execute('UPDATE game_servers SET players = 0 WHERE id = ?', (s['id'],))
                if now - s['last_active'] > IDLE_SECONDS:
                    log('closing idle game server', s['job_id'])
                    _close_job(s['job_id'])
                    con.execute("UPDATE game_servers SET status = 'closed' WHERE id = ?", (s['id'],))
        con.commit()


def _monitor_loop():
    while True:
        time.sleep(MONITOR_EVERY)
        try:
            _monitor_once()
        except Exception as exc:
            log('monitor error:', exc)


def start_monitor():
    global _monitor_started
    if not _monitor_started:
        _monitor_started = True
        threading.Thread(target=_monitor_loop, daemon=True).start()


# ---------------------------------------------------------------- tickets

def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def issue_ticket(con, kind, user_id, place_id, job_id='', ttl=JOIN_TTL):
    token = secrets.token_urlsafe(24)
    now = int(time.time())
    con.execute('INSERT INTO join_tickets (token_hash, kind, user_id, place_id, job_id, created_at, expires_at) VALUES (?,?,?,?,?,?,?)',
                (_digest(token), kind, user_id, place_id, job_id, now, now + ttl))
    con.commit()
    return token


def find_ticket(con, token, kind):
    if not token:
        return None
    return con.execute('SELECT * FROM join_tickets WHERE token_hash = ? AND kind = ? AND expires_at > ?',
                       (_digest(str(token)), kind, int(time.time()))).fetchone()


# ---------------------------------------------------------------- matchmaking

def _taken_slots(con, s):
    now = int(time.time())
    pending = con.execute("SELECT COUNT(*) FROM join_tickets WHERE kind = 'join' AND job_id = ? AND (expires_at > ? OR used_at > ?)",
                          (s['job_id'], now, now - RESERVE_SECONDS)).fetchone()[0]
    return max(s['players'], pending)


def find_or_start(con, place):
    """Returns (server row or None, state) where state is ready, loading, full or error:<message>."""
    with _lock:
        now = int(time.time())
        live = con.execute("SELECT * FROM game_servers WHERE place_id = ? AND status IN ('starting', 'running') "
                           "AND file_version = ? ORDER BY (status = 'running') DESC, players DESC", (place['id'], place['file_version'])).fetchall()
        for s in live:
            if s['status'] == 'running' and _taken_slots(con, s) < place['max_players']:
                return s, 'ready'
        for s in live:
            if s['status'] == 'starting':
                return s, 'loading'
        failed = con.execute("SELECT * FROM game_servers WHERE place_id = ? AND status = 'failed' ORDER BY id DESC LIMIT 1", (place['id'],)).fetchone()
        if failed and not live and now - failed['last_active'] < FAIL_BACKOFF:
            return None, 'error:The game server could not be started. ' + (failed['error'] or '')
        total = con.execute("SELECT COUNT(*) FROM game_servers WHERE status IN ('starting', 'running')").fetchone()[0]
        if total >= MAX_SERVERS:
            return None, 'full'
        try:
            return start_server(con, place), 'loading'
        except GameError as exc:
            return None, 'error:' + str(exc)


def request_game(con, user, place_id, base):
    """One PlaceLauncher answer for this user. `base` is the public URL clients use for this site."""
    place = con.execute('SELECT * FROM places WHERE id = ?', (place_id,)).fetchone()
    if not place:
        return {'jobId': None, 'status': ST_ERROR, 'message': 'This place does not exist.'}
    ok, why = places.can_play(con, user, place)
    if not ok:
        return {'jobId': None, 'status': ST_DENIED, 'message': why}
    if not places.place_path(place_id).is_file():
        return {'jobId': None, 'status': ST_ERROR, 'message': 'This place has no file yet. The owner has to upload or recreate it.'}
    srv, state = find_or_start(con, place)
    if state.startswith('error:'):
        return {'jobId': None, 'status': ST_ERROR, 'message': state[6:]}
    if state == 'full':
        return {'jobId': None, 'status': ST_FULL, 'message': 'All servers for this place are full. Try again in a moment.'}
    if state == 'loading':
        return {'jobId': srv['job_id'], 'status': ST_LOADING, 'message': 'A server is loading. Hold on.'}
    token = issue_ticket(con, 'join', user['id'], place_id, srv['job_id'])   # a new single-use ticket every time
    return {'jobId': srv['job_id'], 'status': ST_JOINING, 'message': 'Joining the game.',
            'joinScriptUrl': '%s/game/join.ashx?ticket=%s' % (base, token), 'authenticationUrl': '', 'authenticationTicket': ''}


def join_script(con, token, base):
    """(status, payload) for /game/join.ashx. A ticket works once."""
    t = find_ticket(con, token, 'join')
    if not t:
        return 404, {'error': 'This join link has expired. Press Play again.'}
    now = int(time.time())
    if con.execute('UPDATE join_tickets SET used_at = ? WHERE token_hash = ? AND used_at = 0', (now, t['token_hash'])).rowcount == 0:
        return 410, {'error': 'This join link was already used. Press Play again.'}
    srv = con.execute("SELECT * FROM game_servers WHERE job_id = ? AND status = 'running'", (t['job_id'],)).fetchone()
    user = con.execute('SELECT * FROM users WHERE id = ? AND banned = 0', (t['user_id'],)).fetchone()
    place = con.execute('SELECT * FROM places WHERE id = ?', (t['place_id'],)).fetchone()
    if not srv or not user or not place:
        return 404, {'error': 'That game server is no longer running. Press Play again.'}
    con.execute('UPDATE places SET visits = visits + 1 WHERE id = ?', (place['id'],))
    con.commit()
    age = max(0, (now - user['created_at']) // 86400)
    payload = {
        'ClientPort': 0, 'MachineAddress': GAME_HOST, 'ServerPort': srv['port'], 'PingUrl': '', 'PingInterval': 120,
        'UserName': user['username'], 'SeleniumTestMode': False, 'UserId': user['id'], 'SuperSafeChat': False,
        'CharacterAppearance': '%s/asset/CharacterFetch.ashx?userId=%d&placeId=%d' % (base, user['id'], place['id']),
        'ClientTicket': secrets.token_urlsafe(32), 'GameId': srv['job_id'], 'PlaceId': place['id'], 'BaseUrl': base + '/',
        'ChatStyle': 'ClassicAndBubble', 'VendorId': 0, 'ScreenShotInfo': '', 'VideoInfo': '',
        'CreatorId': place['owner_id'], 'CreatorTypeEnum': 'User', 'MembershipType': MEMBERSHIP.get(tiers.tier_of(user), 'None'),
        'AccountAge': age, 'CookieStoreFirstTimePlayKey': 'rbx_evt_ftp', 'CookieStoreFiveMinutePlayKey': 'rbx_evt_fmp',
        'CookieStoreEnabled': True, 'IsRobloxPlace': False, 'GenerateTeleportJoin': False, 'IsUnknownOrUnder13': False,
        'GameChatType': 'AllUsers', 'SessionId': '', 'AnalyticsSessionId': '', 'DataCenterId': 0, 'UniverseId': place['id'],
        'FollowUserId': 0, 'characterAppearanceId': user['id'], 'CountryCode': 'US', 'RandomSeed1': secrets.token_hex(16),
        'ClientPublicKeyData': '', 'RccVersion': '', 'ChannelName': '', 'BrowserTrackerId': 0, 'UsePortraitMode': False,
        'OsPlatform': 'Windows', 'IsGuest': bool(user['is_guest']),
        # fields the 2017 client expects (same set a working 138971 join script carries)
        'DisplayName': user['username'], 'RobloxLocale': 'en_us', 'GameLocale': 'en_us',
        'ServerConnections': [{'Address': GAME_HOST, 'Port': srv['port']}],
        'ClientPresence': '%s/Game/ClientPresence.ashx?PlaceID=%d&userID=%d&jobId=%s' % (base, place['id'], user['id'], srv['job_id']),
        'MeasurementUrl': base + '/Game/Measurement.ashx',
        'WaitingForCharacterGuid': str(uuid.uuid4()), 'PlaceID': place['id'], 'UserID': user['id'],
    }
    payload['PingUrl'] = payload['ClientPresence']
    return 200, _signed(payload)


_warned_unsigned = False


def _signed(payload):
    """Join script as the client wants it: '--rbxsig%<signature>%{json}' when a signing key is present.
    Without a key (or AGLET_SIGN_SCHEME=none) the plain JSON dict is returned, as before."""
    global _warned_unsigned
    if sign.available():
        return sign.sign_script(json.dumps(payload, separators=(',', ':')))
    if os.environ.get('AGLET_SIGN_REQUIRED') == '1':
        raise GameError('Join scripts must be signed but %s is missing. Copy it next to server.py.' % sign.SCHEMES.get(sign.scheme(), ('rbxsig_private.pem',))[0])
    if not _warned_unsigned and sign.scheme() != 'none':
        _warned_unsigned = True
        log('[join] no signing key found - join scripts are UNSIGNED, a patched client will refuse them. Put rbxsig_private.pem next to server.py.')
    return payload


# ---------------------------------------------------------------- HTTP glue (called from server.py)

def handle_game(con, route, query, user, base, post_data=None):
    """/game/PlaceLauncher.ashx and /game/join.ashx. Returns (status, payload). `route` is lower-case."""
    q = lambda k: (query.get(k) or [''])[0]
    if route in ('/game/clientpresence.ashx', '/game/measurement.ashx', '/game/ping.ashx'):
        return 200, {'success': True}
    if route == '/game/validate-machine':      # the client asks this right before joining
        return 200, {'success': True, 'message': ''}
    if route == '/game/join.ashx':
        return join_script(con, q('ticket'), base)
    if route == '/game/placelauncher.ashx':
        auth = find_ticket(con, q('auth'), 'launch')
        asked = q('placeId') or q('placeid')
        if auth:
            who = con.execute('SELECT * FROM users WHERE id = ? AND banned = 0', (auth['user_id'],)).fetchone()
            pid = asked or auth['place_id']
        else:
            who, pid = user, asked
        if not who:
            return 200, {'jobId': None, 'status': ST_DENIED, 'message': 'Log in first.'}
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return 200, {'jobId': None, 'status': ST_ERROR, 'message': 'Missing placeId.'}
        if auth and auth['place_id'] != pid:
            return 200, {'jobId': None, 'status': ST_DENIED, 'message': 'This launch token is for a different place.'}
        return 200, request_game(con, who, pid, base)
    return 404, {'error': 'Not found.'}


def handle(h, con, route, method, user, d, query, base):
    """/api/join and the admin /api/servers routes. Returns (status, payload)."""
    if route == '/api/join':
        if not user:
            return 401, {'error': 'Log in first.'}
        pid = (d or {}).get('placeId') or (query.get('placeId') or query.get('placeid') or [''])[0]
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return 400, {'error': 'Missing placeId.'}
        out = request_game(con, user, pid, base)
        if out['status'] in (ST_LOADING, ST_JOINING, ST_FULL):
            token = issue_ticket(con, 'launch', user['id'], pid, '', LAUNCH_TTL)
            out['launchToken'] = token
            out['placeLauncherUrl'] = '%s/game/PlaceLauncher.ashx?request=RequestGame&placeId=%d&auth=%s' % (base, pid, token)
        return 200, out
    if route.startswith('/api/servers'):
        if not user or not user['is_admin']:
            return 403, {'error': 'Admins only.'}
        if route == '/api/servers' and method == 'GET':
            rows = con.execute('SELECT s.*, p.name AS place FROM game_servers s LEFT JOIN places p ON p.id = s.place_id '
                               'ORDER BY s.id DESC LIMIT 50').fetchall()
            return 200, {'servers': [dict(r) for r in rows]}
        if route == '/api/servers/close' and method == 'POST':
            try:
                close_server(con, int((d or {}).get('id')))
            except (TypeError, ValueError):
                return 400, {'error': 'Bad request.'}
            return 200, {'ok': True}
    return 404, {'error': 'Not found.'}


# ---------------------------------------------------------------- command line

def _cli():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'check':
        ensure_rcc()
        print('Game RCC answers on port', GAME_RCC_PORT, '- SOAP dialect:', _dialect or rcc.probe(verbose=True, port=GAME_RCC_PORT))
    elif cmd == 'list':
        with closing(_db()) as con:
            for r in con.execute('SELECT * FROM game_servers ORDER BY id DESC LIMIT 30'):
                print(dict(r))
    elif cmd == 'run' and len(sys.argv) == 3:
        with closing(_db()) as con:
            init(con)
            place = con.execute('SELECT * FROM places WHERE id = ?', (int(sys.argv[2]),)).fetchone()
            if not place:
                sys.exit('No place with that id.')
            srv = start_server(con, place)
            print('Starting server', srv['job_id'], 'on UDP port', srv['port'], '...')
            try:
                while True:
                    time.sleep(MONITOR_EVERY)
                    _monitor_once()
                    row = con.execute('SELECT status, players, error FROM game_servers WHERE id = ?', (srv['id'],)).fetchone()
                    print(dict(row), flush=True)
                    if row['status'] in ('failed', 'closed'):
                        break
            except KeyboardInterrupt:
                pass
            close_server(con, srv['id'])
    else:
        print(__doc__.split('Command line')[1])


if __name__ == '__main__':
    _cli()