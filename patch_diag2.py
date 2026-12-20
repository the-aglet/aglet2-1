"""Shows whether the game server really turned off the signed-player-ticket requirement.
Run once from the aglet2 folder:   py patch_diag2.py
The game server script currently calls ns:SetIsPlayerAuthenticationRequired(false) inside pcall, which hides an
error if this RCC build does not have that method. This replaces it with a version that prints what happened:
  [aglet] auth off via method: ok / <error>
  [aglet] auth off via property: ok / <error>
  [aglet] auth required now: <value or error>
A backup is kept as gameservers.py.before_diag2
"""
import shutil
import sys
from pathlib import Path

f = Path(__file__).resolve().parent / 'gameservers.py'
src = f.read_text('utf-8')
if '[aglet] auth off via method' in src:
    sys.exit('gameservers.py already has this.')

OLD = 'pcall(function() ns:SetIsPlayerAuthenticationRequired(false) end)\n'
if OLD not in src:
    sys.exit('Could not find the line to replace in gameservers.py (is it the latest version?).')

NEW = '''local function aglet_try(label, fn) local ok, e = pcall(fn) print("[aglet] " .. label .. ": " .. (ok and "ok" or tostring(e))) end
aglet_try("auth off via method", function() ns:SetIsPlayerAuthenticationRequired(false) end)
aglet_try("auth off via property", function() ns.IsPlayerAuthenticationRequired = false end)
aglet_try("auth required now", function() print("[aglet] value = " .. tostring(ns.IsPlayerAuthenticationRequired)) end)
'''

shutil.copy2(f, f.with_name('gameservers.py.before_diag2'))
f.write_text(src.replace(OLD, NEW, 1), 'utf-8')
print('gameservers.py patched. Close start-windows.bat completely, start it again, keep Caddy running and join again.')
