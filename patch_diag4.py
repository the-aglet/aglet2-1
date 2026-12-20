"""Prints the server-side limits/ids the RCC sees (MaxPlayers etc.). Run in the aglet2 folder: py patch_diag4.py
Needs patch_diag3 applied. Backup: gameservers.py.before_diag4"""
import shutil, sys
from pathlib import Path
f = Path(__file__).resolve().parent / 'gameservers.py'
src = f.read_text('utf-8')
if '[aglet] diag4' in src:
    sys.exit('Already applied.')
ANCHOR = 'local ok2, err2 = pcall(function() ns:Start('
if src.count(ANCHOR) != 1:
    sys.exit('Anchor not found exactly once.')
LUA = '''local function d4(label, fn) local ok, v = pcall(fn) print("[aglet] diag4 " .. label .. " = " .. tostring(v)) end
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
'''
shutil.copy2(f, f.with_name('gameservers.py.before_diag4'))
f.write_text(src.replace(ANCHOR, LUA + ANCHOR, 1), 'utf-8')
print('patched. Restart start-windows.bat fully, join, paste the RCC window text.')
