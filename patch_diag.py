"""Makes the game RCC print what is going wrong with the player scripts.
Run once from the aglet2 folder:   py patch_diag.py
Adds to the game server script (gameservers.py):
  [aglet] script error: <message> | <script>     every Lua error on the server
  [aglet] log: <message>                         every error/warning the server logs
  [aglet] StarterPlayer: <path> (<class>)        which default scripts the place contains
A backup is kept as gameservers.py.before_diag
"""
import shutil
import sys
from pathlib import Path

f = Path(__file__).resolve().parent / 'gameservers.py'
src = f.read_text('utf-8')
if '[aglet] script error' in src:
    sys.exit('gameservers.py already has the diagnostics.')

ANCHOR = 'local ok2, err2 = pcall(function() ns:Start({int(port)}, 20) end)\n'
if ANCHOR not in src:
    sys.exit('Could not find the place to patch in gameservers.py (is it the latest version?).')

LUA = '''pcall(function() game:GetService("ScriptContext").Error:connect(function(m, t, s) print("[aglet] script error: " .. tostring(m) .. " | " .. tostring(s and s:GetFullName())) end) end)
pcall(function() game:GetService("LogService").MessageOut:connect(function(m, ty) if ty == Enum.MessageType.MessageError or ty == Enum.MessageType.MessageWarning then print("[aglet] log: " .. tostring(m)) end end) end)
pcall(function()
  local function dump(o) for _, c in ipairs(o:GetChildren()) do print("[aglet] StarterPlayer: " .. c:GetFullName() .. " (" .. c.ClassName .. ")") dump(c) end end
  dump(game:GetService("StarterPlayer"))
  print("[aglet] Workspace children: " .. #game:GetService("Workspace"):GetChildren())
end)
'''

shutil.copy2(f, f.with_name('gameservers.py.before_diag'))
f.write_text(src.replace(ANCHOR, LUA + ANCHOR, 1), 'utf-8')
print('gameservers.py patched. Close start-windows.bat completely, start it again, keep Caddy running and join again.')
